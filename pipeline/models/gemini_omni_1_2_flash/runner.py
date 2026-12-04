#!/usr/bin/env python3
"""One Gemini Omni 1.2 Flash call through the Gemini API (Interactions API).

Request format as in Google's Omni guide (https://aistudio.google.com/docs/omni, read 2026-11-07):
media blocks ({"type": "video"|"image", "uri": <Files API uri>}) then {"type": "text"};
response_format {"type": "video", resolution, aspect_ratio, duration, delivery};
generation_config {"seed", "video_config": {"task"}}; result in interaction.output_video.data (base64).
The prompt is sent unchanged (D159); no prompt is added (no "single shot" text).

The key is read from GEMINI_API_KEY and never written. No retry here: a retry is a new attempt
in run_call.py (new attempt id). Exit 0 = video written; 3 = the service returned no video
(meta.json keeps status, errors and any text the service gave, for a person to classify as
refusal or technical failure); any exception = technical failure (traceback in stderr).

API version v1beta: on 2026-11-14 models.list showed gemini-omni-1.2-flash only on v1beta (v1: 404).
The call runs in the background with store=True and its interaction id goes into meta.json at once,
so a lost connection never forces a second paid call: a new attempt with
VFBENCH_GEMINI_FETCH_ID=<job_id>=<interaction_id> downloads the stored result (GET
/v1beta/interactions/{id}) without uploading or generating anything.
"""
import argparse, base64, json, os, sys, time
from datetime import datetime, timezone
from pathlib import Path

from google import genai

ROOT = Path(__file__).resolve().parents[3]
POLL_SECONDS, UPLOAD_LIMIT_SECONDS, CALL_LIMIT_SECONDS, CREATE_TIMEOUT_SECONDS = 10, 600, 1800, 120
API_VERSION = "v1beta"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def state(f):
    s = f.state
    return str(getattr(s, "name", s))


def upload(client, path, log):
    f = client.files.upload(file=str(path))
    start = time.monotonic()
    while state(f) == "PROCESSING":
        if time.monotonic() - start > UPLOAD_LIMIT_SECONDS:
            raise TimeoutError(f"upload still processing after {UPLOAD_LIMIT_SECONDS} s: {path}")
        time.sleep(POLL_SECONDS)
        f = client.files.get(name=f.name)
    if state(f) != "ACTIVE":
        raise RuntimeError(f"upload ended in state {state(f)}: {path}")
    log.append({"local": str(path.relative_to(ROOT)), "name": f.name, "uri": f.uri,
                "mime_type": f.mime_type, "state": state(f)})
    return f


def dump(interaction):
    d = interaction.model_dump(mode="json", exclude_none=True)
    if isinstance(d.get("output_video"), dict) and "data" in d["output_video"]:
        d["output_video"]["data"] = f"<{len(d['output_video']['data'])} base64 characters, written to the output file>"
    for step in d.get("steps") or []:   # the same video may be repeated inside the steps
        for c in (step.get("content") or []) if isinstance(step, dict) else []:
            if isinstance(c, dict) and isinstance(c.get("data"), str) and len(c["data"]) > 1000:
                c["data"] = f"<{len(c['data'])} base64 characters>"
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--meta", required=True)
    a = ap.parse_args()
    job = json.loads(Path(a.job).read_text(encoding="utf-8"))
    s = job["settings"]
    meta = {"job_id": job["job_id"], "started_utc": now(), "model": s["model"], "uploads": []}

    def save(**extra):
        meta.update(extra, ended_utc=now())
        Path(a.meta).write_text(json.dumps(meta, indent=1, ensure_ascii=False, default=str), encoding="utf-8")

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options={"api_version": API_VERSION})
    fetch = os.environ.get("VFBENCH_GEMINI_FETCH_ID")
    if fetch:                                       # recovery: no upload, no generation, no new charge
        fetch_job, _, fetch_id = fetch.partition("=")
        if fetch_job != job["job_id"] or not fetch_id:
            raise SystemExit(f"VFBENCH_GEMINI_FETCH_ID is for {fetch_job!r}, not {job['job_id']!r}")
        meta["fetched_interaction_id"] = fetch_id
        save()
        finish(client, client.interactions.get(id=fetch_id), time.monotonic(), meta, save, a.output)
        return
    blocks = []
    if job.get("source_video"):
        f = upload(client, ROOT / job["source_video"]["local"], meta["uploads"])
        blocks.append({"type": "video", "uri": f.uri})
    for ref in job.get("reference_images") or []:    # plan order = reference_order
        f = upload(client, ROOT / ref["local"], meta["uploads"])
        blocks.append({"type": "image", "uri": f.uri})
    blocks.append({"type": "text", "text": job["prompt"]})
    request = {
        "model": s["model"],
        "input": blocks,
        "response_format": {"type": "video", "resolution": s["resolution"], "aspect_ratio": s["aspect_ratio"],
                            "duration": s["duration"], "delivery": s["delivery"]},
        "generation_config": {"seed": s["seed"], "video_config": {"task": job["task_mode"]}},
        "background": True,
        "store": True,
    }
    if job["task_mode"] == "edit":
        # 2026-11-14, Google refused (HTTP 400, not charged) "Duration cannot be set in response format for edit task."
        # and "Aspect ratio cannot be set in response format for edit task.". Google's REST edit example sends only
        # {"type": "video"}: so does this runner. Size and length then follow the source video (1280x720, 5.06 s).
        request["response_format"] = {"type": "video"}
        meta["edit_response_format"] = "only type video (Google's edit example); size and length follow the source"
    meta["request"] = request
    save()

    start = time.monotonic()
    interaction = client.interactions.create(**request, timeout=CREATE_TIMEOUT_SECONDS)
    meta["interaction_id"] = interaction.id         # written before any wait: recover with VFBENCH_GEMINI_FETCH_ID
    save()
    finish(client, interaction, start, meta, save, a.output)


def poll(client, interaction_id, meta, tries=6):
    """A status read is free; a passing network error must not end a paid call."""
    for n in range(tries):
        try:
            return client.interactions.get(id=interaction_id)
        except Exception as e:                      # noqa: BLE001 - logged, then raised after the last try
            meta.setdefault("poll_errors", []).append(f"{now()} {type(e).__name__}: {str(e)[:200]}")
            if n == tries - 1:
                raise
            time.sleep(POLL_SECONDS * (n + 1))


def finish(client, interaction, start, meta, save, output):
    while interaction.status in ("queued", "in_progress"):
        if time.monotonic() - start > CALL_LIMIT_SECONDS:
            save(service=dump(interaction), outcome="timeout")
            raise TimeoutError(f"interaction {interaction.id} still {interaction.status} after {CALL_LIMIT_SECONDS} s")
        time.sleep(POLL_SECONDS)
        interaction = poll(client, interaction.id, meta)
    meta["service_seconds"] = round(time.monotonic() - start, 2)

    video = interaction.output_video
    if interaction.status != "completed" or video is None or not video.data:
        save(service=dump(interaction), outcome="no_video")
        print(f"no video: status {interaction.status}", file=sys.stderr)
        sys.exit(3)
    data = video.data if isinstance(video.data, (bytes, bytearray)) else base64.b64decode(video.data)
    Path(output).write_bytes(data)
    save(service=dump(interaction), outcome="video", output_bytes=len(data), output_mime_type=video.mime_type,
         service_model=getattr(interaction, "model", None))
    if getattr(interaction, "model", None) != meta["model"]:   # video and meta kept; the attempt is marked failed
        raise SystemExit(f"service reports model {getattr(interaction, 'model', None)!r}, requested {meta['model']!r}")


if __name__ == "__main__":
    main()
