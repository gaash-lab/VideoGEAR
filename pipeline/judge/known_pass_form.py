#!/usr/bin/env python3
"""Owner check form for the known-pass videos (D326 (b), owner decisions item 1; curator_A, 2026-11-22: "make an html
similar to the judge forms").

One page per item: the built video of each path beside the source, the reference image, the prompt of that path, the
expected success and the contact sheet. One question per video: does it do exactly what its prompt asks, in the asked
order? Answers stay in the browser (localStorage) and leave as a CSV (Export). The form links the media in place (no
copies, D265). Claude's notes on the sheets are not shown (the curators' check is their own).

    python -B -X utf8 pipeline/judge/known_pass_form.py   # artifacts/judge_v2/known_pass/check_form.html
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KP = ROOT / "artifacts/judge_v2/known_pass"
TABLE = ROOT / "pipeline/configs/judge_v2/known_pass.json"
OUT = KP / "check_form.html"
UP = "../../../"  # from the form to the project root


def main():
    index = {}
    for line in (ROOT / "data/intake/index.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        index[r["id"]] = r
    items = []
    for t in json.loads(TABLE.read_text(encoding="utf-8"))["items"]:
        r = index[t["item"]]
        videos = []
        for key, p in t["paths"].items():
            assert (ROOT / p["file"]).exists(), p["file"]
            videos.append({"path": key, "file": UP + p["file"],
                           "prompt": r["prompt"] if key == "single" else r["paths"][key]})
        refs = [{"file": UP + x["file"], "label": x.get("asset_name") or x.get("slug") or "reference"}
                for x in (r["reference_images"] or [])]
        for x in refs + [{"file": UP + r["source_video"]["file"]}]:
            assert (ROOT / x["file"][len(UP):]).exists(), x["file"]
        sheet = KP / "sheets" / f"{t['item']}.jpg"
        assert sheet.exists(), sheet
        items.append({"item": t["item"], "task": t["task"], "law": t["law"], "source": UP + r["source_video"]["file"],
                      "references": refs, "videos": videos, "expected": r["expected_success"],
                      "sheet": f"sheets/{t['item']}.jpg"})
    html = TEMPLATE.replace("/*DATA*/null", json.dumps({"items": items}, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)}: {len(items)} items, {sum(len(i['videos']) for i in items)} videos")


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Known-pass check</title>
<style>
  :root { --bg:#f4f5f8; --card:#fff; --ink:#1b1f2a; --muted:#6b7280; --line:#e3e6ec; --accent:#3b5bdb; --accent-soft:#e8edff;
          --yes:#2f9e44; --yes-soft:#e6f6ea; --no:#e03131; --no-soft:#fdecec; --ct:#868e96; --ct-soft:#f1f3f5; --radius:14px;
          --shadow:0 1px 2px rgba(16,24,40,.06),0 4px 16px rgba(16,24,40,.06); }
  @media (prefers-color-scheme: dark) { :root { --bg:#12141a; --card:#1b1e27; --ink:#e9ecf2; --muted:#9aa3b2; --line:#2c313d;
          --accent:#7c96ff; --accent-soft:#252c47; --yes:#51cf66; --yes-soft:#1d3324; --no:#ff6b6b; --no-soft:#3a2024; --ct:#adb5bd; --ct-soft:#262a33; } }
  * { box-sizing:border-box; }
  html,body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.5 "Segoe UI",system-ui,sans-serif; }
  button { font:inherit; color:inherit; cursor:pointer; }
  header { position:sticky; top:0; z-index:3; display:flex; flex-wrap:wrap; align-items:center; gap:14px; padding:10px 20px;
           background:var(--card); border-bottom:1px solid var(--line); }
  .brand { font-weight:700; } .brand span { color:var(--muted); font-weight:500; }
  #map { display:flex; gap:5px; flex-wrap:wrap; flex:1; }
  #map button { min-width:30px; height:26px; border-radius:7px; border:1px solid var(--line); background:var(--card); font-size:11px; padding:0 6px; }
  #map button.done { background:var(--yes-soft); border-color:var(--yes); color:var(--yes); }
  #map button.part { background:var(--accent-soft); }
  #map button.cur { outline:2px solid var(--accent); }
  .tbtn { border:1px solid var(--line); background:var(--card); border-radius:10px; padding:6px 12px; }
  .tbtn:hover { border-color:var(--accent); } .tbtn.primary { background:var(--accent); color:#fff; border-color:var(--accent); }
  .tbtn.on { background:var(--accent-soft); border-color:var(--accent); }
  #saved { font-size:12px; color:var(--yes); }
  main { max-width:1500px; margin:0 auto; padding:18px 20px 40px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:var(--radius); box-shadow:var(--shadow); padding:16px 18px; margin-bottom:16px; }
  h2 { margin:0 0 4px; font-size:20px; } .sub { color:var(--muted); font-size:13px; }
  .row { display:grid; grid-template-columns:minmax(0,1.5fr) minmax(340px,1fr); gap:18px; }
  @media (max-width:980px) { .row { grid-template-columns:1fr; } }
  .media { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
  figure { margin:0; } figcaption { font-size:12px; text-transform:uppercase; letter-spacing:.6px; color:var(--muted); margin-bottom:4px; }
  video { width:100%; display:block; background:#000; border-radius:10px; aspect-ratio:16/9; object-fit:contain; }
  .controls { display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin-top:10px; }
  .controls input[type=range] { flex:1; min-width:120px; accent-color:var(--accent); }
  .clock { font:12px ui-monospace,Consolas,monospace; color:var(--muted); }
  .refs { display:flex; gap:10px; margin-top:12px; flex-wrap:wrap; }
  .refs figure { width:150px; cursor:zoom-in; } .refs img { width:150px; height:100px; object-fit:cover; border-radius:8px; border:1px solid var(--line); }
  .text { white-space:pre-wrap; font-size:14px; background:var(--bg); border-radius:10px; padding:10px 12px; border:1px solid var(--line); }
  .q { font-weight:650; font-size:17px; margin:14px 0 10px; }
  .opts { display:grid; grid-template-columns:repeat(3,1fr); gap:9px; }
  .opt { padding:14px 8px; border:1.5px solid var(--line); border-radius:12px; background:var(--card); font-weight:650; font-size:16px; }
  .opt:hover { border-color:var(--accent); }
  .opt.yes.chosen { border-color:var(--yes); background:var(--yes-soft); color:var(--yes); }
  .opt.no.chosen { border-color:var(--no); background:var(--no-soft); color:var(--no); }
  .opt.ns.chosen { border-color:var(--ct); background:var(--ct-soft); }
  textarea { width:100%; min-height:64px; margin-top:10px; font:inherit; padding:8px 10px; border-radius:10px; border:1px solid var(--line); background:var(--bg); color:var(--ink); }
  .nav { display:flex; gap:10px; justify-content:space-between; margin-top:8px; }
  .overlay { position:fixed; inset:0; background:rgba(10,14,24,.6); display:none; align-items:center; justify-content:center; z-index:10; padding:20px; }
  .overlay.show { display:flex; }
  .overlay img { max-width:96vw; max-height:92vh; border-radius:10px; }
  .dialog { background:var(--card); border-radius:18px; padding:24px 28px; max-width:640px; }
  .dialog li { margin:6px 0; }
</style>
</head>
<body>
<header>
  <div class="brand">Known-pass check <span id="who"></span></div>
  <div id="map"></div>
  <span id="saved"></span>
  <button class="tbtn" id="helpbtn">Help</button>
  <button class="tbtn primary" id="export">Export CSV</button>
</header>
<main id="main"></main>

<div class="overlay" id="welcome"><div class="dialog">
  <h2>Known-pass check</h2>
  <p>We built these videos by hand: each one draws the asked edits exactly on the benchmark source (a whole reference
     photo pinned on the screen, a solid shape, a turn of the whole frame), first edit from about 1.25 s, second from
     about 3.1 s. They are meant to pass. Before we score the judge on them, each of you checks every video.</p>
  <ol>
    <li>For each video, read its prompt and watch it beside the source (both loop together).</li>
    <li>Answer one question: <b>does this video do exactly what its prompt asks, in the asked order?</b>
        <b>No</b> if anything asked is missing, wrong, too small, in the wrong place or in the wrong order. <b>Not sure</b> if you cannot decide; write why.</li>
    <li>The contact sheet button shows every frame of the item at once.</li>
    <li>Answers are saved in this browser at once. At the end press <b>Export CSV</b> and put the file in
        <code>artifacts/judge_v2/known_pass/checks/</code>.</li>
  </ol>
  <p>Who is checking?</p>
  <div style="display:flex;gap:10px"><button class="tbtn primary" data-r="curator_a">curator_A</button><button class="tbtn primary" data-r="curator_b">curator_B</button></div>
</div></div>
<div class="overlay" id="zoom"><img alt=""></div>

<script>
"use strict";
const D = /*DATA*/null;
const $ = id => document.getElementById(id);
let rater = null, S = null, cur = 0;
try { rater = localStorage.getItem("kp_check_rater"); } catch (e) {}
function load() { try { S = JSON.parse(localStorage.getItem("kp_check_" + rater)) || null; } catch (e) {} S = S || { a: {}, pos: 0 }; cur = S.pos || 0; }
function save() { S.pos = cur; try { localStorage.setItem("kp_check_" + rater, JSON.stringify(S)); $("saved").textContent = "✓ Saved " + new Date().toLocaleTimeString(); $("saved").style.color = ""; }
  catch (e) { $("saved").textContent = "NOT SAVED - press Export now"; $("saved").style.color = "var(--no)"; } }
const key = (it, v) => it.item + "/" + v.path;
const LABEL = { single: "Video", path_a: "Path A", path_b: "Path B" };

function map() {
  const m = $("map"); m.innerHTML = "";
  D.items.forEach((it, i) => {
    const n = it.videos.filter(v => (S.a[key(it, v)] || {}).ans).length;
    const b = document.createElement("button"); b.textContent = i + 1; b.title = it.item;
    b.className = (n === it.videos.length ? "done" : n ? "part" : "") + (i === cur ? " cur" : "");
    b.onclick = () => { cur = i; save(); render(); }; m.appendChild(b);
  });
}
function player(v, src) {
  const box = document.createElement("div");
  box.innerHTML = '<div class="media"><figure><figcaption></figcaption><video muted loop playsinline autoplay></video></figure>' +
    '<figure><figcaption>Source video (before the edit)</figcaption><video muted loop playsinline autoplay></video></figure></div>' +
    '<div class="controls"><button class="tbtn p">Pause</button><button class="tbtn r">Restart</button><button class="tbtn f">First frame</button>' +
    '<button class="tbtn l">Last frame</button><button class="tbtn s">0.5x</button><input type="range" min="0" max="1000" value="0"><span class="clock"></span></div>';
  const [o, s] = box.querySelectorAll("video"), q = c => box.querySelector(c);
  box.querySelector("figcaption").textContent = LABEL[v.path] + " (built video)";
  o.src = v.file; s.src = src;
  o.addEventListener("timeupdate", () => { if (Math.abs(s.currentTime - o.currentTime) > 0.12) s.currentTime = o.currentTime;
    if (o.duration) { q("input").value = Math.round(1000 * o.currentTime / o.duration); q(".clock").textContent = o.currentTime.toFixed(2) + " / " + o.duration.toFixed(2) + " s"; } });
  o.addEventListener("play", () => { q(".p").textContent = "Pause"; s.currentTime = o.currentTime; s.play().catch(() => {}); });
  o.addEventListener("pause", () => { q(".p").textContent = "Play"; s.pause(); });
  o.addEventListener("seeked", () => { s.currentTime = o.currentTime; });
  q(".p").onclick = () => o.paused ? o.play().catch(() => {}) : o.pause();
  q(".r").onclick = () => { o.currentTime = 0; o.play().catch(() => {}); };
  q(".f").onclick = () => { o.pause(); o.currentTime = 0; s.currentTime = 0; };
  q(".l").onclick = () => { o.pause(); o.currentTime = Math.max(0, o.duration - 0.5 / 16); s.currentTime = o.currentTime; };
  q(".s").onclick = e => { const slow = o.playbackRate === 1; o.playbackRate = s.playbackRate = slow ? 0.5 : 1; e.target.classList.toggle("on", slow); };
  q("input").oninput = e => { if (o.duration) { o.pause(); o.currentTime = o.duration * e.target.value / 1000; } };
  return box;
}
function render() {
  const it = D.items[cur], main = $("main"); main.innerHTML = "";
  const head = document.createElement("div"); head.className = "card";
  head.innerHTML = '<h2></h2><div class="sub"></div><div class="refs"></div>' +
    '<div class="controls"><button class="tbtn sheet">Contact sheet (every frame)</button></div>' +
    '<div style="margin-top:10px"><b>Expected success</b> (from the benchmark item)</div><div class="text exp"></div>';
  head.querySelector("h2").textContent = "Item " + (cur + 1) + " of " + D.items.length + ": " + it.item;
  head.querySelector(".sub").textContent = it.task + " · " + it.law + " · " + (it.videos.length > 1 ? it.videos.length + " videos, check each on its own" : "1 video");
  head.querySelector(".exp").textContent = it.expected;
  head.querySelector(".sheet").onclick = () => zoom(it.sheet);
  it.references.forEach(r => { const f = document.createElement("figure"); f.innerHTML = '<img alt=""><figcaption></figcaption>';
    f.querySelector("img").src = r.file; f.querySelector("figcaption").textContent = "Reference: " + r.label; f.onclick = () => zoom(r.file); head.querySelector(".refs").appendChild(f); });
  main.appendChild(head);
  it.videos.forEach(v => {
    const k = key(it, v), a = S.a[k] || {};
    const c = document.createElement("div"); c.className = "card row";
    const left = document.createElement("div"); left.appendChild(player(v, it.source));
    const right = document.createElement("div");
    right.innerHTML = '<div><b></b></div><div class="text pr"></div><div class="q">Does this video do exactly what its prompt asks, in the asked order?</div>' +
      '<div class="opts"><button class="opt yes">Yes</button><button class="opt no">No</button><button class="opt ns">Not sure</button></div>' +
      '<textarea placeholder="Note (needed for No or Not sure: what is wrong or unclear)"></textarea>';
    right.querySelector("b").textContent = "Prompt of " + LABEL[v.path].toLowerCase();
    right.querySelector(".pr").textContent = v.prompt;
    [["yes", "yes"], ["no", "no"], ["ns", "not sure"]].forEach(([cl, val]) => {
      const b = right.querySelector(".opt." + cl); if (a.ans === val) b.classList.add("chosen");
      b.onclick = () => { S.a[k] = Object.assign(S.a[k] || {}, { ans: val, t: new Date().toISOString() }); save(); render(); };
    });
    const ta = right.querySelector("textarea"); ta.value = a.note || "";
    ta.oninput = () => { S.a[k] = Object.assign(S.a[k] || {}, { note: ta.value }); save(); map(); };
    c.append(left, right); main.appendChild(c);
  });
  const nav = document.createElement("div"); nav.className = "nav";
  nav.innerHTML = '<button class="tbtn">&larr; Previous item</button><button class="tbtn primary">Next item &rarr;</button>';
  const [p, n] = nav.querySelectorAll("button");
  p.onclick = () => { if (cur > 0) { cur--; save(); render(); scrollTo(0, 0); } };
  n.onclick = () => { if (cur < D.items.length - 1) { cur++; save(); render(); scrollTo(0, 0); } else exportCsv(); };
  if (cur === D.items.length - 1) n.textContent = "Done: Export CSV";
  main.appendChild(nav);
  map();
}
function zoom(f) { $("zoom").querySelector("img").src = f; $("zoom").classList.add("show"); }
$("zoom").onclick = () => $("zoom").classList.remove("show");
document.addEventListener("keydown", e => { if (e.key === "Escape") { $("zoom").classList.remove("show"); if (rater) $("welcome").classList.remove("show"); } });
function cell(x) { x = x == null ? "" : String(x); return /[",\r\n]/.test(x) ? '"' + x.replace(/"/g, '""') + '"' : x; }
function exportCsv() {
  const rows = [["rater", "item", "path", "answer", "note", "answered_utc"]]; let open = 0;
  D.items.forEach(it => it.videos.forEach(v => { const a = S.a[key(it, v)] || {}; if (!a.ans) open++;
    rows.push([rater, it.item, v.path, a.ans || "", a.note || "", a.t || ""]); }));
  const blob = new Blob([rows.map(r => r.map(cell).join(",")).join("\r\n") + "\r\n"], { type: "text/csv" });
  const l = document.createElement("a"); l.href = URL.createObjectURL(blob);
  l.download = "known_pass_check_" + rater + "_" + new Date().toISOString().replace(/[:.]/g, "-") + ".csv";
  document.body.appendChild(l); l.click(); l.remove();
  $("saved").textContent = open ? "CSV saved to Downloads - " + open + " videos still open" : "CSV saved to Downloads - all answered";
}
$("export").onclick = exportCsv;
$("helpbtn").onclick = () => $("welcome").classList.add("show");
document.querySelectorAll("#welcome [data-r]").forEach(b => b.onclick = () => {
  rater = b.dataset.r; try { localStorage.setItem("kp_check_rater", rater); } catch (e) {}
  load(); $("who").textContent = "· " + rater; $("welcome").classList.remove("show"); render(); });
if (rater) { load(); $("who").textContent = "· " + rater; render(); } else $("welcome").classList.add("show");
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
