#!/usr/bin/env python3
"""Plan a short video from a client brief: folders, voiceover timing, and PLAN.pdf from PLAN.md.

  plan.py init CLIENT_DIR [video-N]            brief/, video-N/PLAN.md, video-N/voiceover/ (never overwrites); first
                                               moves loose files into place: videos to video-N/reference-video/,
                                               the rest (brief, docs, images) to brief/
  plan.py voiceover VIDEO_DIR [--voices WORD]  time each line of VIDEO_DIR/voiceover/script.md:
                                               the real voiceover/recording.* if present (transcribe skill),
                                               otherwise a Cartesia scratch read; writes
                                               voiceover/timing.md
  plan.py voiceover VIDEO_DIR --on-camera      lines spoken inside the clips (Flow makes the voice): time each
                                               from its word count, no Cartesia; writes voiceover/timing.md
  plan.py lint VIDEO_DIR                       check the shot table before anyone sees it: hard-for-the-model
                                               actions (video-production's risks.py), the hook, repeated framings,
                                               long or two-idea lines, the on-camera share, speech slots
  plan.py feedback VIDEO_DIR [--loom URL] [--from FILE]
                                               client notes: saves the text (stdin or FILE) verbatim to
                                               brief/feedback/DATE/client.md, downloads a Loom with yt-dlp,
                                               transcribes it and makes frame sheets, then prints what to read
  plan.py pdf VIDEO_DIR                        PLAN.pdf from PLAN.md (rerun after every edit); first rewrites
                                               the summary line under the title (shots, length, average and
                                               longest shot) and flags gaps, overlaps and shots over 10 s

Settings come from VIDEO_DIR/project.conf when it exists (CARTESIA_VOICE, CARTESIA_SPEED,
CARTESIA_MODEL, CARTESIA_API_KEY). The key falls back to $CARTESIA_API_KEY, then
~/.config/cartesia/api_key.
"""
import argparse
import difflib
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
CLIP_LENGTHS = (4, 6, 8, 10, 12, 15)  # 12/15 s need Omni 1.2 (3-15 s); 1.1 accounts stop at 10
HEADROOM = 2.0  # seconds of picture past a slot: the edit trims a long clip, but a short one would have to be slowed (never)
TIME = re.compile(r"^([\d.]+)\s*[–-]\s*([\d.]+)\s*s$")  # a shot's Time cell: "12.6 – 14.4 s"
ON_CAMERA_WPS = 3.2  # words per second Flow speaks a line asked for "at a brisk, natural pace" (Mysa video 2, measured: 3.0-3.3)
ON_CAMERA_HEADROOM = 2.5  # Flow often starts the line ~1 s in and needs a beat after it; shorter clips cut the last word
LINE_GAP = 0.4  # pause between lines in the scratch read
CARTESIA = "https://api.cartesia.ai"
CARTESIA_VERSION = "2026-08-14"
BROWSERS = ["chromium", "google-chrome-stable", "google-chrome", "chrome", "brave"]


def die(msg):
    sys.exit(f"error: {msg}")


def conf(video):
    c = {"CARTESIA_API_KEY": "", "CARTESIA_MODEL": "sonic-3.6", "CARTESIA_VOICE": "a33f7a4c-100f-41cf-a1fd-5822e8fc253f",
         "CARTESIA_SPEED": "1.0"}
    p = video / "project.conf"
    if p.is_file():
        for line in p.read_text().splitlines():
            line = line.split("#", 1)[0].strip()
            if "=" in line:
                k, v = line.split("=", 1)
                if v.strip():
                    c[k.strip()] = v.strip().strip("\"'")
    key_file = Path.home() / ".config" / "cartesia" / "api_key"
    c["CARTESIA_API_KEY"] = (c["CARTESIA_API_KEY"] or os.environ.get("CARTESIA_API_KEY", "")
                             or (key_file.read_text().strip() if key_file.is_file() else ""))
    return c


def ffprobe_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


# ---------- init ----------

VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi"}
KEEP = {"AGENTS.md", "CLAUDE.md", "PLAN.md", "PLAN.pdf", "project.conf"}


def tidy(folder, brief, refs):
    """Move files the user dropped loose in `folder` into place (a move, never a copy; nothing is overwritten):
    videos (and files named after them, like REF.words.json) to refs/, everything else (brief PDFs, docs, images,
    audio, zips) to brief/."""
    loose = [f for f in sorted(folder.iterdir()) if f.is_file() and not f.name.startswith(".") and f.name not in KEEP]
    stems = [f.stem for f in loose if f.suffix.lower() in VIDEO_EXT]
    moved = []
    for f in loose:
        to = refs if f.suffix.lower() in VIDEO_EXT or any(f.name.startswith(st + ".") for st in stems) else brief
        dest = to / f.name
        if dest.exists():
            print(f"left {f.name}: {dest} already exists")
            continue
        to.mkdir(parents=True, exist_ok=True)
        shutil.move(str(f), str(dest))
        moved.append(f"{f.name} → {dest.parent.name}/")
    return moved


def cmd_init(args):
    root = Path(args.client).expanduser().resolve()
    video = root / args.video
    # files dropped loose in the video folder belong to this video (the client's top folder is never touched)
    moved = tidy(video, video / "brief", video / "reference-video") if video.exists() else []
    if moved:
        print("moved loose files into place:\n  " + "\n  ".join(moved))
    if video != root and root.is_dir():  # the client's top folder is only reported: it may hold other videos' files
        top = [f.name for f in sorted(root.iterdir()) if f.is_file() and not f.name.startswith(".") and f.name not in KEEP]
        if top:
            print("in the client folder, not moved (read them; move this video's into brief/):\n  " + "\n  ".join(top))
    for d in ((video / "brief") if (video / "brief").exists() else (root / "brief"), video / "voiceover"):
        d.mkdir(parents=True, exist_ok=True)
    plan = video / "PLAN.md"
    if not plan.exists():
        shutil.copy(SKILL / "templates" / "PLAN.md", plan)
        print(f"created {plan.relative_to(root)}")
    script = video / "voiceover" / "script.md"
    if not script.exists():
        script.write_text("# Voiceover script: one spoken line per row, in story order, worded exactly as the client wrote it\n")
        print(f"created {script.relative_to(root)}")
    print(f"\nClient: {root}\nVideo:  {video}")


# ---------- voiceover timing ----------

def real_voiceover(video):
    return next((p for ext in ("wav", "mp3", "m4a", "aac") for p in [video / "voiceover" / f"recording.{ext}"] if p.is_file()), None)


def script_lines(video):
    p = video / "voiceover" / "script.md"
    if not p.is_file():
        die(f"write the voiceover script to {p} first: one spoken line per row, in story order")
    lines = []
    for raw in p.read_text().splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        lines.append(re.sub(r"^(\d+[.)]|[-*])\s+", "", s).strip().strip('"“”'))
    if not lines:
        die(f"{p} has no lines")
    return lines


def cartesia(c, path, body=None):
    if not c["CARTESIA_API_KEY"]:
        die("no Cartesia key: save it once to ~/.config/cartesia/api_key (chmod 600), or put the real voiceover at voiceover/recording.wav")
    req = urllib.request.Request(CARTESIA + path, data=json.dumps(body).encode() if body else None, headers={
        "Cartesia-Version": CARTESIA_VERSION, "Authorization": f"Bearer {c['CARTESIA_API_KEY']}",
        "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        die(f"Cartesia {e.code}: {e.read().decode(errors='replace')[:300]}")


def scratch_read(c, video, lines):
    """One Cartesia read per line (cached by text, voice and speed), joined into voiceover/scratch.wav."""
    rate, width = 44100, 2  # raw 16-bit mono PCM: Cartesia's streamed WAV header has no real length
    folder = video / "voiceover" / "lines"
    folder.mkdir(parents=True, exist_ok=True)
    pcm = []
    for i, text in enumerate(lines, 1):
        key = hashlib.sha1("|".join([text, c["CARTESIA_MODEL"], c["CARTESIA_VOICE"], c["CARTESIA_SPEED"]]).encode()).hexdigest()[:8]
        f = folder / f"{i:02d}-{key}.pcm"
        if not f.is_file():
            print(f"reading line {i}: {text}")
            f.write_bytes(cartesia(c, "/tts/bytes", {
                "model_id": c["CARTESIA_MODEL"], "transcript": text, "language": "en",
                "voice": {"mode": "id", "id": c["CARTESIA_VOICE"]},
                "output_format": {"container": "raw", "encoding": "pcm_s16le", "sample_rate": rate},
                "generation_config": {"speed": float(c["CARTESIA_SPEED"])}}))
        pcm.append(f)
    for old in folder.iterdir():
        old in pcm or old.unlink()
    dest = video / "voiceover" / "scratch.wav"
    gap = b"\0" * (int(LINE_GAP * rate) * width)
    timings, t = [], 0.0
    with wave.open(str(dest), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(width)
        out.setframerate(rate)
        for i, f in enumerate(pcm):
            data = f.read_bytes()
            d = len(data) / (rate * width)
            out.writeframes(data + (gap if i < len(pcm) - 1 else b""))
            timings.append((t, t + d))
            t += d + LINE_GAP
    return dest, timings


def heard_times(audio, lines):
    """Start and end of each script line in the real voiceover, from speech-to-text word timestamps (transcribe skill)."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "transcribe" / "scripts"))
    try:
        from transcribe import words
    except ImportError:
        die("needs the transcribe skill next to this one (skills/transcribe), used to time the real voiceover")
    num_w = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven",
             "8": "eight", "9": "nine", "10": "ten", "11": "eleven", "12": "twelve", "13": "thirteen", "14": "fourteen",
             "15": "fifteen", "16": "sixteen", "17": "seventeen", "18": "eighteen", "19": "nineteen", "20": "twenty"}
    def expand(text):
        # split camelCase / alpha-digit boundaries (Blend11 -> blend eleven, goodMix -> good mix)
        s = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
        s = re.sub(r"([A-Za-z])(\d)", r"\1 \2", s)
        s = re.sub(r"(\d)([A-Za-z])", r"\1 \2", s)
        toks = []
        for raw in re.split(r"[\s\-–—/]+", s):
            w = re.sub(r"[^a-z0-9']", "", raw.lower())
            if w in num_w:
                toks.append(num_w[w])
            elif w:
                toks.append(w)
        return toks
    wj = audio.with_suffix(".words.json")  # `cartesia say` writes its own exact word times here
    if wj.is_file() and wj.stat().st_mtime >= audio.stat().st_mtime:
        print(f"word times from {wj.name}")
        raw_w = json.loads(wj.read_text())
        raw_w = raw_w["words"] if isinstance(raw_w, dict) else raw_w
        got = [(w["word"], w["start"], w["end"]) for w in raw_w]
        src_note = f"timed from {wj.name}"
    else:
        song = (audio.parent.parent / "song").is_dir()   # a sung ad: time the separated vocals, not the mix
        print(f"transcribing {audio.name}{' (vocal stem: song)' if song else ''} ...")
        got = words(audio, vocals=song)
        src_note = "timed with speech-to-text"
    heard = [(tok, s, e) for w, s, e in got for tok in expand(w)]
    script = [(i, tok) for i, line in enumerate(lines) for tok in expand(line)]
    matched = {}
    sm = difflib.SequenceMatcher(None, [s[1] for s in script], [h[0] for h in heard], autojunk=False)
    for a, b, n in sm.get_matching_blocks():
        for k in range(n):
            matched[a + k] = b + k  # script token -> heard token
    # A line's first or last words can miss the ASR (brand names, numbers): step out from the nearest matched
    # word by the count of unmatched words, never into the neighbouring line, so a cut never lands mid-line.
    timings, prev_end = [], -1
    for i in range(len(lines)):
        ks = [k for k, (li, _) in enumerate(script) if li == i]
        hit = [k for k in ks if k in matched]
        if not hit:
            timings.append(None)
            continue
        first, last = hit[0], hit[-1]
        h0 = max(matched[first] - (first - ks[0]), prev_end + 1, 0)
        nxt = next((matched[k] for k in range(ks[-1] + 1, len(script)) if k in matched), len(heard))
        h1 = min(matched[last] + (ks[-1] - last), nxt - 1, len(heard) - 1)
        h0 = min(h0, matched[first])
        h1 = max(h1, matched[last])
        start = heard[h0][1]
        missing = (first - ks[0]) - (matched[first] - h0)  # leading words the ASR never wrote down
        if missing > 0:  # ~0.3 s a word, back into the pause before, never before the last line ended
            start = max(start - 0.3 * missing, heard[prev_end][2] + 0.05 if prev_end >= 0 else 0.0)
        timings.append((round(start, 2), heard[h1][2]))
        prev_end = h1
    return timings, src_note


def clip_for(seconds):
    return next((n for n in CLIP_LENGTHS if n >= seconds + HEADROOM), None)


def on_camera_timing(video, lines):
    """Lines spoken by characters inside the clip: Flow makes the voice, so time each line from its word count."""
    rows = ["| Line | Words | Length | Clips | Text |", "|---|---|---|---|---|"]
    total = sum(len(t.split()) for t in lines) / ON_CAMERA_WPS
    for i, text in enumerate(lines, 1):
        words = len(text.split())
        length = words / ON_CAMERA_WPS
        clip = next((n for n in CLIP_LENGTHS if n >= length + ON_CAMERA_HEADROOM), None)
        if clip:
            clips = f"{clip} s"
        else:  # the fewest clips of up to 10 s, each holding whole sentences
            n = -(-(length + ON_CAMERA_HEADROOM) // 10)
            clips = f"split into {int(n)} × 10 s at a sentence break (or one 15 s on Omni 1.2)"
        rows.append(f"| {i} | {words} | {length:.1f} s | {clips} | {text} |")
    body = (f"# Line timing (spoken on camera)\n\nSource: word count. Length {total:.1f} s of speech.\n\nFlow generates the voice inside each clip, so each line is timed from "
            f"its word count at {ON_CAMERA_WPS:g} words a second, a brisk delivery. Clips is the shortest Flow length that "
            f"holds the line plus {ON_CAMERA_HEADROOM:g} s; a longer line gets the fewest 10 s clips, split only at a sentence break, "
            f"chained so it plays as one shot.\n\n" + "\n".join(rows) + "\n")
    (video / "voiceover" / "timing.md").write_text(body)
    print(body + f"\n{video / 'voiceover' / 'timing.md'}")


def cmd_voiceover(args):
    video = Path(args.video).expanduser().resolve()
    c = conf(video)
    if args.on_camera:
        return on_camera_timing(video, script_lines(video))
    if args.voices is not None:
        q = urllib.parse.urlencode({"limit": 100, **({"q": args.voices} if args.voices else {})})
        for v in json.loads(cartesia(c, f"/voices?{q}"))["data"]:
            if v.get("language") == "en":
                print(f"{v['id']}  {v['name']:<14} {(v.get('description') or '')[:80]}")
        return
    lines = script_lines(video)
    audio = real_voiceover(video)
    speed = args.speed or 1.0
    if audio:
        timings, src_note = heard_times(audio, lines)
        source = f"{audio.name} (the real voiceover, {src_note}" + (f", scaled to {speed:g}x)" if speed != 1.0 else ")")
    else:
        audio, timings = scratch_read(c, video, lines)
        source = f"{audio.name} (Cartesia scratch read, voice {c['CARTESIA_VOICE']}, speed {c['CARTESIA_SPEED']})"
    total = ffprobe_duration(audio) / speed
    if speed != 1.0:
        timings = [(s / speed, e / speed) if tm else None for tm in timings for s, e in ([tm] if tm else [(0, 0)])]
    starts = [tm[0] for tm in timings if tm]
    rows = ["| Line | In | Out | Slot | Clip | Text |", "|---|---|---|---|---|---|"]
    for i, (text, tm) in enumerate(zip(lines, timings), 1):
        if tm is None:
            rows.append(f"| {i} | ? | ? | ? | ? | {text} (not found in the audio: check the script matches the recording) |")
            continue
        start, end = tm
        slot = next((s for s in starts if s > start), total) - start  # until the next line starts
        clip = clip_for(slot)
        rows.append(f"| {i} | {start:.1f} | {end:.1f} | {slot:.1f} s | {f'{clip} s' if clip else 'split'} | {text} |")
    body = (f"# Voiceover timing\n\nSource: `{source}`. Length {total:.1f} s.\n\n"
            f"Slot runs from the line's start to the next line's start (the last one to the end of the audio): the picture "
            f"under that line must cover it. Clip is the shortest Flow length that holds the slot plus {HEADROOM:.0f} s. "
            f"A line marked split needs two or more shots whose lengths add up to at least the slot plus {HEADROOM:.0f} s. "
            f"In and Out are the caption in/out times.\n\n" + "\n".join(rows) + "\n")
    out_name = f"timing-{speed:g}x.md" if speed != 1.0 else "timing.md"
    (video / "voiceover" / out_name).write_text(body)
    print(body + f"\n{video / 'voiceover' / out_name}")


# ---------- PLAN.pdf ----------

def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    return s


def md_to_html(md, base):
    """The Markdown PLAN.md uses: headings, paragraphs, lists, tables, bold, italics, code, images."""
    out, lines, i = [], [l for l in md.splitlines() if not l.strip().startswith("<!--")], 0
    cell = lambda row: [c.strip() for c in row.strip().strip("|").split("|")]
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif m := re.match(r"^(#{1,4})\s+(.*)", line):
            n = len(m[1])
            out.append(f"<h{n}>{inline(m[2])}</h{n}>")
            i += 1
        elif line.lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            head = cell(line)
            i += 2
            body = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                body.append(cell(lines[i]))
                i += 1
            cls = " ".join(re.sub(r"[^a-z]+", "-", h.lower()).strip("-") for h in head)
            out.append(f'<table class="{cls}"><thead><tr>' + "".join(f"<th>{inline(h)}</th>" for h in head) + "</tr></thead><tbody>")
            for r in body:
                cells = []
                for c in r:
                    img = re.fullmatch(r"!\[[^\]]*\]\(([^)]+)\)", c)
                    if img and (base / img[1]).is_file():
                        cells.append(f'<td><img src="{(base / img[1]).resolve().as_uri()}"></td>')
                    else:
                        cells.append(f"<td>{inline(c)}</td>")
                out.append("<tr>" + "".join(cells) + "</tr>")
            out.append("</tbody></table>")
        elif re.match(r"^\s*([-*]|\d+\.)\s+", line):
            tag = "ol" if re.match(r"^\s*\d+\.", line) else "ul"
            items = []
            while i < len(lines) and re.match(r"^\s*([-*]|\d+\.)\s+", lines[i]):
                items.append(re.sub(r"^\s*([-*]|\d+\.)\s+", "", lines[i]))
                i += 1
            box = lambda x: re.sub(r"^\[([ xX])\]\s*", lambda m: "☑ " if m[1] != " " else "☐ ", x)
            cls = ' class="checks"' if all(re.match(r"^\[[ xX]\]", x) for x in items) else ""
            out.append(f"<{tag}{cls}>" + "".join(f"<li>{inline(box(x))}</li>" for x in items) + f"</{tag}>")
        else:
            para = []
            while i < len(lines) and lines[i].strip() and not re.match(r"^(#|\s*\||\s*([-*]|\d+\.)\s)", lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append(f"<p>{inline(' '.join(para))}</p>")
    return "\n".join(out)


CSS = """
@page { size: A4; margin: 14mm; }
body { font: 10pt Arial, sans-serif; color: #000; background: #fff; }
h1 { font-size: 14pt; margin: 0 0 4px; } p { margin: 0 0 6px; } code { font-size: 9pt; }
table { border-collapse: collapse; width: 100%; margin-top: 8px; }
th, td { border: 1px solid #000; padding: 5px 6px; vertical-align: top; text-align: left; }
th { font-weight: bold; } tr { page-break-inside: avoid; }
table.what-we-show td:nth-child(1) { width: 7%; }
table.what-we-show td:nth-child(2) { width: 14%; white-space: nowrap; }
table.what-we-show td:nth-child(3) { width: 32%; }
"""


def shots(md, main_only=False):
    """[(shot, start, end)] from the shot table's Time column."""
    out = []
    for l in md.splitlines():
        c = [x.strip() for x in l.strip().strip("|").split("|")]
        if l.lstrip().startswith("|") and len(c) > 1 and (m := TIME.match(c[1])):
            if main_only and not re.fullmatch(r"\d+[a-z]?", c[0]):
                continue
            out.append((c[0], float(m[1]), float(m[2])))
    return out


def song_take(video):
    takes = video / "song" / "takes"
    return next((takes / f"hook-1.{e}" for e in ("mp3", "wav", "m4a", "aac") if (takes / f"hook-1.{e}").is_file()), None)


def summary(md, video):
    """Rewrite the line under the title and print what to check in the shot timings."""
    rows = shots(md, main_only=True) or shots(md)
    if not rows:
        return md
    end = rows[-1][2]
    longest = max(rows, key=lambda r: r[2] - r[1])
    vo = real_voiceover(video) or next((p for p in [video / "voiceover" / "scratch.wav"] if p.is_file()), None)
    sg = song_take(video)
    audio = vo or sg
    if vo:
        timed = f"timed to `voiceover/{vo.name}`"
    elif sg:
        timed = f"timed to `song/takes/{sg.name}`"
    else:
        timed = "not timed to a voiceover yet"
    line = (f"{len(rows)} shots, {end:.1f} s, {timed}. New shot every {end / len(rows):.1f} s on average; "
            f"longest {longest[2] - longest[1]:.1f} s (shot {longest[0]}).")
    for (a, _, e), (b, s, _) in zip(rows, rows[1:]):
        if abs(s - e) > 0.05:
            print(f"  check: shot {a} ends at {e:.1f} s but shot {b} starts at {s:.1f} s")
    for n, s, e in rows:
        if e - s > 10:
            print(f"  check shot {n}: {e - s:.1f} s is longer than a 10 s clip; split it")
        elif e - s < 1.2:
            print(f"  check shot {n}: {e - s:.1f} s")
    if audio and end + 0.05 < ffprobe_duration(audio):
        print(f"  check: the shots end at {end:.1f} s, before the voiceover ({ffprobe_duration(audio):.1f} s)")
    m = re.search(r"^# .*\n\n", md, re.M)
    if not m:
        return md
    rest = md[m.end():]
    if not rest.startswith(("**", "|")):  # replace the old summary line, else insert one
        rest = rest.split("\n", 1)[1].lstrip("\n") if "\n" in rest else ""
    return md[:m.end()] + line + "\n\n" + rest


RISKS = SKILL.parent / "video-production" / "scripts" / "risks.py"
TALK = re.compile(r"lip-?sync|\b(says|sings|speaks|talks|asks|shouts|whispers|mouths)\b|\bto camera\b[^.;]{0,20}[\"“']", re.I)  # "turns to camera" alone is a look
FRAMING = re.compile(r"\b(wide|medium|close|close-up|closer|extreme|low|high|top-down|overhead|pov|over-the-shoulder|front-on|"
                     r"side-on|side view|profile|tracking|follow|insert|macro|aerial|from behind|behind|two-shot|full[- ]length|establishing|"
                     r"shoulder|selfie|view|angle|zoom(ed)?|framing|shot|push-in|pull-out|pull back|locked|cutaway|cross-section|reverse|tilt|crane|"
                     r"glide|dolly|orbit|pan|handheld|split-screen|montage)\b", re.I)
SHOT_ID = re.compile(r"[A-Za-z]?\d+[a-z]?")  # 3, 12b, B1a: what make.py, song.py onsets and fc_hooks read


def talks(what):
    """True when the shot has someone speak or sing on camera ("no lip-sync" and "never speaks" don't count)."""
    return any(not re.search(r"\b(no|not|never|without|silent)\b[^.;]{0,12}$", what[:m.start()], re.I) for m in TALK.finditer(what))


def table(md):
    """[(shot, start, end, voiceover, what we show)] from the shot table."""
    out = []
    for l in md.splitlines():
        c = [x.strip() for x in l.strip().strip("|").split("|")]
        if l.lstrip().startswith("|") and len(c) > 3 and (m := TIME.match(c[1])):
            out.append((c[0], float(m[1]), float(m[2]), c[2], " | ".join(c[3:])))
    return out


def cmd_lint(args):
    """Warnings, not rules: each line says why it matters and what usually fixes it."""
    video = Path(args.video).expanduser().resolve()
    plan = video / "PLAN.md"
    if not plan.is_file():
        die(f"no {plan}")
    rows = table(plan.read_text())
    if not rows:
        die("no shot table with Time cells like '0.0 – 3.2 s' in PLAN.md")
    notes = []
    say = lambda shot, msg: notes.append(f"  {shot:>5}  {msg}")
    for r in rows:
        if not SHOT_ID.fullmatch(r[0]):
            say(r[0], "shot id the scripts can't read: use 3, 12b, or B1a for a hook-2/3 opener")
    # the hook: the first seconds decide whether anyone watches the rest
    s0, a, b, vo, what = rows[0]
    if b - a > 3.5:
        say(s0, f"opening shot holds {b - a:.1f} s: the first image should change by ~3 s (split it, or cut on the first sung/spoken word)")
    if re.search(r"(talks?|speaks?|says|sings) to camera|talking head|introduces (her|him)self", what, re.I):
        say(s0, "opens on someone talking to camera: if the brief asks for it, keep it but give it an action already under way "
                "in the first second; otherwise show the line's problem literally (put the choice in Open questions)")
    if re.search(r"\b(locked|static)\b", what, re.I) and not re.search(r"push|pull|dolly|track|follow|tilt|pan|zoom|orbit", what, re.I):
        say(s0, "opening shot reads static: give it motion in the first second (a move, or an action already under way)")
    # the model: actions it rarely gets right
    if RISKS.is_file():
        import importlib.util
        spec = importlib.util.spec_from_file_location("risks", RISKS)
        risks = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(risks)
        for shot, _, _, _, what in rows:
            for rid, w, fix, _ in risks.scan(what):
                say(shot, f"hard for the model ({rid}: '{w}'): {fix}")
    # framing, line length, speech slots
    frame = lambda w: re.split(r"[:.]", w, maxsplit=1)[0].strip().lower()  # "kitchen, low angle, locked"
    for (s1, *_, w1), (s2, *_, w2) in zip(rows, rows[1:]):
        if FRAMING.search(frame(w2)) and frame(w1) == frame(w2) and not re.search(r"same|continu|chain", w2, re.I):
            say(s2, f"same framing as {s1} ('{frame(w2)[:50]}'): change the camera between adjacent shots, or say why it repeats")
    for shot, a, b, vo, what in rows:
        words = len(re.findall(r"[\w']+", re.sub(r"\(.*?\)|\[.*?\]", "", vo)))
        if words >= 12 and b - a < 6:
            say(shot, f"{words} words in {b - a:.1f} s: if the line holds two ideas, picture each one in its own shot")
        if b - a > 10:
            say(shot, f"{b - a:.1f} s: longer than one clip should carry; split it")
    bare = [r[0] for r in rows if not FRAMING.search(r[4][:140])]
    if bare:
        notes.append(f"  no framing in the first words of: {' '.join(bare)} (open with 'Place, framing:', e.g. 'Kitchen, low wide, locked:')")
    body = [r for r in rows if r[0][:1].isdigit()] or rows  # hook-2/3 openers (B1a, C2) are alternatives, not extra shots
    talk = [r[0] for r in body if talks(r[4])]
    share = len(talk) / len(body)
    is_song = bool(song_take(video) or (video / "song").is_dir())
    if len(body) >= 10 and share > 0.2:
        notes.append(f"  on camera: {len(talk)}/{len(body)} shots ({share:.0%}) speak or sing; 5-15% hits harder, keep the lines that land a turn")
    elif is_song and len(body) >= 15 and not talk:
        notes.append("  on camera: no shot speaks or sings; two or three well-chosen lines (the turn, the payoff) lift a sung ad")
    print("\n".join(notes) if notes else "nothing to check")
    print(f"\n{len(body)} shots" + (f" (+{len(rows) - len(body)} hook openers)" if len(rows) > len(body) else "")
          + f" · {len(notes)} note(s) · on camera {len(talk)} ({share:.0%})")


def cmd_feedback(args):
    """Client notes go in verbatim with their date, so every later change can quote the client's own words."""
    video = Path(args.video).expanduser().resolve()
    base = video / "brief" if (video / "brief").is_dir() else video.parent / "brief"
    import datetime
    dm = re.search(r"(\d{4}-\d{2}-\d{2})", Path(args.from_file).name) if args.from_file else None
    day = args.date or (dm[1] if dm else datetime.date.today().isoformat())
    dest = base / "feedback" / day
    n = 2
    while dest.exists() and any(dest.iterdir()):
        dest = base / "feedback" / f"{day}-{n}"
        n += 1
    dest.mkdir(parents=True, exist_ok=True)
    text = Path(args.from_file).read_text(encoding="utf-8-sig") if args.from_file else ("" if sys.stdin.isatty() else sys.stdin.read())
    if text.strip():
        (dest / "client.md").write_text(f"<!-- client feedback, verbatim, received {day} -->\n{text.rstrip()}\n")
        print(f"saved   {dest / 'client.md'}")
    if args.loom:
        if not shutil.which("yt-dlp"):
            die("needs yt-dlp to download the Loom")
        subprocess.run(["yt-dlp", "-q", "--no-playlist", "-f", "mp4/best", "-o", str(dest / "loom.%(ext)s"), args.loom], check=True)
        media = next(dest.glob("loom.*"))
        print(f"loom    {media}")
        if shutil.which("transcribe"):
            subprocess.run(["transcribe", str(media), "--out-dir", str(dest)], check=True, capture_output=True)
            print(f"words   {dest / (media.stem + '.txt')} (+ .words.json: what they say at each second)")
        sheet = dest / "frames-%02d.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(media), "-vf",
                        "fps=1/2,scale=360:-1,drawtext=text='%{pts\\:hms}':x=8:y=8:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.6,tile=4x4",
                        str(sheet)], check=True)
        print(f"frames  {len(list(dest.glob('frames-*.jpg')))} sheet(s), a frame every 2 s with its time: {dest}/frames-*.jpg")
    if not text.strip() and not args.loom:
        die("nothing to save: pipe the client's text in, pass --from FILE, or --loom URL")
    print("\nNext: read it all, list each note as a change (shot, what, why in the client's words), confirm the list "
          "with the user, then log the agreed ones in AGENTS.md Decisions with today's date.")


def cmd_pdf(args):
    video = Path(args.video).expanduser().resolve()
    plan = video / "PLAN.md"
    if not plan.is_file():
        die(f"no {plan}")
    browser = next((b for b in BROWSERS if shutil.which(b)), None)
    if not browser:
        die("needs Chromium or Chrome to print the PDF")
    md = plan.read_text()
    new = summary(md, video)
    if new != md:
        plan.write_text(md := new)
    doc = f"<!doctype html><html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{md_to_html(md, video)}</body></html>"
    dest = video / "PLAN.pdf"
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "plan.html"
        page.write_text(doc)
        r = subprocess.run([browser, "--headless", "--disable-gpu", "--no-pdf-header-footer", "--allow-file-access-from-files",
                            f"--user-data-dir={tmp}/profile", f"--print-to-pdf={dest}", page.as_uri()],
                           capture_output=True, text=True, timeout=120)
    if not dest.is_file() or dest.stat().st_mtime < plan.stat().st_mtime:
        die(f"PDF not written: {r.stderr.strip()[-400:]}")
    print(dest)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init")
    p.add_argument("client")
    p.add_argument("video", nargs="?", default="video-1")
    p = sub.add_parser("voiceover")
    p.add_argument("video")
    p.add_argument("--speed", type=float, default=1.0, help="playback speed to scale word timings to (e.g. 1.1 -> timing-1.1x.md)")
    p.add_argument("--on-camera", action="store_true", help="lines spoken inside the clips: time them from word count, no Cartesia")
    p.add_argument("--voices", nargs="?", const="", metavar="WORD", help="list Cartesia English voices, optionally matching WORD")
    p = sub.add_parser("pdf")
    p.add_argument("video")
    p = sub.add_parser("lint")
    p.add_argument("video")
    p = sub.add_parser("feedback")
    p.add_argument("video")
    p.add_argument("--loom", metavar="URL", help="a Loom (or any yt-dlp) link: download, transcribe, frame sheets")
    p.add_argument("--date", help="the day the client sent it (YYYY-MM-DD); default: a date in the file name, else today")
    p.add_argument("--from", dest="from_file", metavar="FILE", help="read the client's text from FILE instead of stdin")
    args = ap.parse_args()
    {"init": cmd_init, "voiceover": cmd_voiceover, "pdf": cmd_pdf, "lint": cmd_lint, "feedback": cmd_feedback}[args.cmd](args)


if __name__ == "__main__":
    main()
