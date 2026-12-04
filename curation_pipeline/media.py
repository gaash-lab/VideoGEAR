"""Media tools of the curation pipeline (D193 addendum 2): the D158 cut, review evidence, media screens.

  python curation_pipeline/media.py sheets <video> <out_dir>        dense 4 fps sheets + full frames + scene scan
  python curation_pipeline/media.py overview <provider_file> <out>  2 fps sheet of a whole provider original
  python curation_pipeline/media.py screen <file>                   letterbox, motion, retention, scene scan

Merged from both `_fixpass/fixpass.py` forks (curator_B's is the newer one; read-only copies). Provider originals
are cached in %TEMP%, never in the dataset folder (SRC14).
"""

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

import cv2
import numpy as np

CACHE = Path(tempfile.gettempdir()) / "videogear_provider_cache"
FRAMES, FPS, SIZE, LENGTH = 81, 16, (1280, 720), 81 / 16  # D158: 5.0625 s
STAMP = ("drawtext=fontfile='C\\:/Windows/Fonts/arialbd.ttf':text='%{pts\\:hms}':x=6:y=6:"
         "fontsize=28:fontcolor=yellow:box=1:boxcolor=black")
DARK, COVERAGE, LETTERBOX_LIMIT = 18, 0.96, 0.15  # check_letterbox.py values (MED13)


def fetch(url):
    """Download a provider file once into the cache. (path, sha256, final url)."""
    CACHE.mkdir(exist_ok=True)
    key = hashlib.sha1(url.encode()).hexdigest()[:16]
    urlf = CACHE / (key + ".url")
    hits = [h for h in CACHE.glob(key + ".*") if h.suffix != ".url"]
    if hits and urlf.exists():
        f, final = hits[0], urlf.read_text()
    else:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (VideoGEAR curation)"})
        with urllib.request.urlopen(req, timeout=900) as r:
            final = r.geturl()
            f = CACHE / (key + (Path(final.split("?")[0]).suffix or ".bin"))
            with open(f, "wb") as out:
                shutil.copyfileobj(r, out)
        urlf.write_text(final)
    return f, hashlib.sha256(f.read_bytes()).hexdigest(), final


def vprobe(path):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                                   "-show_entries", "stream=width,height,r_frame_rate,nb_read_frames",
                                   "-of", "json", str(path)], capture_output=True, text=True,
                                  check=True).stdout)["streams"][0]
    n, d = j["r_frame_rate"].split("/")
    return {"w": j["width"], "h": j["height"], "fps": int(n) / int(d), "frames": int(j["nb_read_frames"])}


def has_audio(path):
    return bool(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                                "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip())


def scene_scan(video, thr=0.2):
    sc = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(video), "-vf", f"select='gt(scene,{thr})',showinfo",
                         "-an", "-f", "null", "-"], capture_output=True, text=True).stderr
    return [float(x) for x in re.findall(r"pts_time:([\d.]+)", sc)]


def cut(src, start, crop, out, length=None, pre=None):
    """D158 cut: one 81-frame, 16 fps, 1280x720 window from the provider original (SRC8, SRC9, SRC3).
    crop = [x, y, w, h] in provider pixels or None; length = 4.60-5.57 s retimed to 81 frames;
    pre = "decimate=cycle=5" only (24 fps pulled up to 30 fps). Returns the exact ffmpeg command."""
    sp = vprobe(src)
    if crop:
        x, y, w, h = crop
        if x < 0 or y < 0 or x + w > sp["w"] or y + h > sp["h"]:
            raise ValueError(f"crop {crop} outside the provider frame {sp['w']}x{sp['h']}")
        if w < 1280 or h < 720 or abs(w / h - 16 / 9) > 0.01:
            raise ValueError(f"crop {crop} must be 16:9 and at least 1280x720 (no upscaling)")
    elif sp["w"] < 1280 or sp["h"] < 720 or abs(sp["w"] / sp["h"] - 16 / 9) > 0.01:
        raise ValueError(f"provider frame {sp['w']}x{sp['h']} needs a 16:9 crop of at least 1280x720")
    if sp["fps"] < FPS:
        raise ValueError(f"source frame rate {sp['fps']:.2f} is below 16 fps")
    retime = ""
    if length is not None:
        if not LENGTH / 1.1 <= float(length) <= 5.57:
            raise ValueError(f"retime length {length} outside {LENGTH / 1.1:.9f}-5.57 s")
        retime = f",setpts={LENGTH / float(length):.6f}*PTS"
    if pre not in (None, "decimate=cycle=5"):
        raise ValueError(f"pre filter not allowed: {pre}")
    vf = (f"{pre}," if pre else "") + (f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]}," if crop else "") + \
        f"scale=1280:720:flags=lanczos,setsar=1{retime},fps=16"
    args = ["-ss", f"{start:.3f}"] + (["-t", f"{float(length):.3f}"] if length is not None else []) + \
        ["-i", "SRC", "-vf", vf, "-frames:v", "81", "-an", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
         "OUT"]
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + [str(src) if a == "SRC" else str(out) if a == "OUT" else a
                                                      for a in args], check=True)
    v = vprobe(out)
    if (v["w"], v["h"], v["frames"], round(v["fps"], 3)) != (1280, 720, 81, 16.0) or has_audio(out):
        raise ValueError(f"cut check failed: {v}")
    return "ffmpeg " + " ".join("<provider_file>" if a == "SRC" else "video.mp4" if a == "OUT" else a for a in args)


def contact_sheet(video, out):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf", "fps=12/5.0625,scale=480:-1,tile=4x3",
                    "-frames:v", "1", str(out)], check=True)


def check_sheets(video, out_dir, name, detail_crop=None):
    """HARD RULE evidence for a 5.06 s clip: 4 fps dense sheets (0-3 s, 3-5.06 s) with time stamps, full frames
    0, 16, 32, 48, 64, 80, and the scene scan. Returns the paths and the scene hits."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    if detail_crop is not None:
        v = vprobe(video)
        if len(detail_crop) != 4 or any(not isinstance(k, int) for k in detail_crop):
            raise ValueError("detail crop needs four integer provider pixels")
        x, y, w, h = detail_crop
        if min(x, y) < 0 or min(w, h) <= 0 or x + w > v["w"] or y + h > v["h"]:
            raise ValueError("detail crop is outside the inspected frame")
    for start in (0, 3):
        paths.append(out / f"{name}_dense_{start:02d}s.jpg")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-t", "3", "-i", str(video), "-vf",
                        f"fps=4,scale=400:-1,setpts=PTS+{start}/TB,{STAMP},tile=4x3", "-frames:v", "1",
                        str(paths[-1])], check=True)
    sel = "+".join(f"eq(n\\,{k})" for k in (0, 16, 32, 48, 64, 80))
    paths.append(out / f"{name}_full.jpg")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf",
                    f"select='{sel}',{STAMP},tile=2x3", "-frames:v", "1", "-fps_mode", "passthrough",
                    str(paths[-1])], check=True)
    # every frame of the 81-frame clip: a 1-3 frame event between the 4 fps samples is not missed
    paths.append(out / f"{name}_every_frame.jpg")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf",
                    "scale=320:-2,drawtext=fontfile='C\\:/Windows/Fonts/arialbd.ttf':text='%{n}':x=4:y=4:"
                    "fontsize=18:fontcolor=yellow:box=1:boxcolor=black,tile=9x9",
                    "-frames:v", "1", str(paths[-1])], check=True)
    if detail_crop is not None:
        x, y, w, h = detail_crop
        paths.append(out / f"{name}_detail_every_frame.jpg")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf",
                        f"crop={w}:{h}:{x}:{y},tile=9x9", "-frames:v", "1", str(paths[-1])], check=True)
    return paths, scene_scan(video)


def overview(src, out):
    """SRC19: a 2 fps sheet of the WHOLE provider original, to choose a window from all of it."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(src)], capture_output=True, text=True, check=True).stdout)
    n = int(dur * 2) + 1
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf",
                    f"fps=2,scale=320:-1,{STAMP},tile=8x{(n + 7) // 8}", "-frames:v", "1", str(out)], check=True)
    return out


# ---- screens (MED8, MED13, MED14): numbers for the validator; hits above a limit go to a person -------------
def bar_share(frame):
    """Share of the width (and of the height) that black bars take at the edges (check_letterbox.py rule,
    extended to the top and bottom). A dark scene is not a letterbox."""
    grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
    out = []
    for axis in (0, 1):  # axis 0: columns (left/right bars), axis 1: rows (top/bottom bars)
        is_bar = (grey <= DARK).mean(axis=axis) >= COVERAGE
        n = is_bar.size
        a = next((k for k in range(n) if not is_bar[k]), n)
        b = next((k for k in range(n - a) if not is_bar[n - 1 - k]), n - a)
        share = (a + b) / n
        middle = grey[:, a:n - b] if axis == 0 else grey[a:n - b, :]
        if share == 0 or share >= 0.90 or middle.size == 0 or float(middle.mean()) < DARK * 2.5:
            share = 0.0
        out.append(round(share, 4))
    return out


def read_frames(video, size=None):
    cap = cv2.VideoCapture(str(video))
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(cv2.resize(f, size) if size else f)
    cap.release()
    return frames


def screen_video(video):
    """letterbox [width share, height share] (max of 5 frames), motion (mean absolute grey change between
    frames, 0-255 scale), retention (share of first-frame track points still tracked inside the frame at the
    last frame)."""
    frames = read_frames(video)
    if not frames:
        return {"error": "no frames"}
    picks = [frames[min(int(len(frames) * (k + 0.5) / 5), len(frames) - 1)] for k in range(5)]
    shares = [bar_share(f) for f in picks]
    small = [cv2.cvtColor(cv2.resize(f, (320, 180)), cv2.COLOR_BGR2GRAY) for f in frames]
    diffs = [float(np.abs(a.astype(np.int16) - b.astype(np.int16)).mean()) for a, b in zip(small, small[1:])]
    pts = cv2.goodFeaturesToTrack(small[0], maxCorners=300, qualityLevel=0.01, minDistance=6)
    retention = None
    if pts is not None and len(pts) >= 10:
        alive, p = np.ones(len(pts), bool), pts
        for a, b in zip(small, small[1:]):
            p, st, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, winSize=(21, 21), maxLevel=3)
            alive &= st.ravel() == 1
            inside = (p[:, 0, 0] >= 0) & (p[:, 0, 0] < 320) & (p[:, 0, 1] >= 0) & (p[:, 0, 1] < 180)
            alive &= inside
        retention = round(float(alive.mean()), 3)
    return {"letterbox": [max(s[0] for s in shares), max(s[1] for s in shares)],
            "motion": round(float(np.mean(diffs)), 3) if diffs else 0.0,
            "motion_max": round(max(diffs), 3) if diffs else 0.0, "retention": retention}


def original_motion(src, start, length=None):
    """P2, MED8: motion of the chosen interval of the provider original at its own frame rate (no 16 fps
    resampling, whole frame), given as a 16 fps equivalent (mean grey change per frame x native fps / 16), so the
    MED8 floor of the installed clips applies."""
    fps = vprobe(src)["fps"]
    span = float(length) if length else LENGTH
    with tempfile.TemporaryDirectory() as d:
        clip = Path(d) / "interval.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-t", f"{span:.3f}", "-i", str(src),
                        "-vf", "scale=320:180", "-an", "-c:v", "libx264", "-crf", "18", str(clip)], check=True)
        grey = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in read_frames(clip)]
    diffs = [float(np.abs(a.astype(np.int16) - b.astype(np.int16)).mean()) for a, b in zip(grey, grey[1:])]
    return {"start_s": float(start), "end_s": round(float(start) + span, 4), "native_fps": round(fps, 3),
            "frames": len(grey), "motion": round(float(np.mean(diffs)) * fps / FPS, 3) if diffs else 0.0}


def screen_image(path):
    img = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)
    return {"letterbox": bar_share(img)} if img is not None else {"error": "unreadable"}


def detail_sheet(video, out, rect):
    """Read all 81 native-pixel detail crops without text over the detail."""
    return check_sheets(video, out, Path(video).parent.name, rect)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) == 5 and sys.argv[1] == "detail":
        print(detail_sheet(Path(sys.argv[2]), sys.argv[3], [int(k) for k in sys.argv[4].split(",")]))
    elif len(sys.argv) == 4 and sys.argv[1] == "sheets":
        print(check_sheets(Path(sys.argv[2]), sys.argv[3], Path(sys.argv[2]).parent.name))
    elif len(sys.argv) == 4 and sys.argv[1] == "overview":
        print(overview(Path(sys.argv[2]), Path(sys.argv[3])))
    elif len(sys.argv) == 3 and sys.argv[1] == "screen":
        p = Path(sys.argv[2])
        print(screen_video(p) if p.suffix == ".mp4" else screen_image(p), scene_scan(p) if p.suffix == ".mp4" else "")
    else:
        raise SystemExit(__doc__)
