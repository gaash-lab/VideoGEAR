#!/usr/bin/env python3
"""Run one benchmark call for any model, the same way for every model.

The runner owns everything that must not differ between models:

- it refuses to overwrite an existing output or attempt;
- it checks the hash of every canonical input before the call;
- it refuses to start without enough free disk space;
- it kills a call that exceeds the time limit;
- it records wall time, peak GPU memory, the exact command, and the environment;
- it checks the produced file: decode integrity, geometry, black frames, frozen frames,
  and whether the output merely repeats the source video;
- it looks for a duplicate of an earlier promoted output of the same model;
- it promotes the accepted file atomically and writes one attempt record.

A model contributes only its `adapter.py`, which prepares model-specific input and builds
the command.

Usage:
  python run_call.py --model <model> --plan <plan.jsonl> --job-id <id> \
      --artifact-root <root> [--attempt 001] [--device 0] [--timeout-seconds 14400] [--dry-run]

Adapter contract (pipeline/models/<model>/adapter.py):
  NAME                              str, the model folder name
  prepare(job, ctx) -> dict         derived input paths; record every transform
  command(job, ctx, prepared)       {"argv": [...], "cwd": ..., "env": {...},
                                     optional "collect_output": {...}}
  expected_output(job[, prepared])  {"width", "height", "num_frames", "fps"}
  postprocess(job, ctx, prepared)   optional; turns an official grid or folder into the
                                    single benchmark output
"""

import argparse
import hashlib
import importlib.util
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TIMEOUT_SECONDS = 4 * 60 * 60
MIN_FREE_BYTES = 5 * 1024 ** 3  # one call must never fill the disk
BLACK_PICTURE_THRESHOLD = 0.98
FREEZE_SECONDS = 2.0


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json_atomic(path, value):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        stream.write(json.dumps(value, indent=1, default=str) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def promote(record, run_dir, final_output):
    digest = record["output_sha256"]
    if final_output.exists():
        if sha256_file(final_output) != digest:
            raise SystemExit(f"existing promoted output is damaged: {final_output}")
    else:
        source = run_dir / "output.mp4"
        if not source.is_file() or sha256_file(source) != digest:
            raise SystemExit(f"validated attempt output is missing or damaged: {source}")
        final_output.parent.mkdir(parents=True, exist_ok=True)
        temporary = final_output.with_suffix(f".attempt_{record['attempt']}.tmp")
        shutil.copy2(source, temporary)
        os.replace(temporary, final_output)
    table, index = promoted_hashes(final_output.parent)
    table[digest] = record["job_id"]
    write_json_atomic(index, table)
    record["promoted_to"] = str(final_output)
    record["status"] = "accepted"
    finish(record, run_dir, 6 if record.get("hardware_pause") else 0)


def resume_call(attempts_dir, final_output, plan_hash, job_id):
    for path in sorted(attempts_dir.glob("attempt_*/record.json"), reverse=True):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("status") not in ("accepted", "validated"):
            continue
        if record.get("job_id") != job_id or record.get("plan_sha256") != plan_hash:
            raise SystemExit(f"resume record does not match the frozen plan: {path}")
        if record["status"] == "accepted":
            if not final_output.is_file():
                raise SystemExit(f"accepted output is missing: {final_output}")
            if sha256_file(final_output) != record["output_sha256"]:
                raise SystemExit(f"accepted output is damaged: {final_output}")
            return True
        promote(record, path.parent, final_output)
        return True
    if final_output.exists():
        raise SystemExit(f"output has no validated journal; review required: {final_output}")
    return False


def load_adapter(model, path=None):
    path = Path(path) if path else PROJECT_ROOT / "pipeline" / "models" / model / "adapter.py"
    if not path.is_file():
        raise SystemExit(f"no adapter for {model}: {path}")
    spec = importlib.util.spec_from_file_location(f"adapter_{model}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_job(plan, job_id):
    rows = [json.loads(line) for line in Path(plan).read_text(encoding="utf-8").splitlines() if line]
    jobs = [row for row in rows if row["job_id"] == job_id]
    if len(jobs) != 1:
        raise SystemExit(f"{len(jobs)} jobs match {job_id} in {plan}")
    return jobs[0]


def planned_inputs(job):
    """Every canonical input this job names, with the hash the plan recorded."""
    records = [{"role": "reference", "local": ref["local"], "sha256": ref["sha256"]}
               for ref in (job.get("reference_images") or [])]
    if job.get("source_video"):
        records.append({"role": "source_video", "local": job["source_video"]["local"],
                        "sha256": job["source_video"]["sha256"]})
    mask = job.get("mask")
    if isinstance(mask, dict) and mask.get("path"):
        records.append({"role": "mask", "local": mask["path"], "sha256": mask.get("sha256")})
    return records


def verify_inputs(job, project_root):
    """Refuse the call if an input is missing or its bytes changed."""
    checked = []
    for record in planned_inputs(job):
        path = (Path(project_root) / record["local"]).resolve()
        if not path.is_file():
            raise SystemExit(f"input missing: {record['local']}")
        digest = sha256_file(path)
        if record["sha256"] and digest != record["sha256"]:
            raise SystemExit(f"input changed since the plan was frozen: {record['local']}")
        checked.append({**record, "verified_sha256": digest})
    return checked


def free_bytes(path):
    path = Path(path)
    while not path.exists():
        path = path.parent
    return shutil.disk_usage(path).free


def gpu_health(uuid):
    """Read only the allocated card; an unreadable brake state must not pass the gate."""
    result = subprocess.run(["nvidia-smi", "-q", "-x", "-i", uuid],
                            capture_output=True, text=True, check=True, timeout=5)
    gpu = ET.fromstring(result.stdout).find("gpu")
    if gpu is None or gpu.findtext("uuid") != uuid:
        raise ValueError("GPU health reading does not match the allocated UUID")
    flags = {}
    for suffix in ("hw_slowdown", "hw_power_brake_slowdown", "hw_thermal_slowdown",
                   "sw_thermal_slowdown"):
        values = [e.text for e in gpu.iter() if e.tag.endswith("_" + suffix)]
        if len(values) != 1 or values[0] not in ("Active", "Not Active"):
            raise ValueError(f"GPU health state unavailable: {suffix}: {values}")
        flags[suffix] = values[0]
    return {"at_utc": utc_now(), "gpu_uuid": uuid, "flags": flags,
            "healthy": all(v == "Not Active" for v in flags.values()),
            "execution_safe": flags["hw_thermal_slowdown"] == "Not Active"
            and flags["sw_thermal_slowdown"] == "Not Active"
            and (flags["hw_slowdown"] == "Not Active"
                 or flags["hw_power_brake_slowdown"] == "Active"),
            "sm_clock": gpu.findtext("clocks/sm_clock"),
            "gpu_temp": gpu.findtext("temperature/gpu_temp"),
            "power": {e.tag: e.text for e in gpu.findall("gpu_power_readings/*")}}


def model_gpu_health(uuid, model):
    """Apply only the explicitly authorized model/card software thermal policies."""
    health = gpu_health(uuid)
    if (model == 'cosmos3_edge' and uuid == 'GPU-bad77684-f9f4-5b63-2233-3549b2579fb1'
            and os.environ.get('VFBENCH_EXECUTION_CONDITION') == 'secondary-l4'
            and os.environ.get('VFBENCH_COSMOS_SOFTWARE_THERMAL') == 'curator_A 2026-10-21: keep it running under the throttle'):
        health = {**health, 'default_execution_safe': health['execution_safe'],
                  'execution_policy': 'curator_A_20261021_cosmos_software_thermal_continue',
                  'execution_safe': all(health['flags'][flag] == 'Not Active' for flag in
                      ('hw_slowdown', 'hw_power_brake_slowdown', 'hw_thermal_slowdown'))}
    if (model == 'sana_video_2b'
            and (uuid, os.environ.get('VFBENCH_EXECUTION_CONDITION')) in (
                ('GPU-bad77684-f9f4-5b63-2233-3549b2579fb1', 'secondary-l4-sana-sw-thermal'),
                ('GPU-f55eeb60-3c44-84ca-2d0a-af4d848e620f', 'secondary-a10-sana-sw-thermal'))):
        health = {**health, 'default_execution_safe': health['execution_safe'],
                  'execution_policy': ('D241' if 'a10' in os.environ['VFBENCH_EXECUTION_CONDITION'] else 'D224') + '_sana_software_thermal_continue',
                  'execution_safe': all(health['flags'][flag] == 'Not Active' for flag in
                      ('hw_slowdown', 'hw_power_brake_slowdown', 'hw_thermal_slowdown'))}
    return health


class GpuSampler(threading.Thread):
    """Sample memory and, for a checked HPC UUID, hardware health during the call."""

    def __init__(self, visible_devices=None, interval=2.0, model=None):
        super().__init__(daemon=True)
        self.interval = interval
        self.visible = visible_devices
        self.model = model
        self.samples = []
        self.gpu_uuid = os.environ.get("VFBENCH_GPU_UUID")
        self.hardware_samples = []
        # not "_stop": Thread has a private method of that name before Python 3.13
        self._halt = threading.Event()

    def run(self):
        query = ["nvidia-smi", "--query-gpu=index,memory.used", "--format=csv,noheader,nounits"]
        while not self._halt.is_set():
            if self.gpu_uuid:
                try:
                    self.hardware_samples.append(model_gpu_health(self.gpu_uuid, self.model))
                except Exception as error:
                    self.hardware_samples.append({"at_utc": utc_now(), "healthy": False,
                                                  "execution_safe": False,
                                                  "error": str(error)[:300]})
            try:
                out = subprocess.run(query, capture_output=True, text=True, timeout=10).stdout
                for line in out.strip().splitlines():
                    index, used = (part.strip() for part in line.split(","))
                    if self.visible and index not in self.visible:
                        continue
                    self.samples.append((int(index), int(used)))
            except Exception:  # a missing or busy nvidia-smi must not fail the call
                pass
            self._halt.wait(self.interval)

    def stop(self):
        self._halt.set()
        self.join(timeout=20)
        peaks = {}
        for index, used in self.samples:
            peaks[index] = max(peaks.get(index, 0), used)
        result = {"peak_gpu_memory_mib": peaks, "gpu_samples": len(self.samples)}
        if self.gpu_uuid:
            # shortcut: two-second samples can miss shorter events; use NVML events if needed.
            healthy = bool(self.hardware_samples) and not self.is_alive() and all(
                s["healthy"] for s in self.hardware_samples)
            safe = bool(self.hardware_samples) and not self.is_alive() and all(
                s["execution_safe"] for s in self.hardware_samples)
            result.update(hardware_samples=self.hardware_samples, timing_valid=healthy,
                          hardware_pause=not safe)
        return result


def verified_resident_process(assigned_uuids):
    """Only a live, UID/hash/start-time-bound native server may pass the idle gate."""
    selected = [(model, os.environ.get(variable)) for model, variable in (
        ('cosmos3_edge', 'VFBENCH_COSMOS_RESIDENT_INFO'),
        ('ltx_2_5', 'VFBENCH_LTX_RESIDENT_INFO'),
        ('phantom_wan_1_3b', 'VFBENCH_PHANTOM_RESIDENT_INFO')) if os.environ.get(variable)]
    if len(selected) != 1:
        return None
    model, name = selected[0]
    try:
        info_path = Path(name)
        info = json.loads(info_path.read_text())
        pid = int(info['pid'])
        process = Path(f'/proc/{pid}')
        script = Path(__file__).resolve().parents[2] / f'pipeline/models/{model}/persistent.py'
        ticks = (process / 'stat').read_text().rsplit(')', 1)[1].split()[19]
        argv = (process / 'cmdline').read_bytes().decode().split('\0')
        if (info_path.stat().st_uid != os.getuid() or info_path.stat().st_mode & 0o077
                or process.stat().st_uid != os.getuid() or info['start_ticks'] != ticks
                or info['state'] != 'ready' or info['model'] != model
                or info['gpu_uuid'] != os.environ.get('VFBENCH_GPU_UUID')
                or info['gpu_uuid'] not in assigned_uuids or info['script'] != str(script)
                or str(script) not in argv or 'serve' not in argv
                or sha256_file(script) != info['script_sha256']):
            return None
        return {'pid': pid, 'gpu_uuid': info['gpu_uuid'], 'start_ticks': ticks,
                'runtime': {'cosmos3_edge': 'cosmos-native-resident', 'ltx_2_5': 'ltx-native-resident',
                            'phantom_wan_1_3b': 'phantom-native-resident'}[model], 'info': str(info_path),
                'info_sha256': sha256_file(info_path), 'native_interpreter': argv[0],
                'cooldown_profile': info.get('cooldown_profile')}
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return None


def gpu_occupancy(devices):
    """Memory in use and foreign compute processes on the assigned devices, before the call.

    The secondary host is shared, so a timing taken while another job runs on the same card
    is not a clean measurement. Returns None when nvidia-smi is unavailable.
    """
    try:
        gpus = subprocess.run(["nvidia-smi", "--query-gpu=index,uuid,memory.used",
                               "--format=csv,noheader,nounits"],
                              capture_output=True, text=True, timeout=20).stdout
        apps = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,gpu_uuid,used_memory",
                               "--format=csv,noheader,nounits"],
                              capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return None
    by_uuid, memory = {}, {}
    for line in gpus.strip().splitlines():
        index, uuid, used = (part.strip() for part in line.split(","))
        if index in devices:
            by_uuid[uuid] = int(index)
            memory[int(index)] = int(used)
    processes = []
    for line in apps.strip().splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) == 3 and parts[1] in by_uuid:
            processes.append({"pid": int(parts[0]), "device": by_uuid[parts[1]],
                              "used_mib": int(parts[2]) if parts[2].isdigit() else None})
    resident = verified_resident_process(set(by_uuid))
    reserved = [p for p in processes if resident and p['pid'] == resident['pid']]
    result = {"memory_used_mib": memory, "other_processes": [p for p in processes if p not in reserved]}
    if reserved:
        result['resident_process'] = {**resident, **reserved[0]}
    return result


def ffprobe_json(argv):
    return json.loads(subprocess.run(argv, capture_output=True, text=True, check=True).stdout)


def probe_output(path):
    """Read the real geometry of the produced video."""
    data = ffprobe_json(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                         "-of", "json", str(path)])
    video = next(s for s in data["streams"] if s["codec_type"] == "video")
    num, den = (int(x) for x in video["avg_frame_rate"].split("/"))
    frames = video.get("nb_frames")
    if frames is None:
        frames = subprocess.run(
            ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
             "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, check=True).stdout.strip()
    return {"width": int(video["width"]), "height": int(video["height"]),
            "num_frames": int(frames), "fps": round(num / den, 4) if den else 0.0,
            "duration_seconds": float(data["format"]["duration"]),
            "codec": video.get("codec_name"), "pix_fmt": video.get("pix_fmt")}


def decode_whole_file(path):
    """Decode every frame. A truncated or corrupt file fails here, not later."""
    result = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"],
                            capture_output=True, text=True)
    return result.returncode == 0, result.stderr.strip()[:400]


def content_checks(path, duration_seconds):
    """Look for the two degenerate outputs a generator produces most often."""
    black = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", str(path),
         "-vf", f"blackdetect=d=0.05:pic_th={BLACK_PICTURE_THRESHOLD}", "-f", "null", "-"],
        capture_output=True, text=True).stderr
    black_seconds = sum(float(value) for value in re.findall(r"black_duration:(\d+\.?\d*)", black))
    freeze = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", str(path),
         "-vf", f"freezedetect=n=0.003:d={FREEZE_SECONDS}", "-f", "null", "-"],
        capture_output=True, text=True).stderr
    # ffmpeg prints freeze_duration only when the freeze ends before the file does. A video
    # that is still until the last frame prints freeze_start alone, so pair them by hand.
    starts = [float(value) for value in re.findall(r"freeze_start:\s*(-?\d+\.?\d*)", freeze)]
    ends = [float(value) for value in re.findall(r"freeze_end:\s*(-?\d+\.?\d*)", freeze)]
    freeze_seconds = 0.0
    for index, start in enumerate(starts):
        end = ends[index] if index < len(ends) else duration_seconds
        freeze_seconds += max(0.0, end - max(start, 0.0))
    total = max(duration_seconds, 0.001)
    return {"black_seconds": round(black_seconds, 3),
            "black_fraction": round(black_seconds / total, 3),
            "frozen_seconds": round(freeze_seconds, 3),
            "frozen_fraction": round(freeze_seconds / total, 3)}


def check_geometry(actual, expected):
    problems = []
    for key in ("width", "height", "num_frames"):
        if expected.get(key) is None:
            problems.append(f"{key}: the adapter did not say what to expect")
        elif int(actual[key]) != int(expected[key]):
            problems.append(f"{key}: got {actual[key]}, expected {expected[key]}")
    if expected.get("fps") is None:
        problems.append("fps: the adapter did not say what to expect")
    elif abs(actual["fps"] - float(expected["fps"])) > 0.01:
        problems.append(f"fps: got {actual['fps']}, expected {expected['fps']}")
    return problems


def promoted_hashes(outputs_dir):
    """Hashes of this model's already promoted outputs, for duplicate detection."""
    table = {}
    index = Path(outputs_dir) / "promoted_hashes.json"
    if index.is_file():
        table = json.loads(index.read_text(encoding="utf-8"))
    return table, index


def record_environment(argv):
    """Record the interpreter that actually runs the model."""
    interpreter = str(argv[0])
    if not Path(interpreter).name.lower().startswith(("python", "bash", "sh")):
        return {"interpreter": interpreter}
    try:
        version = subprocess.run([interpreter, "-V"], capture_output=True, text=True, timeout=60)
        return {"interpreter": interpreter,
                "version": (version.stdout or version.stderr).strip()}
    except Exception as error:
        return {"interpreter": interpreter, "version_error": str(error)[:200]}


def finish(record, run_dir, code=0):
    record["ended_at_utc"] = utc_now()
    write_json_atomic(run_dir / "record.json", record)
    summary = {key: record[key] for key in
               ("status", "failure", "wall_seconds", "peak_gpu_memory_mib", "output_sha256",
                "warnings", "timing_valid", "hardware_pause") if key in record}
    print(json.dumps(summary, indent=1, default=str))
    if code:
        sys.exit(code)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--artifact-root", required=True,
                        help="host folder for this model: code/, env/, model/, outputs/, manifests/")
    parser.add_argument("--input-root", default=str(PROJECT_ROOT))
    parser.add_argument("--attempt", default=None, help="default: next free attempt number")
    parser.add_argument("--device", default="0",
                        help="GPU index or comma list for CUDA_VISIBLE_DEVICES")
    parser.add_argument("--timeout-seconds", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--min-free-gb", type=float, default=MIN_FREE_BYTES / 1024 ** 3)
    parser.add_argument("--require-idle-gpu", action="store_true",
                        help="refuse to start while another process uses the assigned GPU")
    parser.add_argument("--dry-run", action="store_true",
                        help="prepare and print, do not call the model")
    parser.add_argument("--resume", action="store_true",
                        help="skip verified accepted calls and finish journalled promotions")
    parser.add_argument("--adapter", default=None,
                        help="adapter file to use instead of the model folder's own; for tests")
    args = parser.parse_args()

    adapter = load_adapter(args.model, args.adapter)
    job = read_job(args.plan, args.job_id)
    artifact_root = Path(args.artifact_root)
    final_output = artifact_root / "outputs" / f"{args.job_id}.mp4"
    attempts_dir = artifact_root / "manifests" / args.job_id
    plan_hash = sha256_file(args.plan)
    if args.resume and not args.dry_run:
        verify_inputs(job, args.input_root)
        if resume_call(attempts_dir, final_output, plan_hash, args.job_id):
            return
    if final_output.exists():
        raise SystemExit(f"refuse overwrite: {final_output} already exists")

    if args.attempt:
        attempt = args.attempt
    else:
        used = sorted(p.name for p in attempts_dir.glob("attempt_*")) if attempts_dir.exists() else []
        attempt = f"{max((int(name[len('attempt_'):]) for name in used), default=0) + 1:03d}"
    run_dir = attempts_dir / f"attempt_{attempt}"
    run_dir.parent.mkdir(parents=True, exist_ok=True)
    try:
        run_dir.mkdir()  # atomic: two runners cannot claim the same attempt
    except FileExistsError:
        raise SystemExit(f"refuse overwrite: {run_dir} already exists")

    ctx = {"project_root": Path(args.input_root), "artifact_root": artifact_root,
           "run_dir": run_dir, "output": run_dir / "output.mp4", "job_id": args.job_id,
           "attempt": attempt, "model": args.model, "device": args.device}

    record = {"schema_version": 2, "model": args.model, "job_id": args.job_id,
              "attempt": attempt, "plan": str(args.plan), "started_at_utc": utc_now(),
              "plan_sha256": plan_hash,
              # VFBENCH_HOST names a host whose node name is random for each session (Kaggle)
              "host": os.environ.get("VFBENCH_HOST") or (
                  os.uname().nodename if hasattr(os, "uname") else os.environ.get("COMPUTERNAME", "")),
              "device": args.device, "seed": job.get("seed"), "family": job.get("family"),
              "gpu_uuid": os.environ.get("VFBENCH_GPU_UUID"),
              "execution_condition": os.environ.get("VFBENCH_EXECUTION_CONDITION", "solo"),
              "path": job.get("path"), "program_id": job.get("program_id"),
              "timeout_seconds": args.timeout_seconds, "status": "started", "warnings": []}

    if not args.dry_run:
        need = int(args.min_free_gb * 1024 ** 3)
        available = free_bytes(artifact_root)
        record["free_bytes_before"] = available
        if available < need:
            record["status"] = "technical_failure"
            record["failure"] = (f"only {available / 1024 ** 3:.1f} GB free at {artifact_root}; "
                                 f"{args.min_free_gb:.1f} GB required")
            finish(record, run_dir, 3)

    record["inputs_verified"] = verify_inputs(job, args.input_root)

    prepared = adapter.prepare(job, ctx)
    (run_dir / "prepared.json").write_text(json.dumps(prepared, indent=1, default=str), encoding="utf-8")
    call = adapter.command(job, ctx, prepared)
    (run_dir / "command.json").write_text(json.dumps(call, indent=1, default=str), encoding="utf-8")
    record["prepared"] = prepared
    record["command"] = call

    if args.dry_run:
        record["status"] = "dry_run"
        finish(record, run_dir)
        return

    env = dict(os.environ)
    # Weights are downloaded and hashed before any call; a call must never fetch files that
    # were not pinned. An adapter may set HF_HUB_OFFLINE=0 only with a recorded reason.
    env.setdefault("HF_HUB_OFFLINE", "1")
    env.setdefault("TRANSFORMERS_OFFLINE", "1")
    env.update({k: str(v) for k, v in (call.get("env") or {}).items()})
    # CUDA numbers devices fastest first by default; nvidia-smi numbers them by PCI bus. On a
    # host with two different cards, --device must mean the nvidia-smi index, which the idle
    # check and the memory samples use.
    env.setdefault("CUDA_DEVICE_ORDER", "PCI_BUS_ID")
    # Slurm owns visibility inside its allocation; overriding it can select another GPU.
    inherited = os.environ.get("CUDA_VISIBLE_DEVICES", "")
    if inherited and os.environ.get("SLURM_JOB_ID"):
        env["CUDA_VISIBLE_DEVICES"] = inherited
        record["device_from_slurm"] = inherited
    else:
        env["CUDA_VISIBLE_DEVICES"] = args.device
    record["environment"] = record_environment(call["argv"])

    occupancy = gpu_occupancy(set(args.device.split(",")))
    record["gpu_before_call"] = occupancy
    if occupancy and occupancy.get('resident_process'):
        record['runtime_lifetime'] = 'resident'
        record['warnings'].append('resident_model_loading_excluded_from_call_wall_time')
    if record["execution_condition"] == "parallel-bernini-wan":
        record["warnings"].append("shared_gpu_during_call")
    if occupancy and occupancy["other_processes"]:
        if args.require_idle_gpu:
            record["status"] = "not_started"
            record["failure"] = ("another process is using the assigned GPU, and "
                                 "--require-idle-gpu was set: " + json.dumps(occupancy["other_processes"]))
            finish(record, run_dir, 4)
        # the wall time and peak memory of this call include another job's load
        if "shared_gpu_during_call" not in record["warnings"]:
            record["warnings"].append("shared_gpu_during_call")

    sampler = GpuSampler(visible_devices=set(args.device.split(",")), model=args.model)
    if sampler.gpu_uuid:
        try:
            health = model_gpu_health(sampler.gpu_uuid, args.model)
        except Exception as error:
            health = {"at_utc": utc_now(), "healthy": False, "execution_safe": False,
                      "error": str(error)[:300]}
        record["gpu_health_before_call"] = health
        if not health["execution_safe"]:
            record.update(status="not_started", failure="GPU hardware health gate failed",
                          timing_valid=False, hardware_pause=True)
            finish(record, run_dir, 6)
        sampler.hardware_samples.append(health)
    sampler.start()
    start = time.monotonic()
    timed_out = False
    with open(run_dir / "runtime.stdout.log", "w", encoding="utf-8") as out, \
         open(run_dir / "runtime.stderr.log", "w", encoding="utf-8") as err:
        process = subprocess.Popen([str(a) for a in call["argv"]], cwd=call.get("cwd"),
                                   env=env, stdout=out, stderr=err)
        try:
            returncode = process.wait(timeout=args.timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            process.kill()
            returncode = process.wait()
    record["wall_seconds"] = round(time.monotonic() - start, 2)
    record.update(sampler.stop())
    if args.model == 'cosmos3_edge' and os.environ.get('VFBENCH_COSMOS_FORCE_COOLDOWN'):
        record['timing_valid'] = False
        record['warnings'].append('authorized_cosmos_cooling_override_20261021: timing excluded')
    if record.get("hardware_pause"):
        record["warnings"].append("hardware_health_fault: timing invalid; preserve output and pause")
    elif record.get("timing_valid") is False and not (args.model == 'cosmos3_edge' and os.environ.get('VFBENCH_COSMOS_FORCE_COOLDOWN')):
        software_thermal = any(s.get('flags', {}).get('sw_thermal_slowdown') == 'Active'
                               for s in record.get('hardware_samples', []))
        record["warnings"].append(
            ("software_thermal_slowdown_D241" if os.environ.get('VFBENCH_EXECUTION_CONDITION') == 'secondary-a10-sana-sw-thermal' else "software_thermal_slowdown_D224") + ": timing invalid; generation continued"
            if software_thermal else "hardware_power_brake: timing invalid; generation continued")
    if occupancy:
        # our own peak: the sampled peak minus what was already in use before the call
        record["peak_gpu_memory_own_mib"] = {
            index: max(0, peak - occupancy["memory_used_mib"].get(index, 0))
            for index, peak in record["peak_gpu_memory_mib"].items()}
    record["return_code"] = returncode
    record["timed_out"] = timed_out

    if timed_out:
        record["status"] = "technical_failure"
        record["failure"] = f"the call exceeded {args.timeout_seconds} seconds and was stopped"
        finish(record, run_dir, 3)

    if returncode != 0:
        record["status"] = "technical_failure"
        record["failure"] = f"model call returned {returncode}"
        finish(record, run_dir, 3)

    collect = call.get("collect_output")
    if collect and not ctx["output"].exists():
        found = sorted(Path(collect["search_dir"]).rglob(collect.get("pattern", "*.mp4")))
        if len(found) == 1:
            shutil.move(str(found[0]), str(ctx["output"]))
            record["collected_from"] = str(found[0])
        else:
            record["collect_candidates"] = [str(p) for p in found]

    if hasattr(adapter, "postprocess"):
        try:
            record["postprocess"] = adapter.postprocess(job, ctx, prepared)
        except Exception as error:
            record["status"] = "technical_failure"
            record["failure"] = f"post-processing failed: {error}"
            finish(record, run_dir, 3)

    if not ctx["output"].exists():
        record["status"] = "technical_failure"
        record["failure"] = "the call produced no output file"
        finish(record, run_dir, 3)

    decoded, decode_error = decode_whole_file(ctx["output"])
    record["decode_ok"] = decoded
    if not decoded:
        record["status"] = "technical_failure"
        record["failure"] = f"the output does not decode: {decode_error}"
        finish(record, run_dir, 3)

    actual = probe_output(ctx["output"])
    if "prepared" in inspect.signature(adapter.expected_output).parameters:
        expected = adapter.expected_output(job, prepared)
    else:
        expected = adapter.expected_output(job)
    record["output_geometry"] = actual
    record["expected_geometry"] = expected
    problems = check_geometry(actual, expected)
    if problems:
        record["status"] = "technical_failure"
        record["failure"] = "; ".join(problems)
        finish(record, run_dir, 3)

    record["content"] = content_checks(ctx["output"], actual["duration_seconds"])
    if record["content"]["black_fraction"] >= 0.5:
        record["warnings"].append("degenerate_black_output: mostly black; retain for evaluation")
    if record["content"]["frozen_fraction"] >= 0.9:
        # A still video may still be a correct Identity answer, so this is a warning, and
        # the judge decides. It is never hidden.
        record["warnings"].append("frozen_output: almost no motion")
    if record["content"]["black_fraction"] > 0:
        record["warnings"].append("black_frames_present")

    digest = sha256_file(ctx["output"])
    record["output_sha256"] = digest

    source = job.get("source_video")
    if source and digest == source.get("sha256"):
        record["warnings"].append("source_unchanged: output is byte-identical to the source")

    table, index_path = promoted_hashes(artifact_root / "outputs")
    duplicate = table.get(digest)
    if duplicate and duplicate != args.job_id:
        record["warnings"].append(f"duplicate_output: identical bytes to {duplicate}")
        record["duplicate_of"] = duplicate

    # Persist validation before promotion so a restart can finish without regenerating.
    record["status"] = "validated"
    write_json_atomic(run_dir / "record.json", record)
    promote(record, run_dir, final_output)


if __name__ == "__main__":
    main()
