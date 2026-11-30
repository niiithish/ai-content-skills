#!/usr/bin/env python3
"""Helpers for a sung ad: check the lyric sheet, and cut gapless song slices for the lip-sync shots.

  song.py lyrics LYRICS.txt [--video VIDEO_DIR] [--target SECONDS]   count sung words, estimate the song length, flag lines
                                                 too long or too short for one shot; with --video, write the
                                                 sung lines to VIDEO_DIR/voiceover/script.md for plan.py
  song.py slice VIDEO_DIR 1-2 7 15-16 [--all]    cut the song (voiceover/recording.*) into slices for those
                                                 lyric lines, from voiceover/timing.md; --all slices the
                                                 whole song into consecutive batches of up to 10 s
  song.py check VIDEO_DIR [--take hook-1] [--lyrics FILE]
                                                 did Suno sing every lyric line? flags dropped, half-sung
                                                 and repeated lines (fix with Suno's phrase-level edit)
  song.py onsets VIDEO_DIR [--take hook-1] [--rows 1a,1b|RX] [--first 15c=foam] [--pin 1f=7.07] [--write]
                                                 every PLAN.md shot's start snapped to where its first word
                                                 is sung on the vocal stem (1 frame early); --write puts the
                                                 times into PLAN.md's Time column. The first shot stays at 0 s
  song.py map VIDEO_DIR [--take hook-1]          optional: song/music-map-<take>.md (sections, instrumental gaps,
                                                 drops, climax) from Gemini via agy, for placing reveals and
                                                 transitions; cut times still come from onsets

A take lives in song/takes/<take>.mp3; `transcribe --vocals song/takes/<take>.mp3` adds its vocal stem
<take>.vocals.wav and <take>.words.json next to it (check/onsets say so when they are missing).

Lyric sheet format: [Section] tags, {music cues} and (backing answers) are not lead lines; [Spoken] and
other tags on their own line are skipped. Every other non-empty line is one sung (or spoken) lead line.
Slices share their boundaries (the midpoint of the silence between lines), so consecutive slices play
back to back with no gap and no overlap; the first slice starts at 0 s and the last runs to the end.
"""
import argparse
import difflib
import json
import re
import shutil
import tempfile
import unicodedata
import subprocess
import sys
from pathlib import Path

WORDS_PER_SECOND = 2.5  # sung delivery (Starpop's measure); spoken VO runs about 2.8-3.2
LINE_MIN, LINE_MAX = 4, 10  # words per lead line: one line is one shot of about 2-4 s
MAX_SLICE = 10.0  # longest clip the lip-sync models take in one generation (MiniMax H3 Max, Seedance 2.0)


def die(msg):
    sys.exit(f"error: {msg}")


def lead_lines(text):
    lines = []
    in_fence = False
    for raw in text.splitlines():
        s = raw.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if not s or s.startswith("#") or s.startswith("|") or s.startswith("**"):
            continue
        s = re.sub(r"\[[^\]]*\]", "", s)  # [Section] / [Spoken] tags
        s = re.sub(r"\{[^}]*\}", "", s)   # {music cues}
        s = re.sub(r"\([^)]*\)", "", s)   # (backing answers)
        s = re.sub(r"\s+", " ", s).strip(" -—")
        if re.search(r"[A-Za-z]", s):
            lines.append(s)
    return lines


def cmd_lyrics(args):
    p = Path(args.lyrics)
    text = p.read_text()
    if "```" in text:  # a script file: the lyrics live in the first fenced block
        m = re.search(r"```[^\n]*\n(.*?)```", text, re.S)
        text = m.group(1) if m else text
    lines = lead_lines(text)
    if not lines:
        die(f"no lyric lines found in {p}")
    words = sum(len(l.split()) for l in lines)
    secs = words / WORDS_PER_SECOND
    print(f"{len(lines)} lead lines · {words} words · about {int(secs // 60)}:{int(secs % 60):02d} of vocals "
          f"at {WORDS_PER_SECOND} words/s (instrumental breaks and held notes add more)")
    flagged = [(i, l) for i, l in enumerate(lines, 1) if not LINE_MIN <= len(l.split()) <= LINE_MAX]
    for i, l in flagged:
        n = len(l.split())
        print(f"  line {i}: {n} words ({'pair it with the next line' if n < LINE_MIN else 'split it in two, or if the client wrote it, plan two shots'}): {l}")
    if not flagged:
        print(f"  every line is {LINE_MIN}-{LINE_MAX} words")
    if args.target:
        verdict = ("OVER: cut lines before Suno" if secs > args.target else
                   "close: little room for an intro or breaks" if secs > 0.85 * args.target else "fits, with room for an intro and breaks")
        print(f"  brief's length {args.target:.0f} s vs about {secs:.0f} s of vocals: {verdict}")
    if args.video:
        out = Path(args.video) / "voiceover" / "script.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("# Sung lead lines, in song order (written by song.py lyrics; edit the lyric sheet, not this)\n\n"
                       + "\n".join(lines) + "\n")
        print(f"wrote {out}")


def recording(video, take="hook-1"):
    for p in ([video / "song" / "takes" / f"{take}.{e}" for e in ("mp3", "wav", "m4a", "aac")]
              + [video / "voiceover" / f"recording.{e}" for e in ("wav", "mp3", "m4a", "aac")]):
        if p.is_file():
            return p
    die(f"put the chosen song take at {video}/song/takes/{take}.mp3 (or voiceover/recording.wav) first")


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


def timing(video):
    p = video / "voiceover" / "timing.md"
    rows = {}
    if p.is_file():
        for line in p.read_text().splitlines():
            m = re.match(r"\|\s*(\d+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|", line)
            if m:
                rows[int(m.group(1))] = (float(m.group(2)), float(m.group(3)))
    if not rows and (video / "PLAN.md").is_file():
        for i, (_, s, e, _) in enumerate(plan_rows(video, r"\d+[a-z]?"), 1):
            rows[i] = (s, e)
    if not rows:
        die(f"no timed lines in {p} or PLAN.md (run plan.py voiceover or song.py onsets --write first)")
    return rows


def boundaries(rows, total):
    """Cut point before each line: the middle of the silence after the previous line. Line 1 starts at 0."""
    n = max(rows)
    b = {1: 0.0}
    for i in range(2, n + 1):
        prev = next((rows[k] for k in range(i - 1, 0, -1) if k in rows), None)
        if i in rows and prev:
            b[i] = (prev[1] + rows[i][0]) / 2
        elif i in rows:
            b[i] = rows[i][0]
    b[n + 1] = total
    return b, n


def cut(src, start, end, out):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ss", f"{start:.3f}", "-to", f"{end:.3f}",
                    "-ac", "2", "-ar", "44100", str(out)], check=True)


def cmd_slice(args):
    video = Path(args.video).expanduser().resolve()
    src = recording(video)
    rows = timing(video)
    total = duration(src)
    b, n = boundaries(rows, total)
    out_dir = video / "voiceover" / "slices"
    out_dir.mkdir(exist_ok=True)
    groups = []
    if args.all:  # consecutive batches of whole lines, each as long as fits in MAX_SLICE
        cuts = sorted(b)  # a line speech-to-text didn't find has no cut point: it rides inside its neighbour's slice
        k = 0
        while k < len(cuts) - 1:
            m = k + 1
            while m + 1 < len(cuts) and b[cuts[m + 1]] - b[cuts[k]] <= MAX_SLICE:
                m += 1
            groups.append((cuts[k], cuts[m] - 1))
            k = m
    else:
        for spec in args.lines:
            a, _, z = spec.partition("-")
            groups.append((int(a), int(z or a)))
    report = ["| Slice | Lines | In | Out | Length |", "|---|---|---|---|---|"]
    for a, z in groups:
        if a not in b or (z + 1) not in b:
            print(f"lines {a}-{z}: a line next to this range wasn't found in the audio (see timing.md); fix the script or cut by hand")
            continue
        start, end = b[a], b[z + 1]
        name = f"lines-{a}" + (f"-{z}" if z != a else "") + ".wav"
        cut(src, start, end, out_dir / name)
        flag = "  over 10 s: split the shot" if end - start > MAX_SLICE else ""
        report.append(f"| {name} | {a}-{z} | {start:.2f} | {end:.2f} | {end - start:.2f} s{flag} |")
    body = f"# Song slices\n\nFrom `{src.name}` ({total:.1f} s). Consecutive slices share their cut points: no gaps.\n\n" + "\n".join(report) + "\n"
    (out_dir / "slices.md").write_text(body)
    print(body)


# ---- takes: vocal stem, words, onsets -----------------------------------------------------------------------

FPS = 30
LEAD = 1        # frames the picture cuts before the voice comes in
QUIET = -52.0   # dB on the isolated vocal stem: below this the voice is silent (pauses.py's calibration)
STOP = set("a an the and or but so to of in on at for with my your our i you we it its is was be me oh yeah then "
           "that this there just now when im all up".split())


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()  # café -> cafe, not caf
    return re.sub(r"[^a-z0-9]", "", s.lower())


def same(a, b):
    """The same sung word: equal, or two spellings of it (mould/mold, colour/color, a phonetic brand spelling)."""
    if a == b:
        return True
    if a.isdigit() or b.isdigit():
        return False
    short, long_ = sorted((a, b), key=len)
    if len(short) >= 3 and len(long_) - len(short) == 1 and short in long_:  # way / away, flour / flours
        return True
    if len(short) < 4:
        return False
    if long_.startswith(short) and len(short) >= 0.6 * len(long_):  # trainers heard as "train (is)"
        return True
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.8


def align(a, b):
    """Map each lyric token (a) to a sung token (b), in order, so a common word can never jump ahead.
    Exact runs first (difflib), then inside each mismatched stretch: near-spellings, and words run together or
    split apart on either side (wholefood / whole food, C S I R O / CSIRO). Unmapped lyric tokens were not heard."""
    m = {}
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            m.update({i1 + q: j1 + q for q in range(i2 - i1)})
            continue
        i, j = i1, j1
        while i < i2 and j < j2:
            if same(a[i], b[j]):
                m[i] = j
                i, j = i + 1, j + 1
                continue
            for n in range(2, 7):
                if i + n <= i2 and same("".join(a[i:i + n]), b[j]):  # n lyric words sung (or heard) as one
                    m.update({i + q: j for q in range(n)})
                    i, j = i + n, j + 1
                    break
                if j + n <= j2 and same(a[i], "".join(b[j:j + n])):  # one lyric word heard as n
                    m[i] = j
                    i, j = i + 1, j + n
                    break
            else:  # skip ahead on whichever side meets its partner sooner
                db = next((d for d in range(1, j2 - j) if same(a[i], b[j + d])), None)
                da = next((d for d in range(1, i2 - i) if same(a[i + d], b[j])), None)
                if db is not None and (da is None or db <= da):
                    j += db
                elif da is not None:
                    i += da
                else:
                    i, j = i + 1, j + 1
    return m


def take_files(video, take):
    d = video / "song" / "takes"
    mp3 = next((d / f"{take}{e}" for e in (".mp3", ".wav", ".m4a") if (d / f"{take}{e}").is_file()), None)
    if not mp3:
        die(f"no song take {d}/{take}.mp3: save the chosen Suno take there")
    stem, words = d / f"{take}.vocals.wav", d / f"{take}.words.json"
    if not stem.is_file() or not words.is_file():
        die(f"run  transcribe --vocals {mp3}  first (transcribe skill): it writes {stem.name} (the voice alone, for "
            f"timing only) and {words.name}")
    return mp3, stem, words


def load_words(path):
    w = json.loads(path.read_text())
    w = w["words"] if isinstance(w, dict) else w
    out = []
    for x in w:
        raw = x["word"]
        parts = [norm(p) for p in re.split(r"[-\u2013\u2014\s]+", raw) if norm(p)]
        for p in parts:
            out.append((p, float(x["start"]), float(x["end"]), raw))
    return out


def envelope(stem):
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(stem), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    x = x[:len(x) // 160 * 160].reshape(-1, 160)  # 10 ms frames
    return 20 * np.log10(np.sqrt((x ** 2).mean(1)) + 1e-9)


def onset(env, t):
    """Where the voice rises above QUIET near word time t (ASR word starts run 0.2-0.4 s early or late)."""
    # widen forward window when silence precedes t (e.g. first vocal entry after intro)
    pre_quiet = int(t * 100) > 10 and all(env[k] < QUIET for k in range(max(0, int(t * 100) - 10), int(t * 100)))
    fwd = 0.65 if pre_quiet else 0.40
    i0, i1 = max(int((t - 0.35) * 100), 1), min(int((t + fwd) * 100), len(env) - 1)
    ups = [i for i in range(i0, i1) if env[i - 1] < QUIET <= env[i]]
    # a rise well before the word is more likely the previous word's tail
    if ups:
        return min(ups, key=lambda i: abs(i / 100 - t) + (0.25 if i / 100 < t - 0.1 else 0)) / 100, False
    return t, True


def quiet_after(env, t):
    i = int(t * 100)
    while i < len(env) and env[i] >= QUIET:
        i += 1
    return i / 100


PLAN_ROW = re.compile(r"^\|\s*([A-Za-z]?\d+[a-z]?)\s*\|\s*([\d.]+)\s*[–-]\s*([\d.]+)\s*s\s*\|([^|]*)\|")


def plan_rows(video, rx):
    rows = []
    for l in (video / "PLAN.md").read_text().splitlines():
        m = PLAN_ROW.match(l)
        if m and re.fullmatch(rx, m[1]):
            rows.append((m[1], float(m[2]), float(m[3]), m[4].strip()))
    if not rows:
        die(f"no PLAN.md rows match {rx!r} (rows look like | 1a | 12.6 – 14.4 s | lyric | what we show |)")
    return rows


NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                   "fifteen sixteen seventeen eighteen nineteen".split())}
NUM.update({w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)})


def numbers(toks, src=False):
    """'thirty five hundred' -> '3500', so sung number words match the digits speech-to-text writes.
    With src=True also returns, for each output token, the index of the input token it starts at."""
    out, at, val, cur, start = [], [], 0, 0, None
    for i, t in enumerate(toks + [""]):
        if t in NUM:
            cur, start = cur + NUM[t], i if start is None else start
        elif t in ("hundred", "thousand") and start is not None:
            val, cur = (val, cur * 100) if t == "hundred" else (val + cur * 1000, 0)
        else:
            if start is not None:
                out.append(str(val + cur)), at.append(start)
                val, cur, start = 0, 0, None
            if t:
                out.append(t), at.append(i)
    return (out, at) if src else out


def lyric_tokens(text):
    text = re.sub(r"\(.*?\)|\[.*?\]|\{.*?\}", "", text).replace("—", " ").replace("-", " ")
    return numbers([norm(t) for t in text.split() if norm(t)])


def row_tokens(rows, first):
    toks, owner = [], []
    for n, (shot, _, _, lyr) in enumerate(rows):
        rt = numbers([norm(x) for x in first[shot].split(",") if norm(x)]) if shot in first else lyric_tokens(lyr)
        toks += rt
        owner += [n] * len(rt)
    return toks, owner


def cmd_onsets(args):
    video = Path(args.video).expanduser().resolve()
    _, stem, wpath = take_files(video, args.take)
    W, env = load_words(wpath), envelope(stem)
    sung, at = numbers([w[0] for w in W], src=True)
    first = dict(kv.split("=", 1) for kv in args.first)
    pins = {k: float(v) for k, v in (kv.split("=", 1) for kv in args.pin)}
    rx = "|".join(re.escape(x) for x in args.rows.split(",")) if re.fullmatch(r"[A-Za-z]?\d+[a-z]?(,[A-Za-z]?\d+[a-z]?)*", args.rows) else args.rows
    rows = plan_rows(video, rx)
    every = plan_rows(video, r"[A-Za-z]?\d+[a-z]?")
    toks, owner = row_tokens(rows, first)
    m = align(toks, sung)
    out, last_end, prev_j, misses, fallbacks, unsure = [], 0.0, -1, [], 0, 0
    for n, (shot, a, b, lyr) in enumerate(rows):
        ks = [k for k in range(len(toks)) if owner[k] == n]
        hit = [k for k in ks if k in m]
        if shot in pins:
            out.append((shot, a, pins[shot], "(pinned)"))
            if hit:
                prev_j, last_end = m[hit[-1]], W[at[m[hit[-1]]]][2]
            continue
        if n == 0 and a <= 0.05 and every and every[0][0] == shot:  # the picture starts with the song, not the voice
            out.append((shot, a, 0.0, "(first shot: kept at 0 s)"))
            if hit:
                prev_j, last_end = m[hit[-1]], W[at[m[hit[-1]]]][2]
            continue
        if not ks:  # instrumental row: starts where the singing before it stops; a second one keeps its planned gap
            prev = out[-1] if out else None
            t0 = prev[2] + (a - prev[1]) if prev and prev[3] in ("(after the line)", "(pinned)") else quiet_after(env, last_end)
            out.append((shot, a, t0, "(after the line)"))
            continue
        if not hit:
            misses.append(shot)
            out.append((shot, a, a, "NOT FOUND (kept the plan time; give --first SHOT=word,word or --pin)"))
            continue
        f = hit[0]
        lead = f - ks[0]  # the row's first lyric words that speech-to-text never wrote down
        j = min(max(m[f] - lead, prev_j + 1), m[f])  # step back over unmatched sung words, never into the row before
        t_word = W[at[j]][1]
        missing = lead - (m[f] - j)
        if missing > 0:  # ~0.3 s a word back into the pause, never before the previous line ended
            t_word = max(t_word - 0.3 * missing, last_end + 0.05)
        t_on, fell_back = onset(env, t_word)
        fallbacks += fell_back
        note = W[at[j]][3] + (" [asr]" if fell_back else "")
        weak = len(hit) == 1 and (len(ks) > 1 or toks[f] in STOP)
        if lead:
            note += f" [first {lead} word(s) unheard]"
        if weak:
            note += f" [only '{toks[f]}' matched: check]"
        if abs(t_on - a) > 2.5 or (abs(t_on - a) > 1.0 and (weak or lead)):
            note += f" [moved {t_on - a:+.1f}s: check]"
            unsure += 1
        out.append((shot, a, t_on, note))
        prev_j, last_end = m[hit[-1]], W[at[m[hit[-1]]]][2]
    print(f"{'shot':6} {'plan':>7} {'sung':>7} {'moved':>6}  first word")
    for shot, a, t, w in out:
        print(f"{shot:6} {a:7.2f} {t:7.2f} {t - a:+6.2f}  {w}")
    if fallbacks:
        print(f"note: {fallbacks} shot(s) marked [asr] had no quiet dip before the word (legato) and kept raw ASR time")
    if unsure:
        print(f"note: {unsure} shot(s) marked check: listen there; fix with --first SHOT=word,word or --pin SHOT=seconds")
    starts = [max(0.0, round(t * FPS - LEAD) / FPS) if t > 0 else 0.0 for _, _, t, _ in out]
    bad = [(out[n][0], out[n + 1][0]) for n in range(len(starts) - 1) if starts[n + 1] <= starts[n]]
    if bad:
        die(f"shots out of order after snapping: {bad}; pin one with --pin SHOT=seconds or --first SHOT=word,word")
    if misses:
        print(f"not found: {', '.join(misses)}")
    if not args.write:
        print("dry run: --write puts these into PLAN.md's Time column")
        return
    ends = starts[1:] + [rows[-1][2]]
    new = {shot: (s, e) for (shot, *_), s, e in zip(out, starts, ends)}
    plan = video / "PLAN.md"
    shutil.copy(plan, plan.with_suffix(".md.bak"))
    lines = []
    for l in plan.read_text().splitlines():
        m2 = PLAN_ROW.match(l)
        if m2 and m2[1] in new:
            s, e = new[m2[1]]
            l = re.sub(r"[\d.]+\s*[–-]\s*[\d.]+\s*s", f"{s:.2f} – {e:.2f} s", l, count=1)
        lines.append(l)
    plan.write_text("\n".join(lines) + "\n")
    print(f"wrote {len(new)} times into PLAN.md (old copy PLAN.md.bak); re-print PLAN.pdf with plan.py pdf")


def cmd_check(args):
    video = Path(args.video).expanduser().resolve()
    _, stem, wpath = take_files(video, args.take)
    W = load_words(wpath)
    song_dir = video / "song"
    lyr = Path(args.lyrics) if args.lyrics else next((p for p in [song_dir / f"lyrics-{args.take}.txt", song_dir / f"lyrics-{args.take}.md",
                                                                   song_dir / "lyrics.txt", song_dir / "lyrics.md"] if p.is_file()), None)
    if not lyr or not lyr.is_file():
        die(f"give the lyric sheet Suno sang from: --lyrics song/lyrics-{args.take}.txt")
    lines = lead_lines(lyr.read_text())
    # Hook 2/3 lyric files often hold only the replacement opening lines: splice onto hook-1's body if --body or hook-1 exists
    body_path = Path(args.body) if getattr(args, "body", None) else next(
        (p for p in [song_dir / "lyrics-hook-1.txt", song_dir / "lyrics-hook-1.md"] if p.is_file()), None) if args.take != "hook-1" and len(lines) <= 6 else None
    if body_path and body_path.is_file() and body_path.resolve() != lyr.resolve():
        body_lines = lead_lines(body_path.read_text())
        if len(body_lines) > len(lines):
            print(f"note: spliced {len(body_lines) - len(lines)} body lines from {body_path.name} after {lyr.name}")
            lines = lines + body_lines[len(lines):]
    toks, owner = [], []
    for n, l in enumerate(lines):
        for t in lyric_tokens(l):
            toks.append(t), owner.append(n)
    sung, at = numbers([w[0] for w in W], src=True)
    m = align(toks, sung)
    used = set(m.values())
    env = None
    problems = notes = 0
    for n, l in enumerate(lines):
        ks = [k for k in range(len(toks)) if owner[k] == n]
        hit = [k for k in ks if k in m]
        frac = len(hit) / len(ks) if ks else 1
        # where this line should be: between the last heard word before it and the first heard word after it
        before = max((m[k] for k in m if k < (ks[0] if ks else 0)), default=-1)
        after = m[hit[0]] if hit and hit[0] != ks[0] else min((m[k] for k in m if ks and k > ks[-1]), default=len(sung))
        t0 = W[at[before]][2] if before >= 0 else 0.0
        t1 = W[at[after]][1] if after < len(sung) else W[-1][2]
        if frac < 0.5:
            env = envelope(stem) if env is None else env
            win = env[int(t0 * 100):int(t1 * 100)]
            voiced = float((win > QUIET + 12).mean()) if len(win) else 0.0
            if t1 - t0 >= 0.8 and voiced >= 0.5:
                print(f"UNHEARD  line {n + 1} ({len(hit)}/{len(ks)} words): the voice is there at {t0:.1f}-{t1:.1f} s but "
                      f"speech-to-text wrote little; probably sung, listen: {l}")
            else:
                print(f"DROPPED  line {n + 1} (no voice between {t0:.1f} and {t1:.1f} s): {l}")
            problems += 1
            continue
        lost = [toks[k] for k in ks if k not in m and toks[k] not in STOP]
        if hit:
            j0, j1 = m[hit[0]], m[hit[-1]]
            heard_instead = [sung[j] for j in range(j0, j1 + 1) if j not in used and sung[j] not in STOP]
        else:
            heard_instead = []
        if frac < 0.8:
            print(f"PARTLY   line {n + 1} ({len(hit)}/{len(ks)} words heard at {t0:.1f} s): {l}")
            problems += 1
        if lost and frac >= 0.5:
            print(f"WORDS    line {n + 1} at {W[at[m[hit[0]]]][1]:.1f} s: not heard {' '.join(lost)!r}"
                  + (f", heard instead {' '.join(heard_instead)!r}" if heard_instead else ""))
            notes += 1
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, toks, sung, autojunk=False).get_opcodes():
        if tag == "insert" and j2 - j1 >= 3 and not any(j in used for j in range(j1, j2)):
            print(f"EXTRA    sung but not in the lyrics at {W[at[j1]][1]:.1f} s: {' '.join(w[3] for w in W[at[j1]:at[j2 - 1] + 1])}")
    print(f"{len(lines)} lines, {problems} to check by ear" + ("" if problems else ": every line was sung")
          + (f", {notes} with single words to listen to (a brand or claim word heard wrong often means Suno said it wrong)" if notes else "")
          + ". Speech-to-text mishears sung words; listen before regenerating, fix one phrase with Suno's edit.")


MAP_PROMPT = """Listen to the song file {name} in this folder from start to end and write a music map for a video editor
who will cut a story video to it. Use seconds with one decimal. Markdown only, these sections:
1. Sections: intro / verse / pre-chorus / chorus / bridge / outro with start-end times.
2. Instrumental gaps: every stretch of 1.0 s or more with no lead vocal, with start-end and what the music does.
3. Energy: where the music drops out, stops, builds, hits a big downbeat, and the single biggest moment (climax).
4. Lead vocal line starts: the time each sung line begins and its first three words.
Do not guess: if unsure about a time, say so."""


def cmd_map(args):
    video = Path(args.video).expanduser().resolve()
    d = video / "song" / "takes"
    mp3 = next((d / f"{args.take}{e}" for e in (".mp3", ".wav", ".m4a") if (d / f"{args.take}{e}").is_file()), None)
    if not mp3:
        die(f"no {d}/{args.take}.mp3")
    agy = shutil.which("agy")
    if not agy:
        die("agy (Antigravity CLI) is not installed; the music map is optional, plan from onsets alone")
    with tempfile.TemporaryDirectory(prefix="music-map-") as tmp:
        shutil.copy(mp3, Path(tmp) / mp3.name)  # agy sees only the song, nothing else of the project
        r = subprocess.run([agy, "-p", MAP_PROMPT.format(name=mp3.name), "--model", args.model,
                            "--dangerously-skip-permissions", "--output-format", "text"],
                           cwd=tmp, capture_output=True, text=True, timeout=1800)
    if r.returncode or not r.stdout.strip():
        die(f"agy failed: {r.stderr[-800:]}")
    out = video / "song" / f"music-map-{args.take}.md"
    out.write_text(f"# Music map of {mp3.name} (Gemini via agy; times are approximate, cuts come from song.py onsets)\n\n{r.stdout.strip()}\n")
    print(f"wrote {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("lyrics")
    p.add_argument("lyrics")
    p.add_argument("--video")
    p.add_argument("--target", type=float, metavar="SECONDS", help="the brief's runtime, to compare the song length with")
    p.set_defaults(fn=cmd_lyrics)
    p = sub.add_parser("slice")
    p.add_argument("video")
    p.add_argument("lines", nargs="*", help="lyric line numbers or ranges, e.g. 1-2 7 15-16")
    p.add_argument("--all", action="store_true", help="slice the whole song into gapless batches of up to 10 s")
    p.set_defaults(fn=cmd_slice)
    p = sub.add_parser("onsets")
    p.add_argument("video")
    p.add_argument("--take", default="hook-1")
    p.add_argument("--rows", default=r"\d+[a-z]?", help="shot ids to time: a list (1a,1b,2a) or a regex (hook-2 openers: 'B\\d[a-z]'; scene 1 only: '1[a-z]')")
    p.add_argument("--first", nargs="*", default=[], metavar="SHOT=word,word", help="the first sung words when the take differs from PLAN.md")
    p.add_argument("--pin", nargs="*", default=[], metavar="SHOT=seconds", help="keep a hand-placed start (song time)")
    p.add_argument("--write", action="store_true")
    p.set_defaults(fn=cmd_onsets)
    p = sub.add_parser("check")
    p.add_argument("video")
    p.add_argument("--take", default="hook-1")
    p.add_argument("--lyrics")
    p.add_argument("--body", help="full hook-1 lyric file to splice after a partial hook-2/3 opening lyric file")
    p.set_defaults(fn=cmd_check)
    p = sub.add_parser("map")
    p.add_argument("video")
    p.add_argument("--take", default="hook-1")
    p.add_argument("--model", default="gemini-4-neon-high")
    p.set_defaults(fn=cmd_map)
    args = ap.parse_args()
    if args.cmd == "slice" and not args.all and not args.lines:
        ap.error("name the lines to slice, or pass --all")
    args.fn(args)


if __name__ == "__main__":
    main()
