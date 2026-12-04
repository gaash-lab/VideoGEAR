"""Build the VideoGEAR benchmark media in this folder and verify every file.

The media are also in the Hugging Face dataset GAASH-Lab/VideoGEAR (README: Get the data); files already
present and exact are kept. Otherwise this script downloads each provider original, checks it against its recorded SHA-256 (where recorded), applies the recorded recipe (a 5.0625 s window
for a source video, a crop, resize or format conversion for a reference image) and writes the
file at the path that `data/intake/index.jsonl` names.

Pexels and Pixabay files: each file is first requested through the provider's official API with your own free key
(one request per file). The file is then downloaded from the provider's file server: the recorded link when it is
this asset's file there (the exact file the benchmark was made from), else the file the API names. Wikimedia
Commons, Flickr and Museums Victoria files come from their public file links. Each file is then verified:

  exact     the file is byte-identical to the benchmark file (recorded SHA-256);
  verified  same content, different bytes: a 16x9 (video) or 16x16 (image) grey fingerprint of
            every frame matches the benchmark file's fingerprint (PSNR: worst frame >= 45 dB and
            mean >= 50 dB). The H.264 bytes depend on the encoder build and the CPU thread count,
            so `verified` is the normal result on another machine. Calibration: re-encodes of the
            same window on other machines and thread counts score >= 48.3 / 52.9 dB; the same
            window shifted by one frame scores <= 45.4 / 49.9 dB; another clip <= 18 dB;
  approximate  one image (a hand edit of its provider photo) that the recipe rebuilds closely, not exactly;
  failed    anything else (with the reason, e.g. a file removed at the provider);
  skipped   a Pexels or Pixabay file without its API key (set the key and run again).

API keys (free): PEXELS_API_KEY from https://www.pexels.com/api/ (1,270 files) and PIXABAY_API_KEY from
https://pixabay.com/api/docs/ (11 files), as environment variables. The script keeps to the Pexels limit of
200 requests an hour (one request per file, so about 6.5 hours for every Pexels file; a run can stop and go on:
finished and verified files are kept and need no new request). A key the provider refuses stops the run.
Photos and videos provided by Pexels (https://www.pexels.com) and Pixabay
(https://pixabay.com); every creator is named in data/intake/assets.jsonl and on the --view pages.

Usage:
  python get_videogear.py                     all 1,374 files (about 25 GB of downloads)
  python get_videogear.py --batch 7           one batch of 36 items
  python get_videogear.py --item TVE-Inverse-19
  python get_videogear.py --view              also write view/batch_NNN.html to look at the items
Needs Python 3.10+, ffmpeg and ffprobe on PATH, and `pip install numpy pillow`.
A report is written to get_videogear_report.json. Originals are deleted after use unless
--keep-originals is given.
"""

import argparse
import base64
import hashlib
import html
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).resolve().parent
UA = "VideoGEAR-get/1.1 (benchmark rebuild; https://github.com/gaash-lab/VideoGEAR)"
KEYS = {"Pexels": "PEXELS_API_KEY", "Pixabay": "PIXABAY_API_KEY"}
FP_VIDEO, FP_IMAGE, FP_WORST, FP_MEAN = (16, 9), (16, 16), 45.0, 50.0


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


SPACING = {"wikimedia.org": 10.0,  # seconds between requests per site; Wikimedia rate-limits full-size originals
           "api.pexels.com": 18.5,  # Pexels API: 200 requests an hour
           "pixabay.com": 1.0}
_last = {}


class KeyRejected(Exception):
    """The provider refused the API key: every later request would fail too, so the run stops."""


def api_json(url, headers=None, tries=6):
    """One request to a provider API, paced by SPACING. Waits on 429 (Retry-After, Pixabay's X-RateLimit-Reset in
    seconds, else 10 minutes: the Pexels limit is per hour) and backs off on network or server errors."""
    name = urllib.parse.urlsplit(url).hostname
    for k in range(tries):
        wait = SPACING.get(name, 0) - (time.monotonic() - _last.get(name, -1e9))
        if wait > 0:
            time.sleep(wait)
        _last[name] = time.monotonic()
        req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:200]
            if e.code == 401 or (e.code == 400 and "API key" in body):  # Pexels 401; Pixabay "[ERROR 400] Invalid or missing API key"
                raise KeyRejected(f"{name} refused the API key: {body}") from None
            if e.code == 429 and k < tries - 1:
                after = e.headers.get("Retry-After") or e.headers.get("X-RateLimit-Reset") or ""
                time.sleep(float(after) + 1 if after.isdigit() else 600)
                continue
            if e.code >= 500 and k < tries - 1:
                time.sleep(min(300, 10 * 2 ** k))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if k == tries - 1:
                raise
            time.sleep(min(300, 10 * 2 ** k))


def provider_urls(asset):
    """Ask the provider's official API for this asset (Pexels, Pixabay), then return the file links to try, in order:
    first the recorded link when it is this asset's file on the provider's own servers (the exact file the benchmark
    was made from; the API names files by other rules, e.g. Pexels' original photo instead of the recorded 1600 px
    copy), then the file the API names: the largest video file, the original photo (Pexels) or the 1280 px image
    (Pixabay; the size the benchmark used)."""
    pid, video, rec = str(asset["provider_id"]), asset["role"] == "source", asset["download_url"]
    key = os.environ.get(KEYS[asset["provider"]], "")
    host, path = urllib.parse.urlsplit(rec).hostname, urllib.parse.urlsplit(rec).path
    files = []
    if asset["provider"] == "Pexels":
        a = api_json(f"https://api.pexels.com/v1/{'videos/videos' if video else 'photos'}/{pid}", {"Authorization": key})
        if video:
            files = [((f.get("width") or 0) * (f.get("height") or 0), f["link"])
                     for f in a.get("video_files") or [] if f.get("link")]
            api = max(files)[1] if files else None
            own = (host == "videos.pexels.com" and path.startswith(f"/video-files/{pid}/")) or \
                  (host == "www.pexels.com" and path.rstrip("/") == f"/download/video/{pid}")  # redirects to the file
        else:
            api = (a.get("src") or {}).get("original")
            q = urllib.parse.urlsplit(rec).query  # the recorded size, e.g. auto=compress&cs=tinysrgb&w=1600: the same
            if api and q and "?" not in api:     # parameters the API's own src links use; the bare original differs
                api += "?" + q                   # in colour (28 dB), the sized link gives the benchmark's pixels
            own = host == "images.pexels.com" and path.startswith(f"/photos/{pid}/")
    else:
        q = urllib.parse.urlencode({"key": key, "id": pid})
        hits = api_json(f"https://pixabay.com/api/{'videos/' if video else ''}?{q}").get("hits") or []
        if not hits:
            raise LookupError(f"Pixabay has no file with id {pid} any more")
        if video:
            files = [((v.get("width") or 0) * (v.get("height") or 0), v["url"])
                     for v in (hits[0].get("videos") or {}).values() if v.get("url")]
            api = max(files)[1] if files else None
        else:
            api = hits[0].get("largeImageURL")
        own = host == "cdn.pixabay.com" and re.search(rf"[/-]{pid}[-_]", path) is not None
    first = [rec] if own or rec in {u for _, u in files} else []
    urls = list(dict.fromkeys(first + ([api] if api else [])))
    if not urls:
        raise LookupError(f"{asset['provider']} API names no file for id {pid}")
    return urls


def download(url, dest, tries=8):
    name = urllib.parse.urlsplit(url).hostname or ""
    host = next((h for h in SPACING if name == h or name.endswith("." + h)), name)
    for k in range(tries):
        wait = SPACING.get(host, 0) - (time.monotonic() - _last.get(host, -1e9))
        if wait > 0:
            time.sleep(wait)
        _last[host] = time.monotonic()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=600) as r, open(dest, "wb") as out:
                shutil.copyfileobj(r, out)
                want = r.headers.get("Content-Length")
            if want and want.isdigit() and dest.stat().st_size != int(want):  # a connection cut mid-file
                raise ConnectionError(f"got {dest.stat().st_size} of {want} bytes")
            return
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead) as e:
            code = getattr(e, "code", None)
            if code in (403, 404, 410) or k == tries - 1:
                raise
            after = e.headers.get("Retry-After") if code == 429 and e.headers else None
            # 429: the provider's Retry-After, else a growing wait; other errors: a short back-off
            time.sleep(float(after) if after and after.isdigit() else 60 * (k + 1) if code == 429 else min(120, 10 * 2 ** k))


def fingerprint(path, video):
    """Grey thumbnails of every frame (area scaling), as raw bytes: 16x9 per frame, or 16x16 for an image."""
    w, h = FP_VIDEO if video else FP_IMAGE
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"scale={w}:{h}:flags=area,format=gray",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return raw


def fp_psnr(a, b, video):
    """(worst frame, mean) PSNR of two fingerprints; None if the frame counts differ."""
    w, h = FP_VIDEO if video else FP_IMAGE
    x = np.frombuffer(a, np.uint8).reshape(-1, h, w).astype(np.float32)
    y = np.frombuffer(b, np.uint8).reshape(-1, h, w).astype(np.float32)
    if x.shape != y.shape:
        return None
    mse = ((x - y) ** 2).mean(axis=(1, 2))
    p = np.where(mse == 0, 99.0, 10 * np.log10(255 ** 2 / np.maximum(mse, 1e-9)))
    return float(p.min()), float(p.mean())


def probe(path):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries",
                                   "stream=codec_type,width,height,r_frame_rate,nb_read_frames", "-of", "json",
                                   str(path)], capture_output=True, text=True, check=True).stdout)["streams"]
    v = [s for s in j if s["codec_type"] == "video"][0]
    n, d = map(int, v["r_frame_rate"].split("/"))
    return {"w": v["width"], "h": v["height"], "fps": n / d, "frames": int(v["nb_read_frames"]),
            "audio": any(s["codec_type"] == "audio" for s in j)}


def window_args(r):
    """The recorded D158 cut: the ffmpeg arguments of the benchmark's own cut command."""
    crop = r.get("crop")
    vf = (f"{r['pre_filter']}," if r.get("pre_filter") else "") + \
         (f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]}," if crop else "") + \
         "scale=1280:720:flags=lanczos,setsar=1,fps=16"
    return ["-ss", f"{float(r['start_s']):.3f}", "-i", "SRC", "-vf", vf, "-frames:v", "81", "-an",
            "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "OUT"]


def apply_recipe(r, src, out, threads=None):
    kind = r["kind"]
    if kind == "video_window":
        args = [str(src) if a == "SRC" else str(out) if a == "OUT" else a for a in window_args(r)]
        if threads is not None:
            args[-1:-1] = ["-threads", str(threads)]
        subprocess.run(["ffmpeg", "-v", "error", "-y"] + args, check=True)
        return
    if kind == "as_downloaded":
        shutil.copyfile(src, out)
        return
    im = Image.open(src).convert("RGB")
    if kind == "fit_jpeg":
        target = tuple(r["size"])
        if max(im.size) > 2048:
            im.thumbnail((2048, 2048), Image.LANCZOS)
        if im.size != target:
            im.thumbnail(target, Image.LANCZOS)
        im.save(out, "JPEG", quality=r["quality"])
    elif kind == "crop_jpeg":
        im.crop(tuple(r["box"])).save(out, "JPEG", quality=r["quality"])
    elif kind == "crop_resize_jpeg":
        im.crop(tuple(r["box"])).resize(tuple(r["size"]), Image.LANCZOS).save(out, "JPEG", quality=r["quality"])
    elif kind == "convert_jpeg":
        extra = {"subsampling": r["subsampling"]} if "subsampling" in r else {}
        im.save(out, "JPEG", quality=r["quality"], **extra)
    elif kind == "crop_fill_jpeg":  # a crop whose left strip was painted with the background (a hand edit, approximated)
        import numpy as np
        c = np.asarray(im.crop(tuple(r["box"])).resize(tuple(r["size"]), Image.LANCZOS)).copy()
        c[:, :r["fill_width"]] = c[:, r["fill_from_x"]:r["fill_from_x"] + 1]  # each row: the background value at fill_from_x
        Image.fromarray(c).save(out, "JPEG", quality=r["quality"])
    elif kind == "composite_frame":  # the provider texture stretched into a drawn frame on a wall above a floor
        from PIL import ImageDraw
        canvas = Image.new("RGB", tuple(r["size"]), tuple(r["wall"]))
        d = ImageDraw.Draw(canvas)
        d.rectangle((0, r["floor_y"], r["size"][0] - 1, r["size"][1] - 1), fill=tuple(r["floor"]))
        x0, y0, x1, y1 = r["frame"]
        d.rectangle((x0, y0, x1 - 1, y1 - 1), fill=tuple(r["frame_outer"]))
        o = r["outer_band"]
        d.rectangle((x0 + o, y0 + o, x1 - 1 - o, y1 - 1 - o), fill=tuple(r["frame_inner"]))
        tx0, ty0, tx1, ty1 = r["texture"]
        canvas.paste(im.resize((tx1 - tx0, ty1 - ty0), Image.LANCZOS), (tx0, ty0))
        canvas.save(out, "JPEG", quality=r["quality"])
    else:
        raise ValueError(f"unknown recipe {kind}")


def build(asset, cache, keep, threads=None):
    """Download, check the original, apply the recipe, verify. Returns a status record."""
    out = ROOT / asset["file"]
    video = asset["role"] == "source"
    status = {"file": asset["file"], "item": asset["item"]}
    if out.exists():  # a file from an earlier run: keep it when it is exact or verified (no new download)
        if sha256(out) == asset["sha256"]:
            return {**status, "result": "exact", "note": "already present"}
        if verify(out, asset, video)[0]:
            return {**status, "result": "verified", "note": "already present"}
    if asset["provider"] in KEYS and not os.environ.get(KEYS[asset["provider"]]):
        return {**status, "result": "skipped", "reason": f"set {KEYS[asset['provider']]} (see the top of this script)"}
    out.parent.mkdir(parents=True, exist_ok=True)
    src = cache / (hashlib.sha1(asset["download_url"].encode()).hexdigest()[:16] + ".orig")
    try:
        if not src.exists():
            urls = provider_urls(asset) if asset["provider"] in KEYS else [asset["download_url"]]
            for n, url in enumerate(urls):
                try:
                    download(url, src)
                    break
                except urllib.error.HTTPError as e:  # the recorded file is gone: take the file the API names
                    if e.code not in (403, 404, 410) or n == len(urls) - 1:
                        raise
            if url != asset["download_url"]:
                status["link"] = f"the recorded link is gone; used the file the provider's API names: {url}"
        got = sha256(src)
        want = asset.get("original_sha256")
        status["original"] = "not recorded" if not want else "match" if got == want else "CHANGED at the provider"
        apply_recipe(asset["recipe"], src, out, threads)
    except KeyRejected:
        raise
    except Exception as e:  # a removed file, a network error or an unreadable original
        if isinstance(e, urllib.error.HTTPError) and e.code in (404, 410):
            return {**status, "result": "failed", "reason": f"removed at the provider (HTTP {e.code}): {e.url}"[:300]}
        return {**status, "result": "failed", "reason": f"{type(e).__name__}: {e}"[:300]}
    finally:
        if not keep and src.exists():
            src.unlink()
    if sha256(out) == asset["sha256"]:
        return {**status, "result": "exact"}
    ok, detail = verify(out, asset, video)
    status.update(detail)
    if ok:
        return {**status, "result": "verified"}
    if asset["recipe"].get("approximate") and "fingerprint_psnr_worst_mean" in detail:  # a hand edit, approximated
        return {**status, "result": "approximate", "reason": asset["recipe"]["note"]}
    return {**status, "result": "failed", "reason": detail.get("reason", "content differs from the benchmark file")}


def verify(out, asset, video):
    """(same content?, details): the benchmark format for a video, then the fingerprint rule."""
    try:
        if video:
            p = probe(out)
            if (p["w"], p["h"], round(p["fps"], 3), p["frames"], p["audio"]) != (1280, 720, 16.0, 81, False):
                return False, {"reason": f"format {p}"}
        score = fp_psnr(fingerprint(out, video), base64.b64decode(asset["fingerprint"]), video)
    except (subprocess.CalledProcessError, ValueError, KeyError, IndexError) as e:  # an unreadable or cut file
        return False, {"reason": f"unreadable file: {type(e).__name__}"}
    if score is None:
        return False, {"reason": "content differs from the benchmark file (frame count)"}
    detail = {"fingerprint_psnr_worst_mean": [round(score[0], 1), round(score[1], 1)]}
    return score[0] >= FP_WORST and score[1] >= FP_MEAN, detail


def write_view(items, assets_by_file, folder):
    """One HTML page per batch: inputs, the prompt of each path and the expected success."""
    folder.mkdir(exist_ok=True)
    by_batch = {}
    for it in items:
        by_batch.setdefault(it["batch"], []).append(it)
    for b, rows in sorted(by_batch.items()):
        cards = []
        for it in sorted(rows, key=lambda r: r["id"]):
            media = []
            for a in filter(None, [it.get("source_video"), *(it.get("reference_images") or [])]):
                rel = "../" + a["file"]
                tag = (f'<video src="{rel}" controls muted loop width="320"></video>' if a["role"] == "source"
                       else f'<img src="{rel}" width="200">')
                lic = assets_by_file.get(a["file"], {})
                media.append(f'<figure>{tag}<figcaption>{html.escape(a["asset_name"])}<br><small>'
                             f'{html.escape(lic.get("provider", ""))}, {html.escape(lic.get("creator") or "")}, '
                             f'{html.escape(lic.get("license", ""))}</small></figcaption></figure>')
            paths = it.get("paths") or {"single path": it["prompt"]}
            prompts = "".join(f"<p><b>{html.escape(k)}</b>: {html.escape(v)}</p>" for k, v in paths.items())
            cards.append(f'<section><h2>{it["id"]} <small>{it["task"]} / {it["law"]}</small></h2>'
                         f'<div class="m">{"".join(media) or "<i>text only (T2V)</i>"}</div>{prompts}'
                         f'<p><b>Expected success</b>: {html.escape(it["expected_success"])}</p></section>')
        (folder / f"batch_{b:03d}.html").write_text(
            f"<!doctype html><meta charset=utf-8><title>VideoGEAR batch {b}</title><style>body{{font:14px sans-serif;"
            f"max-width:1100px;margin:auto}}section{{border-bottom:1px solid #ccc;padding:8px 0}}.m{{display:flex;"
            f"gap:8px;flex-wrap:wrap}}figure{{margin:0}}small{{color:#555}}</style><h1>VideoGEAR batch {b}</h1>"
            + "".join(cards), encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--batch", type=int, action="append", help="build only this batch (repeatable)")
    ap.add_argument("--item", action="append", help="build only this item id (repeatable)")
    ap.add_argument("--view", action="store_true", help="write view/batch_NNN.html pages")
    ap.add_argument("--keep-originals", action="store_true")
    args = ap.parse_args(argv)
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise SystemExit(f"{tool} is not on PATH")
    items = [json.loads(l) for l in open(ROOT / "data/intake/index.jsonl", encoding="utf-8") if l.strip()]
    assets = [json.loads(l) for l in open(ROOT / "data/intake/assets.jsonl", encoding="utf-8") if l.strip()]
    chosen = {it["id"] for it in items if (not args.batch or it["batch"] in args.batch)
              and (not args.item or it["id"] in args.item)}
    todo = [a for a in assets if a["item"] in chosen]
    cache = Path(tempfile.mkdtemp(prefix="videogear_originals_"))
    report, counts = [], {}
    stop = None
    for n, a in enumerate(todo, 1):
        try:
            s = build(a, cache, args.keep_originals)
        except KeyRejected as e:
            stop = f"stopped: {str(e).rstrip('.')}. Check {KEYS[a['provider']]} and run again (finished files are kept)."
            break
        report.append(s)
        counts[s["result"]] = counts.get(s["result"], 0) + 1
        print(f"[{n}/{len(todo)}] {s['result']:8s} {a['file']}" + (f"  ({s.get('reason')})" if s.get("reason") else ""),
              flush=True)
    (ROOT / "get_videogear_report.json").write_text(json.dumps({"counts": counts, "files": report}, indent=1),
                                                     encoding="utf-8")
    if args.view:
        write_view([it for it in items if it["id"] in chosen], {a["file"]: a for a in assets}, ROOT / "view")
    print("done:", counts, "| report: get_videogear_report.json" + (" | pages: view/" if args.view else ""))
    print("Photos and videos provided by Pexels (https://www.pexels.com) and Pixabay (https://pixabay.com); "
          "creators and licences: data/intake/assets.jsonl")
    if counts.get("skipped"):
        print(f"{counts['skipped']} files skipped: set PEXELS_API_KEY / PIXABAY_API_KEY and run again")
    if not args.keep_originals:
        shutil.rmtree(cache, ignore_errors=True)
    if stop:
        print(stop)
        return 2
    return 0 if not counts.get("failed") else 1


if __name__ == "__main__":
    sys.exit(main())
