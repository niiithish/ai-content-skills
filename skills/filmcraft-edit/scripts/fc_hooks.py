#!/usr/bin/env python3
"""Sung / voiceover ads in FilmCraft: a labelled animatic from PLAN.md, and hook 2/3 cloned onto their own song takes.

  fc_hooks.py animatic VIDEO [--take hook-1] [--trim 1.367] [--clips] [--rows RX] [--out edit/animatic-hook-1.fcproj]
      song (or voiceover/recording.*) on A1 from --trim s, every PLAN.md shot on V1 from its Time (minus the trim),
      held to the next shot, the shot id as a big label on V2. --clips uses each shot's newest 1080p final where one
      exists (stills elsewhere). The labels are for review only: never deliver an animatic.

  fc_hooks.py clone VIDEO --take hook-2 --opening edit/open-2.json [--from edit/hook-1.fcproj] [--out edit/hook-2.fcproj]
      hook-1's body onto another take of the same song. Takes sing the same lyrics with different timing (the body
      drifts 2-7 s by the end), so every body cut moves onto the same sung word of the new take (word alignment
      of the two words.json files) and each clip's source_in is nudged so the first word inside it lands on the
      same frame of the clip (lip-sync and actions stay on the word). Clips keep 100% speed: never slowed.
      open-N.json: {"body_from": "clip-3b", "song_end": 275.5,
                    "opening": [{"file": "clips/.../clip-56a-v2-1080p.mp4", "frame": 0, "source_in": 0.8}, ...]}
      body_from = name prefix of hook-1's first body clip; opening clips run to the next one's frame, the last to
      the body; song_end = where the take's outro has faded (the end card is held to there).
      Re-run after every hook-1 change (it rewrites the output; the old one is backed up first).

Run while FilmCraft does not have the output project open (clone goes through fc.py, which uses the live bridge).
Takes: song/takes/<take>.mp3 + <take>.words.json (transcribe on the vocal stem).
"""
import argparse
import difflib
import json
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

T, FPS = 254016000000, 30
FC = Path(__file__).resolve().parent / "fc.py"
PLAN_ROW = re.compile(r"^\|\s*([A-Za-z]?\d+[a-z]?)\s*\|\s*([\d.]+)\s*[–-]\s*([\d.]+)\s*s\s*\|")


def die(msg):
    sys.exit(f"fc_hooks.py: {msg}")


def fr(sec):
    return int(round(sec * FPS))


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


def take_audio(video, take):
    d = video / "song" / "takes"
    for p in [d / f"{take}{e}" for e in (".mp3", ".wav", ".m4a")] + [video / "voiceover" / f"recording.{e}" for e in ("wav", "mp3", "m4a")]:
        if p.is_file():
            return p
    die(f"no song take {d}/{take}.mp3 or voiceover/recording.*")


def words(video, take):
    p = video / "song" / "takes" / f"{take}.words.json"
    if not p.is_file():
        die(f"no {p}: run  vocals  then  transcribe  on the take (transcribe skill)")
    w = json.loads(p.read_text())
    w = w["words"] if isinstance(w, dict) else w
    return [(re.sub(r"[^a-z0-9']", "", (x.get("word") or x.get("text")).lower()), float(x["start"])) for x in w]


def cli(cmds, project=None, save_as=None):
    """Headless filmcraft-cli for a project FilmCraft doesn't have open (a new animatic)."""
    script = Path(save_as or project).with_suffix(".fc-run.jsonl")
    script.write_text("".join(json.dumps(c) + "\n" for c in cmds))
    args = ["filmcraft-cli", "--compact"] + (["--project", str(project)] if project else []) + ["run", str(script)]
    args += ["--save-as", str(save_as)] if save_as else []
    out = subprocess.run(args, capture_output=True, text=True)
    script.unlink(missing_ok=True)
    res = [json.loads(l) for l in out.stdout.splitlines() if l.startswith("{")]
    bad = [r for r in res if not r.get("ok")]
    if bad or out.returncode:
        die(f"FilmCraft failed: {bad or out.stderr[-2000:]}")
    return [r.get("result") for r in res]


def fc_run(project, cmds):
    """Through fc.py, so a project open in the app is edited live instead of overwritten."""
    f = Path(project).with_suffix(".fc-run.jsonl")
    f.write_text("".join(json.dumps(c) + "\n" for c in cmds))
    out = subprocess.run([sys.executable, str(FC), "run", str(project), str(f)], capture_output=True, text=True)
    f.unlink(missing_ok=True)
    res = []
    for l in out.stdout.splitlines():
        if l.startswith("{"):
            try:
                res.append(json.loads(l))
            except json.JSONDecodeError:  # fc.py shortens long result lines
                res.append({"ok": '"ok": true' in l, "result": None})
    if out.returncode or any(not r.get("ok") for r in res):
        die(f"FilmCraft failed: {out.stdout[-1500:]} {out.stderr[-1500:]}")
    return [r.get("result") for r in res]


def first_clip(res):
    return (res.get("clips") or [res.get("clip")])[0]


# ---- animatic ---------------------------------------------------------------------------------------------------

def aliases(video):
    """ALIAS from the project's spec/shots.py ({"B1a": "56a"}: plan ids make.py can't file), read without running it."""
    import ast
    f = video / "spec" / "shots.py"
    if not f.is_file():
        return {}
    for node in ast.parse(f.read_text()).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "ALIAS" for t in node.targets):
            try:
                return ast.literal_eval(node.value)
            except ValueError:
                return {}
    return {}


def newest_media(video, shot, clips, alias=None):
    shot = (alias or {}).get(shot, shot)
    m = re.match(r"\d+", shot)
    if not m:  # a plan id like B1a with no ALIAS entry: no media folder to look in
        return None
    n = m[0]
    sub = lambda stem: f"{stem}-{n}/{stem}-{shot}" if shot[-1].isalpha() else f"{stem}-{n}"
    ver = lambda p: int(re.search(r"-v(\d+)", p.name)[1])
    if clips:
        finals = sorted((video / "clips" / sub("clip") / "final").glob(f"clip-{shot}-v*-1080p.mp4"), key=ver)
        if finals:
            return finals[-1]
    stills = sorted((video / "scenes" / sub("scene")).glob(f"scene-{shot}-v*.jpg"), key=ver)
    return stills[-1] if stills else None


def cmd_animatic(a):
    video = Path(a.video).resolve()
    out = Path(a.out) if a.out else video / "edit" / f"animatic-{a.take}.fcproj"
    if out.exists():
        die(f"{out} exists: back it up and remove it first (it may hold the user's tweaks)")
    rows = [(m[1], float(m[2])) for l in (video / "PLAN.md").read_text().splitlines()
            if (m := PLAN_ROW.match(l)) and re.fullmatch(a.rows, m[1])]
    if not rows:
        die("no PLAN.md rows with times (| 1a | 12.6 – 14.4 s | ...)")
    song = take_audio(video, a.take)
    alias = aliases(video)
    end = fr(probe(song) - a.trim)
    shots, missing = [], []
    for i, (s, t) in enumerate(rows):
        f0 = max(0, fr(t - a.trim))
        f1 = fr(rows[i + 1][1] - a.trim) if i + 1 < len(rows) else end
        m = newest_media(video, s, a.clips, alias)
        if not m:
            missing.append(s)
            continue
        if f1 > f0:
            shots.append({"shot": s, "f0": f0, "f1": f1, "path": str(m)})
    if not shots:
        die(f"no stills or clips found yet for {len(rows)} PLAN shots (generate stills first, or run after scenes/scene-* exist)")
    out.parent.mkdir(parents=True, exist_ok=True)
    paths = [str(song)] + sorted({s["path"] for s in shots})
    r = cli([{"id": "file.newProject", "params": {"name": out.stem}},
             {"id": "file.import", "params": {"paths": paths}},
             {"id": "file.newSequence", "params": {"name": out.stem, "width": 1080, "height": 1920, "fps": FPS, "video": 2, "audio": 1}}],
            save_as=out)
    item = dict(zip(paths, r[1]["items"]))
    cmds = [{"id": "timeline.place", "params": {"item": item[str(song)], "track": "A1", "frame": 0, "insert": False, "video": False,
                                                "sourceIn": {"seconds": a.trim}}}]
    for s in shots:
        cmds.append({"id": "timeline.place", "params": {"item": item[s["path"]], "track": "V1", "frame": s["f0"],
                                                        "duration": {"frame": s["f1"] - s["f0"]}, "insert": False, "audio": False}})
    r = cli(cmds + [{"id": "file.save", "params": {}}], project=out)
    placed = [first_clip(x) for x in r[1:1 + len(shots)]]
    post = [{"id": "clip.fillFrame", "params": {"clips": placed}}]
    for s in shots:
        post.append({"id": "graphics.newText", "params": {"text": s["shot"], "position": [60, 150], "size": 96,
                                                          "seconds": (s["f1"] - s["f0"]) / FPS, "track": 1, "time": s["f0"] * T // FPS}})
    r = cli(post + [{"id": "file.save", "params": {}}], project=out)
    labels = [first_clip(x) for x in r[1:1 + len(shots)]]
    cli([{"id": "graphics.set", "params": {"clips": labels, "props": {"font": "Inter", "font_style": "Bold", "fill_color": "#ffffff",
                                                                      "stroke": True, "stroke_width": 8, "shadow": True}}},
         {"id": "file.save", "params": {}}], project=out)
    kinds = sum(p["path"].endswith(".mp4") for p in shots)
    print(f"built {out}: {len(shots)} shots ({kinds} clips, {len(shots) - kinds} stills), {end / FPS:.2f} s, song from {a.trim:.3f} s")
    if missing:
        print(f"no still or clip yet (left as gaps): {', '.join(missing)}")


# ---- clone ------------------------------------------------------------------------------------------------------

def mapper(video, take1, take, after):
    """Piecewise-linear time map from take1 to take through words sung the same, ignoring stray matches."""
    import numpy as np
    a, b = words(video, take1), words(video, take)
    sm = difflib.SequenceMatcher(None, [x[0] for x in a], [x[0] for x in b], autojunk=False)
    P = [(a[m.a + k][1], b[m.b + k][1]) for m in sm.get_matching_blocks() for k in range(m.size)]
    P = [p for p in P if p[0] > after]
    if len(P) < 10:
        die(f"only {len(P)} words of {take} match {take1}: are these takes of the same lyrics?")
    off = np.array([q - p for p, q in P])
    med = np.array([np.median(off[max(0, i - 4):i + 5]) for i in range(len(off))])
    P = [p for p, o, m in zip(P, off, med) if abs(o - m) < 0.25]
    xs, ys = np.array([p[0] for p in P]), np.array([p[1] for p in P])
    first, last = ys[0] - xs[0], ys[-1] - xs[-1]
    return lambda t: t + first if t < xs[0] else t + last if t > xs[-1] else float(np.interp(t, xs, ys))


def media_dur(p, item):
    return p["items"][str(item)]["kind"]["Media"]["info"]["duration"] / T


def cmd_clone(a):
    video = Path(a.video).resolve()
    src_path = Path(a.src) if a.src else video / "edit" / "hook-1.fcproj"
    out = Path(a.out) if a.out else video / "edit" / f"{a.take}.fcproj"
    spec = json.loads(Path(a.opening).read_text())
    src = json.loads(src_path.read_text())
    p = src["project"]
    seqs = [it["kind"]["Sequence"] for it in p["items"].values() if "Sequence" in it.get("kind", {})]
    if len(seqs) != 1:
        die(f"{src_path.name} has {len(seqs)} sequences; clone works on a hook project with one")
    seq = seqs[0]
    a1 = sorted(seq["audio_tracks"][0]["items"], key=lambda c: c["start"])
    if not a1:
        die("hook-1 has no song on A1")
    trim = (a1[0]["source_in"] - a1[0]["start"]) / T  # hook-1's head trim of its take
    v1 = sorted(seq["video_tracks"][0]["items"], key=lambda c: c["start"])
    b = next((c for c in v1 if c["name"].startswith(spec["body_from"])), None)
    if not b:
        die(f"no V1 clip in {src_path.name} starts with {spec['body_from']!r}")
    body_start = b["start"] / T
    f = mapper(video, a.take1, a.take, body_start + trim - 0.5)
    w1 = [t for _, t in words(video, a.take1)]
    body, log = [], []
    for c in v1:
        if c["start"] < b["start"]:
            continue
        if abs(c.get("speed", 1.0) - 1.0) > 1e-6:
            log.append(f"  {c['name']}: plays at {c['speed']:.0%} in hook-1 (house rule: never slow a clip; remake it longer)")
        s, e, si = c["start"] / T, (c["start"] + c["duration"]) / T, c["source_in"] / T
        s1, e1 = s + trim, e + trim
        S, E = fr(f(s1)), fr(f(e1))
        inside = [w for w in w1 if s1 <= w < e1]
        nsi = si + ((inside[0] - s1) - (f(inside[0]) - f(s1))) if inside else si
        dur = (E - S) / FPS
        if dur < (e - s) - 0.25:
            log.append(f"  {c['name']}: {e - s:.2f} s -> {dur:.2f} s; if it is a lip-sync clip, check the line isn't cut off")
        hi = media_dur(p, c["item"]) - 1 / 24 - dur
        if not 0 <= nsi <= hi:
            log.append(f"  {c['name']}: source_in {nsi:.3f} clamped to [0, {hi:.2f}] (the clip is too short for its slot: remake it longer)")
            nsi = min(max(nsi, 0.0), max(hi, 0.0))
        c["start"], c["duration"], c["source_in"] = S * T // FPS, (E - S) * T // FPS, int(round(nsi * 24)) * T // 24
        body.append(c)
    song_end = spec.get("song_end") or probe(take_audio(video, a.take))
    last = body[-1]
    want = fr(song_end) - last["start"] * FPS // T
    room = int((media_dur(p, last["item"]) - last["source_in"] / T - 1 / 24) * FPS)
    last["duration"] = min(want, room) * T // FPS
    opening = spec["opening"]
    for o in opening:
        o["file"] = str((video / o["file"]).resolve()) if not Path(o["file"]).is_absolute() else o["file"]
        if not Path(o["file"]).is_file():
            die(f"opening clip {o['file']} not found")
    lo = opening[-1]
    reach = lo["frame"] + int((probe(lo["file"]) - lo.get("source_in", 0) - 1 / 24) * FPS)
    b0 = body[0]["start"] * FPS // T
    if reach < b0:  # the last opening clip can't reach the body at 100%: start the first body clip earlier instead
        pull = min(b0 - reach, int(body[0]["source_in"] / T * FPS))
        body[0]["start"] -= pull * T // FPS
        body[0]["duration"] += pull * T // FPS
        body[0]["source_in"] = max(0, body[0]["source_in"] - pull * T // FPS)
        log.append(f"  first body clip {body[0]['name']} starts {pull / FPS:.2f} s earlier to meet the opening"
                   + (f"; still a {(b0 - reach - pull) / FPS:.2f} s gap: remake the last opening clip longer" if b0 - reach > pull else ""))
        b0 = body[0]["start"] * FPS // T
    seq["video_tracks"][0]["items"] = body
    seq["audio_tracks"][0]["items"] = []
    dropped = 0
    for tr in seq["video_tracks"][1:]:  # captions are per take (rebuilt after); other overlays follow the words
        keep = []
        for c in tr["items"]:
            if "Graphic" in p["items"].get(str(c["item"]), {}).get("kind", {}):
                dropped += 1
                continue
            if c["start"] >= b["start"]:
                s, e = c["start"] / T + trim, (c["start"] + c["duration"]) / T + trim
                c["start"], c["duration"] = fr(f(s)) * T // FPS, (fr(f(e)) - fr(f(s))) * T // FPS
                keep.append(c)
        tr["items"] = keep
    dropped and log.append(f"  {dropped} text/caption clips left out: captions are per take, run captions-filmcraft on {out.name}")
    p["name"] = out.stem
    if out.exists():
        bk = out.parent / f"backup-{date.today()}-pre-clone" / out.name
        bk.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(out, bk)
        log.append(f"  old {out.name} backed up to {bk.relative_to(out.parent)}")
    out.write_text(json.dumps(src, indent=1))
    files = [str(take_audio(video, a.take))] + [o["file"] for o in opening]
    items = fc_run(out, [{"id": "file.import", "params": {"paths": files}}, {"id": "file.save", "params": {}}])[0]["items"]
    cmds = []
    for k, o in enumerate(opening):
        end = opening[k + 1]["frame"] if k + 1 < len(opening) else min(b0, reach)
        cmds.append({"id": "timeline.place", "params": {"item": items[k + 1], "track": "V1", "frame": o["frame"], "insert": False,
                                                        "sourceIn": {"seconds": o.get("source_in", 0)}, "duration": {"frame": end - o["frame"]},
                                                        "audio": False}})
    endf = (body[-1]["start"] + body[-1]["duration"]) * FPS // T
    if endf < fr(song_end):  # the end card is a held frame: a second copy runs it to the song's fade
        cmds.append({"id": "timeline.place", "params": {"item": body[-1]["item"], "track": "V1", "frame": endf, "insert": False,
                                                        "sourceIn": {"seconds": body[-1]["source_in"] / T},
                                                        "duration": {"frame": fr(song_end) - endf}, "audio": False}})
        endf = fr(song_end)
    cmds.append({"id": "timeline.place", "params": {"item": items[0], "track": "A1", "frame": 0, "insert": False,
                                                    "sourceIn": {"seconds": 0}, "duration": {"frame": endf}}})
    fc_run(out, cmds + [{"id": "file.save", "params": {}}])
    print(f"{out.name}: {len(body)} body clips moved onto {a.take}'s words, {len(opening)} opening clips, ends {endf / FPS:.2f} s")
    print("\n".join(log) if log else "  every body clip kept its length within 0.25 s")
    print("next: audit.py --body-of, captions (they are per take), render check frames at the joins")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("animatic")
    p.add_argument("video")
    p.add_argument("--take", default="hook-1")
    p.add_argument("--trim", type=float, default=0.0, help="seconds cut off the take's head (PLAN times are song times)")
    p.add_argument("--clips", action="store_true", help="newest 1080p clip finals where they exist")
    p.add_argument("--rows", default=r"\d+[a-z]?")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_animatic)
    p = sub.add_parser("clone")
    p.add_argument("video")
    p.add_argument("--take", required=True, help="the new take, e.g. hook-2")
    p.add_argument("--take1", default="hook-1", help="the take hook-1.fcproj plays")
    p.add_argument("--opening", required=True)
    p.add_argument("--from", dest="src")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_clone)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
