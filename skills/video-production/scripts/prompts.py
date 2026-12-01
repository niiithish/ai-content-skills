#!/usr/bin/env python3
"""Write every still and clip prompt of a video from one spec file, with the reference rules built in.

  prompts.py lint                 check the spec before anything is generated (run it after every spec edit)
  prompts.py stills [shots]       write scenes/scene-N/scene-Nx/prompts/scene-Nx-vK.md + scenes/stills-batch.json
  prompts.py clips  [shots]       write clips/clip-N/clip-Nx/prompts/clip-Nx-vK.md + clips/clips-batch.json
  prompts.py cost   [shots]       clip lengths and Flow credits
  options: --force (rewrite a prompt file that already exists), --spec PATH (default spec/shots.py)

The spec (spec/shots.py, started from templates/shots.py) holds the sheets, light presets and one row per
still/clip version. Retry = add a row with the next version (keep the old row as history: the newest version of a
shot wins). Prompt files are never overwritten without --force, so an approved prompt can't change under you.

Rules this script enforces, because breaking them cost the most retries on past videos:
- every still gets an environment sheet that matches where the camera looks ("facing": main / reverse / both)
  plus the sheet of every character in it; without them the model mixes styles and invents rooms;
- a still may chain an earlier still ("prior") for continuity; its use_for says continuity, never framing,
  unless the row says prior_keep="framing" (an edit of that still);
- a clip gets its still + the same angle-matched environment sheet(s) + character sheets (max 7 refs);
- clip length = PLAN slot + 2 s head-room, at least 6 s if anyone speaks or sings and long enough for the
  line at 2.2 words/s plus 2.5 s; never slow a clip to fill a slot (rounded to 4/6/8/10, 12/15 needs Omni 1.2);
- risky actions (doors, calendars, left hands, hand-offs...) are flagged with a safer staging (risks.py).
"""
import argparse
import bisect
import difflib
import json
import math
import os
import re
import runpy
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import risks  # noqa: E402

VIDEO = Path(__file__).resolve().parent.parent
MAX_REFS = {"still": 10, "clip": 7}
WPS = 2.2  # sung/spoken words per second the clip models manage comfortably

STYLES = {  # defaults; a spec can override any key in CLIP_STYLE
    "pixar-3d": dict(
        kind="3D animated clip in a high-end Disney/Pixar feature-film style",
        style="Style: high-end 3D feature-animation CG exactly as in the images: appealing stylized characters with big expressive eyes, soft skin, detailed fabric, rich colour and the cinematic light of each image. Never photoreal or live action: every face stays the same stylized CG character from its sheet in every frame.",
        act="Acting: everyone in frame acts the whole time with clear, expressive feature-animation performances and natural secondary motion: blinking, breathing, hair and fabric moving.",
        render="Fully 3D rendered high-end feature-animation CG: appealing, slightly stylized characters with big glossy eyes, soft subsurface skin, groomed hair, detailed fabric, rich saturated colour. Not 2D, not photographic, not plastic. Every character is lit by the set's key light with real contact shadows; never pasted-on.",
        neg=["photoreal humans"]),
    "claymation": dict(
        kind="stop-motion claymation clip",
        style="Style: hand-sculpted plasticine characters and sets exactly as in the images, visible fingerprints and tool marks, slightly stepped stop-motion movement. Never CG-smooth or photoreal.",
        act="Acting: clear, readable stop-motion performances with small secondary motion.",
        render="Handmade stop-motion claymation: hand-sculpted matte plasticine characters and miniature sets with visible fingerprints, tool marks and slight asymmetry, warm practical light, shallow macro depth of field. Never smooth CGI, never plastic sheen, never photoreal.",
        neg=["smooth CGI", "glossy plastic", "photoreal humans"]),
    "photoreal": dict(
        kind="photoreal natural live-action clip",
        style="Style: natural, true-to-life footage exactly as in the images: real skin texture, real fabrics, natural colour. Never CG, cartoon or plastic-looking.",
        act="Acting: natural, understated performances with real secondary motion: blinking, breathing, small weight shifts.",
        render="Photoreal: natural live-action still, natural daylight, real skin texture with pores and fine lines, real fabrics, true-to-life colour. Never CG, cartoon, airbrushed or plastic-looking.",
        neg=["CGI, 3D render, cartoon", "airbrushed plastic skin"]),
    "medical-cgi": dict(
        kind="soft stylized 3D medical CGI illustration clip",
        style="Style: clean, tactile 3D biological/medical CGI matching the reference images: soft subsurface lighting, smooth organic textures, clear depth of field, warm inviting palette. Never harsh neon, never clinical horror, never live-action.",
        act="Motion: smooth, organic biological movement with gentle buoyancy and clear visual cause-and-effect.",
        render="Soft stylized 3D medical/biological CGI illustration: warm subsurface scattering, tactile organic materials, gentle studio-like internal light, clean depth of field. Never clinical gore, never harsh neon x-ray, never photoreal camera footage.",
        neg=["photoreal live-action", "harsh neon x-ray", "transparent blue glass body", "clinical gore"]),
    "storybook-2d": dict(  # stills-only by default; clips only for a hero beat the user asks to animate
        kind="2D hand-inked watercolour storybook animation clip",
        style="Style: hand-inked storybook illustration exactly as in the images: fine warm ink linework, soft translucent watercolour washes, warm cream paper grain, gentle limited 2D movement. Never 3D, glossy or photoreal.",
        act="Acting: simple, readable gestures with gentle 2D secondary motion.",
        render="Hand-inked storybook illustration: fine warm brown-grey ink linework, soft translucent watercolour washes on warm cream textured paper, muted warm palette, simple single-idea composition with breathing room. Never 3D, Pixar, photographic, glossy or vector clip art.",
        neg=["3D render, Pixar", "photorealistic, photography", "glossy plastic", "vector clip art", "neon gradients"]),
}
# live-action formats whose pictures are written in photoreal wording
STYLE_ALIAS = {"talking-head": "photoreal", "ai-drama": "photoreal", "hybrid-ugc": "photoreal"}

def resolve_style(name, where="STYLE"):
    if name in STYLES or name in STYLE_ALIAS:
        return STYLES[STYLE_ALIAS.get(name, name)]
    if name == "ai-singing":
        die(f"{where}='ai-singing' is a format, not a visual style; set STYLE to 'pixar-3d', 'photoreal', 'claymation' or 'medical-cgi'")
    die(f"{where}={name!r} is unknown; valid styles: {', '.join(STYLES)}")
HEAD = ("{d}-second vertical 9:16 {kind}. Single continuous shot, no cuts. "
        "@image1 is the scene still and shows the middle moment of this shot: the same {same} as @image1. "
        "{refs}Do not add any person, object or prop that is not in the images. Printed text on labels, caps, signs and screens stays exactly as in the images. "
        "Every object stays whole and countable: nothing multiplies, appears from nowhere or vanishes. Objects obey gravity.")
LIGHT = "Light: as in @image1; it stays where it is, and every face keeps the same lit side and shadow side for the whole shot."
NO_TEXT = "No on-screen text. No captions, subtitles, logos or watermarks."
BASE_NEG = ["three-panel sheet layout", "grey studio background", "captions, subtitles, watermark",
            "garbled or misspelled lettering", "logos of real companies", "extra fingers, more than one object per hand"]
MIME = "Nobody's mouth forms words; any talking is mimed with closed lips and gestures."


def die(msg):
    sys.exit(f"prompts.py: {msg}")


def load_spec(path):
    if not path.is_file():
        die(f"no spec at {path}: copy <video-production>/templates/shots.py there and fill it in")
    s = runpy.run_path(str(path))
    for k in ("ENV", "CHAR", "STILLS"):
        if k not in s:
            die(f"{path.name} has no {k}")
    s.setdefault("PROP", {}), s.setdefault("LIGHT", {}), s.setdefault("CLIPS", []), s.setdefault("ALIAS", {})
    s.setdefault("STYLE", "pixar-3d"), s.setdefault("RENDER", ""), s.setdefault("NEG", []), s.setdefault("FORMAT", "")
    s.setdefault("CLIP_STYLE", {}), s.setdefault("SOUND", None)
    resolve_style(s["STYLE"], f"{path.name}: STYLE")
    return s


# ---- PLAN.md ------------------------------------------------------------------------------------------------

def plan_rows():
    """[(shot, start, end, voiceover)] from PLAN.md rows like | 1a | 12.6 – 14.4 s | words | what we show |."""
    p = VIDEO / "PLAN.md"
    out = []
    if p.is_file():
        for l in p.read_text().splitlines():
            m = re.match(r"^\|\s*([A-Za-z]?\d+[a-z]?)\s*\|\s*([\d.]+)\s*[–-]\s*([\d.]+)\s*s\s*\|([^|]*)\|", l)
            if m:
                out.append((m[1], float(m[2]), float(m[3]), m[4].strip()))
    return out


def _take_words(path):
    raw = json.loads(path.read_text())
    raw = raw["words"] if isinstance(raw, dict) else raw
    return [(re.sub(r"[^a-z0-9']", "", (x.get("word") or x.get("text") or "").lower()), float(x["start"])) for x in raw]


def _word_mapper(w1, w2):
    """Piecewise-linear map from hook-1 word times to another take's word times (stdlib only)."""
    sm = difflib.SequenceMatcher(None, [x[0] for x in w1], [x[0] for x in w2], autojunk=False)
    pts = [(w1[m.a + k][1], w2[m.b + k][1]) for m in sm.get_matching_blocks() for k in range(m.size)]
    if len(pts) < 10:
        return None
    offs = [q - p for p, q in pts]
    pts = [p for i, p in enumerate(pts) if abs(offs[i] - statistics.median(offs[max(0, i - 4):i + 5])) < 0.35]
    if len(pts) < 5:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    def f(t):
        if t <= xs[0]:
            return t + (ys[0] - xs[0])
        if t >= xs[-1]:
            return t + (ys[-1] - xs[-1])
        i = bisect.bisect_right(xs, t) - 1
        x0, x1, y0, y1 = xs[i], xs[i + 1], ys[i], ys[i + 1]
        return y0 + (y1 - y0) * (t - x0) / (x1 - x0) if x1 > x0 else y0
    return f


def hook_max_times():
    """Return ({shot: max_slot_s}, {shot: driving_take}) across hook-1 and any hook-2/3 words.json takes."""
    rows = plan_rows()
    times = {r[0]: r[2] - r[1] for r in rows}
    driver = {}
    takes_dir = VIDEO / "song" / "takes"
    h1 = takes_dir / "hook-1.words.json"
    if not h1.is_file():
        return times, driver
    others = sorted(p for p in takes_dir.glob("hook-*.words.json") if p.name != "hook-1.words.json")
    if not others:
        return times, driver
    w1 = _take_words(h1)
    for op in others:
        f = _word_mapper(w1, _take_words(op))
        if not f:
            continue
        tname = op.name.replace(".words.json", "")
        for shot, a, b, _ in rows:
            if not re.fullmatch(r"\d+[a-z]?", shot):
                continue
            dur = f(b) - f(a)
            if 0.2 < dur < 20.0 and dur > times[shot] + 0.05:
                times[shot] = dur
                driver[shot] = tname
    return times, driver


# ---- shot ids and paths ---------------------------------------------------------------------------------------

def sid(spec, shot):
    s = spec["ALIAS"].get(shot, shot)
    if not re.fullmatch(r"\d+[a-z]?", s):
        die(f"shot {shot!r}: make.py needs ids like 3 or 12b; map it in ALIAS = {{'{shot}': '56a'}}")
    return s


def folder(kind, s):
    stem = "scene" if kind == "still" else "clip"
    n = re.match(r"\d+", s)[0]
    return f"{stem}-{n}/{stem}-{s}" if s[-1].isalpha() else f"{stem}-{n}"


def still_path(s, v):
    return VIDEO / "scenes" / folder("still", s) / f"scene-{s}-v{v}.jpg"


def rel(p, base):
    return os.path.relpath(VIDEO / p if not Path(p).is_absolute() else p, base)


def newest(rows, key="id"):
    """{shot: row} keeping the highest version of each shot, in first-appearance order."""
    best = {}
    for r in rows:
        if r[key] not in best or r["v"] >= best[r[key]]["v"]:
            best[r[key]] = {**best.get(r[key], {}), **{"_order": best.get(r[key], {}).get("_order", len(best))}, **r}
    return dict(sorted(best.items(), key=lambda kv: kv[1]["_order"]))


def prior_ref(spec, stills, p):
    """'22a' (newest made-or-planned version) or '22a@3' -> (path, label)."""
    shot, _, v = p.partition("@")
    s = sid(spec, shot)
    if v:
        return still_path(s, int(v)), f"the {shot} v{v} still"
    if shot not in stills:
        die(f"prior still {shot!r} has no STILLS row")
    return still_path(s, stills[shot]["v"]), f"the {shot} v{stills[shot]['v']} still"


# ---- references ------------------------------------------------------------------------------------------------

def env_refs(spec, row):
    out = []
    for e in ([row["env"]] if isinstance(row.get("env"), str) else row.get("env") or []):
        if e not in spec["ENV"]:
            die(f"{row['id']}: environment {e!r} is not in ENV")
        d = spec["ENV"][e]
        facing = row.get("facing", "main")
        if facing in ("main", "both"):
            out.append((d["sheet"], f"the {e} environment sheet", d.get("main", f"the {e}'s exact layout, materials and colours")))
        if facing in ("reverse", "both"):
            if not d.get("reverse"):
                die(f"{row['id']}: faces the reverse of {e!r} but ENV['{e}'] has no reverse sheet (make it from the main sheet first)")
            out.append((d["reverse"], f"the {e} reverse-angle sheet", d.get("back", f"the same {e} seen from the opposite side")))
    return out


def char_refs(spec, row):
    out = []
    for c in row.get("chars", []):
        if c not in spec["CHAR"]:
            die(f"{row['id']}: character {c!r} is not in CHAR")
        d = spec["CHAR"][c]
        out.append((d["sheet"], f"the {c} character sheet", d.get("look", f"{c}'s exact face, hair, body and outfit")))
    return out


def prop_refs(spec, row):
    out = []
    for p in row.get("props", []):
        if p not in spec["PROP"]:
            die(f"{row['id']}: prop {p!r} is not in PROP")
        d = spec["PROP"][p]
        label = f"the {p} sheet" if p.lower().endswith("product") else f"the {p} product sheet"
        out.append((d["sheet"], label, d.get("look", f"the exact {p}: shape, colours and printed label")))
    return out


def still_refs(spec, stills, row):
    refs = env_refs(spec, row) + char_refs(spec, row) + prop_refs(spec, row)
    for p in ([row["prior"]] if isinstance(row.get("prior"), str) else row.get("prior") or []):
        path, label = prior_ref(spec, stills, p)
        keep = row.get("prior_keep", "continuity")
        use = (f"this is an edit of {label}: keep its framing, set, light and everything not named as changed" if keep == "framing" else
               f"continuity only: the same people, clothes, props and where things stand as in {label}. Never copy its framing; the camera is described below")
        refs.append((str(path), label, use))
    for ex in row.get("extra", []):
        refs.append((ex, Path(ex).stem, "visual style and look reference only; never copy its framing"))
    return refs


# ---- stills ----------------------------------------------------------------------------------------------------

def first_sentence(text):
    return re.split(r"(?<![A-Z][a-z])(?<!\b[A-Z])(?<=[a-z0-9\)\"'”])[.!?](?=\s|$)", text.strip(), maxsplit=1)[0].strip()


def build_still(spec, stills, row):
    refs = still_refs(spec, stills, row)
    envs = {r[0] for r in env_refs(spec, row)}
    references = [{"image": label, "use_for": use.rstrip(".") + (". The camera is described below; never copy the sheet's framing." if path in envs else "")}
                  for path, label, use in refs]
    light = spec["LIGHT"].get(row.get("light", ""), row.get("light", ""))
    rstyle = row.get("style")
    st_def = resolve_style(rstyle or spec["STYLE"], f"still {row['id']} style")
    render = st_def["render"] if rstyle else (spec["RENDER"] or st_def["render"])
    neg_base = st_def["neg"] if rstyle else (spec["NEG"] or st_def["neg"])
    d = {
        "prompt_type": "scene_still",
        "objective": row.get("objective") or f"One frame for a vertical short film: {first_sentence(row['scene'])}.",
        "reference_images_in_order": [r[1] for r in refs],
        "references": references,
        "canvas": {"image_count": 1, "aspect_ratio": "9:16", "orientation": "portrait"},
        "scene": row["scene"],
        "identity": [spec["CHAR"][c].get("identity", spec["CHAR"][c].get("look", "")) for c in row.get("chars", [])],
        "camera": row.get("cam", ""),
        "lighting": light,
        "rendering": render,
        "format": spec["FORMAT"] or "One full-bleed 9:16 frame, edge to edge; important action in the central 70%. The sheets are references only: no panels, labels or grey backgrounds.",
        "negative_prompt": list(dict.fromkeys(row.get("neg", []) + neg_base + BASE_NEG)),
        "final_generation_instruction": f"Create one 9:16 frame: {row['scene']}",
    }
    return refs, d


# ---- clips -----------------------------------------------------------------------------------------------------

def words(line):
    return len(re.findall(r"[A-Za-z0-9']+", line or ""))


def slot_of(times, row, spec):
    ids = [row["id"]] + row.get("merge", [])
    have = [times[i] for i in ids if i in times]
    return sum(have) if have else row.get("slot", 4.0)


def clip_length(slot, line):
    need = slot + 2
    if line:
        need = max(need, 6, words(line) / WPS + 2.5)
    d = next((x for x in (4, 6, 8, 10, 12, 15) if x >= need - 0.05), 15)
    return d, need


def credits(d):
    return {4: 7, 6: 10, 8: 12, 10: 15}.get(d, round(1.5 * d))  # 12/15 s on Omni 1.2: estimate


def talk_text(spec, row):
    say = row.get("says")
    if not say:
        return MIME, None
    who, line = say[0], say[1]
    how = say[2] if len(say) > 2 else "says"
    cinfo = spec["CHAR"].get(who, {})
    voice = cinfo.get("voice", who)
    name = cinfo.get("name") or who.split("-")[0].capitalize()
    timed = bool(re.search(r"\b\d+(?:\.\d+)?\s*[–-]\s*\d+(?:\.\d+)?\s*s\b", row.get("action", "")))
    others = "; nobody else moves their lips"
    if how == "sings":
        lead = "sings the line as timed above" if timed else "starts singing straight away at the very start of the clip"
        t = f"{name}, {voice}, {lead}, the whole line in one flowing phrase: \"{line}\" Clear lip-sync on {name} only, each word once, finished a second before the end{others}."
    elif how == "phone":
        lead = "speaks as timed above" if timed else "starts speaking straight away at the very start of the clip"
        t = f"{name}, {voice}, on the phone screen, {lead}: \"{line}\" Clear lip-sync on {name} on the screen only, each word once{others}."
    elif how == "off":
        t = f"{name}, {voice}, is not in the picture: only {name}'s voice is heard off-screen saying: \"{line}\" Each word once. Nobody in the picture moves their lips."
    else:
        lead = "speaks as timed above" if timed else "starts speaking straight away at the very start of the clip"
        t = f"{name}, {voice}, {lead}: \"{line}\" Clear lip-sync on {name} only, each word once, finished a second before the end{others}."
    return t, line


def build_clip(spec, stills, times, row):
    st = stills.get(row.get("still_of", row["id"]))
    if row.get("still"):
        sh, _, v = row["still"].partition("@")
        first = still_path(sid(spec, sh), int(v) if v else stills[sh]["v"])
    elif st:
        first = still_path(sid(spec, st["id"]), st["v"])
    else:
        die(f"clip {row['id']} has no STILLS row (or still='shot@v')")
    base = st or {}
    refs = [(str(first), "the scene still", "")] + env_refs(spec, base) + char_refs(spec, base) + prop_refs(spec, base)
    refs += [(p, Path(p).stem, "") for p in row.get("extra", [])]
    seen, uniq = set(), []
    for r in refs:
        if r[0] not in seen:
            seen.add(r[0]), uniq.append(r)
    refs = uniq
    tags = "; ".join(f"@image{i} is {label}" for i, (_, label, _) in enumerate(refs, 1) if i > 1)
    rstyle = row.get("style") or base.get("style")
    st_name = rstyle or spec["STYLE"]
    st_def = resolve_style(st_name, f"clip {row['id']} style")
    if st_name == "medical-cgi":
        refs_sentence = f"{tags}. Use them only for visual style and materials; the picture follows @image1. " if tags else ""
    else:
        refs_sentence = f"{tags}. Use them only for identity and for the room beyond the frame; the picture follows @image1. " if tags else ""
    talk, line = talk_text(spec, row)
    if st_name == "medical-cgi" and not row.get("says"):
        talk = ""
    slot = slot_of(times, row, spec)
    d, need = clip_length(slot, line)
    if row.get("dur"):
        d = row["dur"]
    cs = st_def if rstyle else {**st_def, **spec["CLIP_STYLE"]}
    sound = row.get("sound") or spec["SOUND"] or (
        "Sound: the voice above and soft ambience only. No music, no score, no narration." if line else
        "Sound: soft ambience of the place and sounds of the visible actions only. Nobody speaks; only wordless sounds like sighs, gasps and laughs. No music, no score, no narration.")
    people = bool(base.get("chars"))
    same = "characters, faces, hair, clothes, set, props, colours and light" if people else "set, objects, props, colours and light"
    head = HEAD.format(d=d, kind=cs["kind"], refs=refs_sentence, same=same)
    if row.get("start_frame"):
        head = (f"{d}-second vertical 9:16 {cs['kind']}. Single continuous shot, no cuts. "
                f"Starts directly from the opening frame and preserves its exact {same} from frame 0. "
                f"Do not add any person, object or prop that is not in the opening frame. Printed text on labels, caps, signs and screens stays exact. "
                f"Every object stays whole and countable: nothing multiplies, appears from nowhere or vanishes. Objects obey gravity.")
    talk_part = f" {talk}" if talk else ""
    body = (f"{head}\n\nShot (0–{d} s): {row['action']}{talk_part} Camera: {row.get('cam', 'a slow, gentle push-in')}, smooth and continuous.\n\n"
            f"{LIGHT}\n\n" + (f"{cs['act']}\n\n" if people or st_name == "medical-cgi" else "") + f"{cs['style']}\n\n{sound} {NO_TEXT}")
    return refs, body, d, slot, need


# ---- commands --------------------------------------------------------------------------------------------------

def write_prompt(pf, text, force):
    if pf.exists() and pf.read_text() != text and not force:
        return f"kept    {pf.relative_to(VIDEO)} (differs from the spec: bump the row's version, or --force)"
    if not pf.exists() or force:
        pf.parent.mkdir(parents=True, exist_ok=True)
        pf.write_text(text)
        return f"wrote   {pf.relative_to(VIDEO)}"
    return None


def story_sort(spec, shots):
    order = {sid(spec, r[0]): i for i, r in enumerate(plan_rows())}
    return sorted(shots, key=lambda kv: order.get(sid(spec, kv[0]), 10_000 + kv[1]["_order"]))


def cmd_stills(spec, only, force):
    stills = newest(spec["STILLS"])
    jobs, msgs = [], []
    base = VIDEO / "scenes"
    for shot, row in story_sort(spec, stills.items()):
        s = sid(spec, shot)
        refs, d = build_still(spec, stills, row)
        out = still_path(s, row["v"])
        pf = out.parent / "prompts" / f"scene-{s}-v{row['v']}.md"
        if not only or shot in only or s in only:
            m = write_prompt(pf, f"# scene {shot} v{row['v']}\n\n```json\n{json.dumps(d, indent=2, ensure_ascii=False)}\n```\n", force)
            m and msgs.append(m)
        jobs.append({"id": f"scene-{s}-v{row['v']}", "kind": "image", "aspect": "9:16", "prompt_file": rel(pf, base),
                     "output": rel(out, base), "ingredient": [rel(r[0], base) for r in refs],
                     **({"seed": row["seed"]} if "seed" in row else {})})
    (base / "stills-batch.json").write_text(json.dumps({"jobs": jobs}, indent=2) + "\n")
    print("\n".join(msgs) + f"\n{len(jobs)} still jobs in scenes/stills-batch.json")


def cmd_clips(spec, only, force, dry=False):
    stills, clips = newest(spec["STILLS"]), newest(spec["CLIPS"])
    times, driver = hook_max_times()
    jobs, msgs, total, table = [], [], 0, []
    base = VIDEO / "clips"
    for shot, row in story_sort(spec, clips.items()):
        s = sid(spec, shot)
        refs, body, d, slot, need = build_clip(spec, stills, times, row)
        out = base / folder("clip", s) / f"clip-{s}-v{row['v']}.mp4"
        pf = out.parent / "prompts" / f"clip-{s}-v{row['v']}.md"
        if not dry and (not only or shot in only or s in only):
            m = write_prompt(pf, f"# clip {shot} v{row['v']} from {Path(refs[0][0]).name}\n\n```text\n{body}\n```\n", force)
            m and msgs.append(m)
        job = {"id": f"clip-{s}-v{row['v']}", "kind": "video", "prompt_file": rel(pf, base), "aspect": "9:16",
               "duration": d, "resolution": "720p", "timeout": 1500, "output": rel(out, base)}
        if row.get("start_frame"):
            job["start_frame"] = rel(refs[0][0], base)
        else:
            job["ingredient"] = [rel(r[0], base) for r in refs]
        jobs.append(job)
        if not only or shot in only or s in only:
            total += credits(d)
            drv = f" (max {driver[shot]})" if shot in driver else ""
            table.append(f"  {shot:>5}  slot {slot:4.1f}s{drv}  needs {need:4.1f}s  ->  {d:2d}s  {credits(d):3d} cr" + ("  (speaks)" if row.get("says") else ""))
    if dry:
        print("\n".join(table) + f"\n{len(table)} clips, about {total} credits at 720p (1080p upsample is free)")
        return
    (base / "clips-batch.json").write_text(json.dumps({"jobs": jobs}, indent=2) + "\n")
    print("\n".join(msgs) + f"\n{len(jobs)} clip jobs in clips/clips-batch.json, about {total} credits for the ones named")


NAME_RX = re.compile(r"[A-Z][a-z]+")


def cmd_lint(spec):
    errs, warns = [], []
    stills, clips = newest(spec["STILLS"]), newest(spec["CLIPS"])
    names = {c: [n.lower() for n in d.get("names", [c])] for c, d in spec["CHAR"].items()}
    for e, d in spec["ENV"].items():
        for k in ("sheet", "reverse"):
            if d.get(k) and not (VIDEO / d[k]).is_file():
                warns.append(f"ENV {e}: {k} {d[k]} not made yet")
        if not d.get("reverse") and d.get("reverse") is not False:
            warns.append(f"ENV {e}: no reverse sheet; any shot looking back across this place will invent it (make one from the main sheet, "
                         "or reverse=False when no shot ever looks back: a one-shot place, an inner world seen one way)")
    for c, d in {**spec["CHAR"], **spec["PROP"]}.items():
        if not (VIDEO / d["sheet"]).is_file():
            warns.append(f"sheet for {c}: {d['sheet']} not made yet")
    for shot, row in stills.items():
        where = f"still {shot} v{row['v']}"
        try:
            refs = still_refs(spec, stills, row)
        except SystemExit as e:
            errs.append(str(e).replace("prompts.py: ", ""))
            continue
        if not row.get("env") and row.get("style", spec["STYLE"]) != "medical-cgi" and not row.get("no_env") and not row.get("hero"):
            errs.append(f"{where}: no environment sheet; every still needs the room's sheet or it drifts to another place/style (env='...'; "
                        "hero=True for a one-shot place whose still is its own look reference; no_env=True for macro/CGI)")
        if row.get("hero") and not row.get("env") and not row.get("extra") and not row.get("prior"):
            warns.append(f"{where}: hero still with no place reference: add extra=['<an approved still of this video>'] so it keeps the series look")
        for ex in row.get("extra", []):
            if not (VIDEO / ex).is_file():
                errs.append(f"{where}: extra reference {ex} not found")
        text = f"{row.get('scene', '')} {row.get('cam', '')}"
        low = text.lower()
        present_bases = {spec["CHAR"][c].get("name", c.split("-")[0]).lower() for c in row.get("chars", []) if c in spec["CHAR"]}
        for c, ns in names.items():
            base_name = spec["CHAR"][c].get("name", c.split("-")[0]).lower()
            if c in row.get("chars", []) or base_name in present_bases:
                continue
            cleaned = re.sub(rf"\b{re.escape(base_name)}'s\s+pov\b", "", low)
            if any(re.search(rf"\b{re.escape(n)}\b", cleaned) for n in ns):
                warns.append(f"{where}: mentions {c} but has no {c} sheet in chars (add it, or reword if {c} is not in frame)")
        if len(refs) > MAX_REFS["still"]:
            errs.append(f"{where}: {len(refs)} references, Flow images take {MAX_REFS['still']}")
        for rid, w, fix, s in risks.scan(row.get("scene", "")):
            warns.append(f"{where}: {rid} '{w}' -> {fix}")
        if row.get("facing", "main") not in ("main", "reverse", "both"):
            errs.append(f"{where}: facing must be main, reverse or both")
        if row.get("facing", "main") == "main" and re.search(r"\b(over[- ]the[- ]shoulder|ots|looking back|reverse angle)\b", text, re.I):
            warns.append(f"{where}: OTS/reverse framing with facing='main' — verify it shouldn't be facing='reverse' or 'both' so Flow doesn't duplicate the sofa/bench")
    # Multi-shot conversation / room anchor check: consecutive stills in the same room with shared characters need a master anchor
    ordered_stills = list(story_sort(spec, stills.items()))
    for (s_prev, r_prev), (s_cur, r_cur) in zip(ordered_stills, ordered_stills[1:]):
        if (r_prev.get("env") and r_prev.get("env") == r_cur.get("env")
                and len(set(r_prev.get("chars", [])) & set(r_cur.get("chars", []))) >= 1
                and not r_cur.get("prior") and not r_cur.get("extra")):
            warns.append(f"still {s_cur} v{r_cur['v']}: continues same room '{r_cur['env']}' after {s_prev} with no prior= anchor or extra= crop — lock a master anchor still first (multi-shot-scenes.md)")
    times, _ = hook_max_times()
    merged = {m for r in clips.values() for m in r.get("merge", [])}
    for shot, row in clips.items():
        where = f"clip {shot} v{row['v']}"
        try:
            refs, body, d, slot, need = build_clip(spec, stills, times, row)
        except SystemExit as e:
            errs.append(str(e).replace("prompts.py: ", ""))
            continue
        if len(refs) > MAX_REFS["clip"]:
            errs.append(f"{where}: {len(refs)} references, Flow clips take {MAX_REFS['clip']} (drop props or the reverse sheet)")
        for ex in row.get("extra", []):
            if not (VIDEO / ex).is_file():
                errs.append(f"{where}: extra reference {ex} not found")
        floor = need if row.get("says") else slot + 1
        if row.get("dur") and row["dur"] < floor - 0.05:
            errs.append(f"{where}: dur {row['dur']} s can't fill the {slot:.1f} s slot{' and its spoken line' if row.get('says') else ''} after the lead-in trim (needs {floor:.1f} s); never slow a clip to fill a slot")
        elif row.get("dur") and row["dur"] < need - 0.05:
            warns.append(f"{where}: dur {row['dur']} s leaves under 2 s of head-room over the {slot:.1f} s slot (the default would be {d if not row.get('dur') else clip_length(slot, None)[0]} s)")
        if d > 10:
            warns.append(f"{where}: {d} s needs Omni 1.2 (3-15 s); 1.1 accounts stop at 10")
        st_row = stills.get(row.get("still_of", row["id"]), {})
        back_txt = f"{row.get('action', '')} {st_row.get('scene', '')} {st_row.get('cam', '')}"
        if (not row.get("start_frame") and st_row.get("chars")
                and re.search(r"\b(from behind|walking away|back to camera|back view|away from camera)\b", back_txt, re.I)):
            warns.append(f"{where}: back-view clip with front character sheet in --ingredient causes 180-deg turn-around flips — use start_frame=True and state 'seen ONLY from behind, never turns toward camera'")
        if shot not in times and not row.get("slot") and times:
            warns.append(f"{where}: not in PLAN.md's Time column; give it slot=seconds")
        beats = [float(m[1]) for m in re.finditer(r"\b\d+(?:\.\d+)?\s*[–-]\s*(\d+(?:\.\d+)?)\s*s\b", row.get("action", ""))]
        if beats and max(beats) < min(slot + 1.0, d - 1.5):  # the edit uses ~0.5 s lead-in + the slot; past that the tail may drift
            warns.append(f"{where}: action beats stop at {max(beats):g} s but the edit uses about {slot + 1.0:.1f} s of this {d} s clip "
                         "(extend the beats so the used part has direction)")
        for rid, w, fix, s in risks.scan(row.get("action", "")):
            warns.append(f"{where}: {rid} '{w}' -> {fix}")
    plan = [r[0] for r in plan_rows()]
    if plan:
        no_still = [p for p in plan if p not in stills and p not in merged]
        no_clip = [p for p in plan if p not in clips and p not in merged and not any(p == r.get("still_of") for r in clips.values())]
        short = lambda xs: ", ".join(xs[:15]) + (f" and {len(xs) - 15} more" if len(xs) > 15 else "")
        no_still and warns.append(f"{len(no_still)} PLAN shots without a STILLS row: {short(no_still)}")
        clips and no_clip and warns.append(f"{len(no_clip)} PLAN shots without a CLIPS row (or merge=[...]): {short(no_clip)}")
        talking = [r for r in clips.values() if r.get("says") and r["says"][2:3] != ("off",)]
        if len(clips) >= 10:
            share = len(talking) / len(clips)
            if share > 0.2:
                warns.append(f"{len(talking)}/{len(clips)} clips speak/sing on camera ({share:.0%}); a few chosen lines land harder than many (aim 5-15%)")
    for e in errs:
        print("ERROR ", e)
    for w in warns:
        print("check ", w)
    print(f"{len(errs)} error(s), {len(warns)} thing(s) to check")
    return 1 if errs else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["lint", "stills", "clips", "cost"])
    ap.add_argument("shots", nargs="*")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--spec", help="default: <video>/spec/shots.py")
    ap.add_argument("--video", help="video folder (default: the folder holding this scripts/ folder)")
    a = ap.parse_args()
    global VIDEO
    if a.video:
        VIDEO = Path(a.video).resolve()
    spec = load_spec(Path(a.spec) if a.spec else VIDEO / "spec" / "shots.py")
    only = set(a.shots)
    if a.cmd == "lint":
        sys.exit(cmd_lint(spec))
    if a.cmd in ("stills", "clips") and not a.force:
        if cmd_lint(spec) != 0:
            die("fix the ERROR(s) above before writing prompts (or pass --force to write anyway)")
    if a.cmd == "stills":
        cmd_stills(spec, only, a.force)
    elif a.cmd == "clips":
        cmd_clips(spec, only, a.force)
    else:
        cmd_clips(spec, only, False, dry=True)


if __name__ == "__main__":
    main()
