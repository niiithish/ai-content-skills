#!/usr/bin/env python3
"""One tool for a Flow video project (any style): batches, review sheets, picks, rough cut, handoff.

Run from anywhere; it works on the video folder that contains this scripts/ folder.

  make.py status                       every shot: newest still, clip, final
  make.py stills [shots] [--dry-run]   generate stills in scenes/stills-batch.json (jobs whose
                                       ingredient is an unmade still wait for it)
  make.py clips  [shots] [--draft] [--into DIR] [--dry-run]
                                       direct 1080p clips by default (native 720p + 1080p upsample);
                                       pass --draft for opt-in 360p drafts
  make.py finals [shots] [--into DIR] [--no-draft] [--dry-run]
                                       alias for direct 1080p finals (works with or without 360p drafts)
  make.py sheet PROMPT [--ref IMG ...] [--seed N] [--dry-run]
                                       one reference sheet from assets/characters/, environments/ or
                                       props/<name>/prompts/<name>-vK.md, saved as <name>/<name>-vK.jpg
  make.py pick 1a 2 [--clip]           keep take 2 as the shot's version
  make.py lastframe 8a 8b              chained clip: scene-8b-vK.jpg from the end of clip 8a's 1080p final
  make.py reuse 4 /path/clip.mp4       an approved still or clip from another video becomes shot 4's next version
  make.py crop 20 [--side left|right|center|top|bottom] [--zoom 1.8] [--box x,y,w,h] [--out PATH]
                                       9:16 crop of an approved still for master-anchor close-ups (extra=[...])
  make.py review stills|pairs|compare|clips|finals [shots]
                                       contact sheets in review/ (pairs = consecutive [Shot N-1 | Shot N] for continuity)
  make.py animatic [--trim S] [--lead S]
                                       edit/animatic.mp4: every shot held for its PLAN.md slot (clips
                                       where they exist, from --lead s in, stills elsewhere) over the song
                                       take or voiceover/recording.*, both from --trim s
  make.py speech [shots]               talking/singing clips: transcribe each newest clip, compare with
                                       the quoted line in its prompt, report dropped/repeated words and
                                       the in-point where the line starts
  make.py handoff                      edit/clips/01-....mp4 in story order for the editor
  make.py sync                         refresh scenes/all and clips/all

Shots are ids like 3 (a scene with one shot), 1a or 10b. Story order is the job order in scenes/stills-batch.json.

One take per shot is the default. Only when the user asks for more takes, a job carries "variants": 2-4.
Each variant is a take with its own seed, saved in the
shot's takes/ folder (scene-4/takes/scene-4-v1-take1.jpg, -take2, ...) until `pick` copies one
up to scene-4-v1.jpg. Letters in a name only ever mean a shot (4a, 4b), never a take. Jobs whose
output already exists are skipped, so any command can be rerun after an interruption.

Every run file, flow state file and log lives in .flow/; scenes/ and clips/ hold only the manifests,
the shot folders and all/. Never write manifests of your own (one per retry round, redo lists): add or
replace the job in scenes/stills-batch.json or clips/clips-batch.json and name the shots on the command.

Settings come from ../project.conf (CONCURRENCY, RPM). Accounts are flow's job: it sends stills and
360p drafts only to free accounts (QUOTA when none has credits), and finals (720p + 1080p upsample) only to paid ones.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

VIDEO = Path(__file__).resolve().parent.parent
KINDS = {
    "stills": {"folder": "scenes", "stem": "scene", "manifest": "stills-batch.json", "ext": ".jpg"},
    "clips": {"folder": "clips", "stem": "clip", "manifest": "clips-batch.json", "ext": ".mp4"},
}
MAX_TAKES = 4
BASE_SEED = 12345
JOB_ID = re.compile(r"^(scene|clip)-((0|[1-9]\d*)([a-z]?))-v([1-9]\d*)$")  # scene-3-v1 (one-shot scene) or scene-3a-v1
FONTS = [
    "/usr/share/fonts/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
]
FONT = next((f for f in FONTS if Path(f).is_file()), None)


def die(msg):
    sys.exit(f"error: {msg}")


def conf():
    c = {"CONCURRENCY": "10", "RPM": "12"}
    p = VIDEO / "project.conf"
    if p.is_file():
        for line in p.read_text().splitlines():
            line = line.split("#", 1)[0].strip()
            if "=" in line:
                k, v = line.split("=", 1)
                c[k.strip()] = v.strip().strip("\"'")
    return c


# ---------- manifests ----------

def manifest_path(kind):
    return VIDEO / KINDS[kind]["folder"] / KINDS[kind]["manifest"]


def load_jobs(kind):
    path = manifest_path(kind)
    if not path.is_file():
        return []
    data = json.loads(path.read_text())
    jobs = data["jobs"] if isinstance(data, dict) else data
    stem = KINDS[kind]["stem"]
    for j in jobs:
        m = JOB_ID.match(j.get("id", ""))
        if not m or m[1] != stem:
            die(f"{path.name}: job id {j.get('id')!r} must look like {stem}-3-v1 (a one-shot scene) or {stem}-1a-v1 (scene number, shot letter, version)")
        for key in ("prompt_file", "output"):
            j[key] = str((path.parent / j[key]).resolve())
        if Path(j["output"]).name != j["id"] + KINDS[kind]["ext"]:
            die(f"{path.name}: job {j['id']} must write {j['id']}{KINDS[kind]['ext']}, not {Path(j['output']).name}")
        j["ingredient"] = [str((path.parent / p).resolve()) for p in j.get("ingredient", [])]
        # flow's own default is landscape: a still or clip job that forgets "aspect" must still come out vertical
        j.setdefault("aspect", "9:16")
        folder = VIDEO / KINDS[kind]["folder"] / f"{stem}-{m[3]}" / (f"{stem}-{m[2]}" if m[4] else "")
        if Path(j["output"]).parent != folder:
            die(f"{path.name}: job {j['id']} must write into {folder.relative_to(VIDEO)}/")
    scenes = {}
    for j in jobs:
        m = JOB_ID.match(j["id"])
        scenes.setdefault(m[3], set()).add(m[4])
    mixed = sorted((n for n, letters in scenes.items() if "" in letters and len(letters) > 1), key=int)
    if mixed:
        die(f"{path.name}: scene {', '.join(mixed)} has both a one-shot id ({stem}-N-v1) and lettered shots: "
            f"once a scene has two shots, rename its first shot to {stem}-Na (folder {stem}-N/{stem}-Na/)")
    return jobs


def shot(job):
    return JOB_ID.match(re.sub(r"-take\d$", "", job["id"]))[2]  # take jobs end in -take1, -take2, ...


def version(job):
    return int(JOB_ID.match(job["id"])[5])


def select(jobs, shots):
    if not shots:
        return jobs
    want = [s.lower() for s in shots]
    unknown = set(want) - {shot(j) for j in jobs}
    if unknown:
        die("no job for: " + ", ".join(sorted(unknown)))
    return [j for j in jobs if shot(j) in want]


def story_order():
    """Shot ids in story order: stills manifest first, then any clip-only shots."""
    order = []
    for kind in ("stills", "clips"):
        for j in load_jobs(kind):
            if shot(j) not in order:
                order.append(shot(j))
    return order


def variant_paths(out):
    return [out.parent / "takes" / f"{out.stem}-take{i}{out.suffix}" for i in range(1, MAX_TAKES + 1)]


def take_no(path):
    return path.stem.rsplit("-take", 1)[1]


def expand(jobs):
    """One flow job per variant; a shot that was already picked is not regenerated."""
    run = []
    for j in jobs:
        j = dict(j)
        n = int(j.pop("variants", 1))
        out = Path(j["output"])
        if n <= 1 or out.is_file():
            run.append(j)
            continue
        base = int(j.get("seed", BASE_SEED))
        for i, path in enumerate(variant_paths(out)[:n]):
            path.parent.mkdir(exist_ok=True)
            run.append({**j, "id": f"{j['id']}-take{i + 1}", "output": str(path), "seed": base + 1000 * i})
    return run


def job_inputs(j):
    return [j["prompt_file"], *j.get("ingredient", []), *[j[k] for k in ("start_frame", "end_frame") if k in j]]


def check_inputs(jobs, dry=False):
    missing = sorted({p for j in jobs for p in job_inputs(j) if not Path(p).is_file()})
    if missing:
        if dry:
            print("note: missing files (would fail a real run):\n  " + "\n  ".join(missing))
        else:
            die("missing files:\n  " + "\n  ".join(missing))


def split_ready(run):
    """Drop jobs whose output exists (flow rejects a batch that feeds one job's output into another,
    even a finished one) and hold back jobs whose ingredient or start/end frame is not made yet."""
    made_by = {j["output"]: j["id"] for kind in KINDS for j in load_jobs(kind)}
    todo = [j for j in run if not Path(j["output"]).is_file()]
    ready, waiting = [], {}
    for j in todo:
        refs = j.get("ingredient", []) + [j[k] for k in ("start_frame", "end_frame") if k in j]
        deps = sorted({made_by[p] for p in refs if p in made_by and not Path(p).is_file()})
        if deps:
            waiting[shot(j)] = deps
        else:
            ready.append(j)
    return ready, waiting


def run_batch(jobs, name, dry):
    """flow keeps its state (<run>.flow-batch.json) next to the run file, so both live in .flow/."""
    c = conf()
    state = VIDEO / ".flow"
    logs = state / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    run_file = state / f"{name}.json"
    run_file.write_text(json.dumps({"jobs": jobs}, indent=2))
    log = logs / f"{name}-{datetime.now():%Y%m%d-%H%M%S}.log"
    print(f"{len(jobs)} jobs · log {log}")
    cmd = ["flow", "batch", str(run_file), "--concurrency", c["CONCURRENCY"], "--rpm", c["RPM"], "--continue-on-error"]
    if dry:
        cmd.append("--dry-run")
    failed = {}
    with open(log, "w") as fh:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        for raw in proc.stdout:
            line = f"[{datetime.now():%H:%M:%S}] {raw.rstrip()}"
            print(line, flush=True)
            fh.write(line + "\n")
            if '"failedJobs"' in raw:
                try:
                    for f in json.loads(raw)["failedJobs"]:
                        failed[f["id"]] = f"{f.get('code', 'FAILED')}: {f.get('error', '')} {f.get('hint', '')}".strip()
                except (ValueError, KeyError):
                    pass
    proc.wait()
    return failed


def report(paths):
    print("\nOn disk:")
    for p in paths:
        print(("  ok      " if Path(p).is_file() else "  MISSING ") + str(Path(p).relative_to(VIDEO)))


# ---------- all/ folders ----------

def sync(quiet=False):
    for kind, k in KINDS.items():
        root = VIDEO / k["folder"]
        if not manifest_path(kind).is_file():
            continue
        name = re.compile(rf"^{k['stem']}-(\d+[a-z]?)-v(\d+)(-1080p)?\{k['ext']}$")
        wanted = {shot(j) for j in load_jobs(kind)}
        all_dir = root / "all"
        all_dir.mkdir(exist_ok=True)
        latest = {}
        paths = [p for pattern in ("*/", "*/*/") for p in root.glob(f"{k['stem']}-{pattern}*")]  # scene-3/ and scene-1/scene-1a/
        paths += [p for pattern in ("*/", "*/*/") for p in root.glob(f"{k['stem']}-{pattern}final/*-1080p.mp4")]
        for p in paths:
            m = name.match(p.name)
            if not m or m[1] not in wanted:
                continue
            v = int(m[2])
            if m[1] not in latest or v > latest[m[1]][0]:
                latest[m[1]] = (v, [p])
            elif v == latest[m[1]][0]:
                latest[m[1]][1].append(p)
        keep = set()
        for _, files in latest.values():
            finals = [p for p in files if p.name.endswith("-1080p.mp4")]
            for p in finals or files:  # once a final exists, all/ holds only the final
                dest = all_dir / p.name
                keep.add(dest.name)
                rel = os.path.relpath(p, dest.parent)
                if dest.is_symlink() and os.readlink(dest) == rel and dest.exists():
                    continue
                if dest.exists() or dest.is_symlink():
                    dest.unlink()
                try:
                    os.symlink(rel, dest)
                except OSError:
                    shutil.copy2(p, dest)
                quiet or print(f"added   {k['folder']}/all/{dest.name}")
        for old in all_dir.iterdir():
            if name.match(old.name) and old.name not in keep:
                old.unlink()
                quiet or print(f"removed {k['folder']}/all/{old.name}")
        quiet or print(f"{k['folder']}/all: {len(latest)} shots")


def newest_in_all(kind, s):
    k = KINDS[kind]
    pat = re.compile(rf"^{k['stem']}-{s}-v(\d+)(-1080p)?\{k['ext']}$")
    files = sorted((f for f in (VIDEO / k["folder"] / "all").glob(f"{k['stem']}-{s}-v*") if pat.match(f.name)),
                   key=lambda f: int(pat.match(f.name)[1]))
    finals = [f for f in files if f.name.endswith("-1080p.mp4")]
    return (finals or files or [None])[-1]


# ---------- commands ----------

def cmd_generate(kind, args):
    jobs = select(load_jobs(kind), args.shots)
    if not jobs:
        die(f"{manifest_path(kind).relative_to(VIDEO)} has no jobs")
    run = expand(jobs)
    ready, waiting = split_ready(run)
    check_inputs(ready, args.dry_run)
    failed = {}
    if ready:
        failed = run_batch(ready, kind, args.dry_run)
        args.dry_run or report([j["output"] for j in ready])
    else:
        print("nothing to generate: every output exists or waits on another shot")
    for s, deps in waiting.items():
        print(f"{s} waits for {', '.join(deps)}: make (and pick) that first, then rerun")
    pending = [shot(j) for j in jobs if not Path(j["output"]).is_file() and any(p.is_file() for p in variant_paths(Path(j["output"])))]
    if pending:
        print(f"\nVariants waiting for a pick: {', '.join(pending)}  (make.py review {kind}, then make.py pick SHOT TAKE)")
    if not args.dry_run:
        not_made(kind, [j["id"] for j in ready], waiting, failed, pending)
    sync()


def not_made(kind, ran, waiting, failed, pending):
    """Every job in the manifest without an output, and why, so no shot is left out silently."""
    rows = []
    for j in load_jobs(kind):
        if Path(j["output"]).is_file():
            continue
        s = shot(j)
        errs = [e for i, e in failed.items() if i == j["id"] or i.startswith(j["id"] + "-take")]
        if errs:
            why = "FAILED " + errs[0]
        elif s in pending:
            why = "takes made, waiting for a pick"
        elif s in waiting:
            why = f"not run: waits for {', '.join(waiting[s])}"
        elif any(i == j["id"] or i.startswith(j["id"] + "-take") for i in ran):
            why = "FAILED: no output (see the log)"
        else:
            missing = [p for p in job_inputs(j) if not Path(p).is_file()]
            why = f"not run: missing {', '.join(Path(p).name for p in missing)}" if missing else "not run: not named in this command"
        rows.append((s, why))
    if rows:
        print(f"\nNot made ({len(rows)} of {len(load_jobs(kind))} {kind}):")
        for s, why in rows:
            print(f"  {s:<6} {why}")
    else:
        print(f"\nAll {kind} in the manifest are made.")


def cmd_finals(args):
    finals = []
    jobs = select(load_jobs("clips"), args.shots)
    if not jobs:
        die("clips/clips-batch.json has no jobs")
    reused = [shot(j) for j in jobs if "reused_from" in j]
    if reused:
        print(f"reused, no final made: {', '.join(reused)} (make.py reuse copied the source's 1080p when it had one)")
    jobs = [j for j in jobs if "reused_from" not in j]
    if getattr(args, "require_draft", False):
        no_draft = [j["id"] for j in jobs if not Path(j["output"]).is_file()]
        if no_draft:
            die(f"no approved draft for {', '.join(no_draft)}: make or pick it, or omit --require-draft for direct 1080p")
    for j in jobs:
        draft = Path(j["output"])
        finals.append({
            "id": j["id"] + "-final", "kind": "video", "prompt_file": j["prompt_file"],
            "aspect": j.get("aspect", "9:16"), "duration": j.get("duration", 4),
            "resolution": "720p", "upsample": "1080p",
            "timeout": 1500,  # upsample jobs only go to paid accounts; flow picks one
            "output": str(draft.parent / "final" / draft.name),
            **({"ingredient": j["ingredient"]} if "start_frame" not in j and "ingredient" in j else {}),
            **({"seed": j["seed"]} if "seed" in j else {}),
            **{k: j[k] for k in ("start_frame", "end_frame") if k in j},
        })
    hd = [Path(f["output"]).with_name(Path(f["output"]).stem + "-1080p.mp4") for f in finals]
    finals = [f for f, h in zip(finals, hd) if not (Path(f["output"]).is_file() and h.is_file())]
    check_inputs(finals, args.dry_run)
    print(f"{len(finals)} 1080p clips to make, {len(hd) - len(finals)} already there")
    finals and run_batch(finals, "finals", args.dry_run)
    args.dry_run or report(hd)
    sync()
    into = getattr(args, "into", None)
    if into and not args.dry_run:
        dest = VIDEO / "clips" / into
        dest.mkdir(parents=True, exist_ok=True)
        for p in hd:
            if p.is_file():
                shutil.copy2(p, dest / p.name)
                print(f"copied  {p.name} -> clips/{into}/")
    print("\nRun `make.py review finals` to visually QA every 1080p clip before showing the user.")


def cmd_sheet(args):
    """One 16:9 sheet straight through `flow image`: no manifest, nothing written outside the asset folder."""
    prompt = Path(args.prompt).resolve()
    if not prompt.is_file():
        die(f"no prompt file {args.prompt}")
    if prompt.parent.name != "prompts" or prompt.suffix != ".md":
        die("a sheet prompt lives at <client>/assets/characters|environments|props/<name>/prompts/<name>-vK.md")
    out = prompt.parent.parent / f"{prompt.stem}.jpg"
    if out.is_file():
        die(f"{out} exists: write the next version's prompt instead of overwriting")
    refs = [Path(r).resolve() for r in args.ref]
    missing = [str(r) for r in refs if not r.is_file()]
    if missing:
        die("missing files:\n  " + "\n  ".join(missing))
    cmd = ["flow", "image", "--prompt-file", str(prompt), "--aspect", "16:9", "-o", str(out)]
    for r in refs:
        cmd += ["--ingredient", str(r)]
    if args.seed is not None:
        cmd += ["--seed", str(args.seed)]
    if args.dry_run:
        cmd.append("--dry-run")
    code = subprocess.run(cmd).returncode
    if code:
        sys.exit(code)
    args.dry_run or print(f"\n{out}")


def cmd_pick(args):
    kind = "clips" if args.clip else "stills"
    jobs = [j for j in load_jobs(kind) if shot(j) == args.shot.lower()]
    if not jobs:
        die(f"no {kind} job for {args.shot}")
    out = Path(jobs[-1]["output"])
    src = variant_paths(out)[args.take - 1]
    if not src.is_file():
        die(f"no take {src.relative_to(VIDEO)}")
    shutil.copy2(src, out)
    print(f"{src.name} -> {out.name}")
    sync()


def cmd_lastframe(args):
    """The opening still of a chained clip: a frame 0.5 s before the end of the previous clip's 1080p final."""
    src_shot, dest_shot = args.from_shot.lower(), args.to_shot.lower()
    jobs = [j for j in load_jobs("clips") if shot(j) == src_shot]
    if not jobs:
        die(f"no clip job for {src_shot}")
    draft = Path(jobs[-1]["output"])
    final = draft.parent / "final" / f"{draft.stem}-1080p.mp4"
    if not final.is_file():
        die(f"no {final.relative_to(VIDEO)}: approve {draft.name}, then run `make.py finals {src_shot}`. "
            "A 360p frame is too soft, and a redrawn one drifts.")
    m = re.match(r"^(\d+)([a-z]?)$", dest_shot)
    if not m:
        die(f"{dest_shot} is not a shot id like 3 or 8b")
    folder = VIDEO / "scenes" / f"scene-{m[1]}" / (f"scene-{dest_shot}" if m[2] else "")
    taken = [int(n) for n in re.findall(rf"scene-{dest_shot}-v(\d+)\.", " ".join(p.name for p in folder.glob("**/*")))]
    v = max(taken, default=0) + 1
    out = folder / f"scene-{dest_shot}-v{v}.jpg"
    t = max(ffprobe_duration(final) - 0.5, 0)
    (folder / "prompts").mkdir(parents=True, exist_ok=True)
    frame(final, t, out)
    (folder / "prompts" / f"{out.stem}.md").write_text(
        f"# {out.stem}: not generated\n\nFrame {t:.2f} s (0.5 s before the end) of "
        f"{final.relative_to(VIDEO)}, the opening frame of the chained clip {dest_shot}.\n")
    print(f"{out.relative_to(VIDEO)}  (frame {t:.2f} s of {final.name})")
    print(f"Use it as @image1 of clip {dest_shot}'s job.")


def shot_folder(kind, s):
    m = re.match(r"^(\d+)([a-z]?)$", s)
    if not m:
        die(f"{s} is not a shot id like 3 or 8b")
    k = KINDS[kind]
    return VIDEO / k["folder"] / f"{k['stem']}-{m[1]}" / (f"{k['stem']}-{s}" if m[2] else "")


def next_version(kind, s):
    k = KINDS[kind]
    folder = shot_folder(kind, s)
    taken = [int(n) for n in re.findall(rf"{k['stem']}-{s}-v(\d+)\b", " ".join(p.name for p in folder.glob("**/*")))]
    taken += [version(j) for j in load_jobs(kind) if shot(j) == s]
    return max(taken, default=0) + 1


def video_height(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=height",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    try:
        return int(r.stdout.strip().split(",")[0])
    except ValueError:
        return 0


def cmd_reuse(args):
    """An approved still or clip from another video becomes this shot's next version, with a manifest job
    so status, sync, animatic and handoff see it. A clip of 1080p or more also counts as its final."""
    src = Path(args.src).resolve()
    if not src.is_file():
        die(f"no file {args.src}")
    kind = "clips" if src.suffix.lower() in (".mp4", ".mov", ".m4v") else "stills"
    k, s = KINDS[kind], args.shot.lower()
    folder = shot_folder(kind, s)
    v = next_version(kind, s)
    name = f"{k['stem']}-{s}-v{v}"
    out = folder / f"{name}{k['ext']}"
    (folder / "prompts").mkdir(parents=True, exist_ok=True)
    if kind == "stills" and src.suffix.lower() not in (".jpg", ".jpeg"):
        subprocess.run(["magick", str(src), "-quality", "92", str(out)], check=True)
    elif kind == "clips" and src.suffix.lower() != ".mp4":
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-c", "copy", str(out)], check=True)
    else:
        shutil.copy2(src, out)
    prompt = folder / "prompts" / f"{name}.md"
    prompt.write_text(f"# {name}: not generated\n\nReused from {src}.\n")
    if kind == "clips" and video_height(out) >= 1080:
        (folder / "final").mkdir(exist_ok=True)
        shutil.copy2(out, folder / "final" / f"{name}-1080p.mp4")
    path = manifest_path(kind)
    data = json.loads(path.read_text()) if path.is_file() else {"jobs": []}
    jobs = data["jobs"] if isinstance(data, dict) else data
    job = {"id": name, "kind": "video" if kind == "clips" else "image",
           "prompt_file": os.path.relpath(prompt, path.parent), "output": os.path.relpath(out, path.parent),
           "reused_from": str(src)}
    if kind == "clips":
        job["duration"] = round(ffprobe_duration(out), 2)
    at = [i for i, j in enumerate(jobs) if JOB_ID.match(j.get("id", "")) and JOB_ID.match(j["id"])[2] == s]
    if at:
        jobs[at[0]] = job
    else:
        jobs.append(job)
    path.write_text(json.dumps({"jobs": jobs}, indent=2) + "\n")
    print(f"{out.relative_to(VIDEO)}  (from {src})")
    sync()


def loose_files():
    """Files that break the layout: anything in scenes/ or clips/ besides the manifest, all/ and shot
    folders, and flow state or logs anywhere in the video folder outside .flow/."""
    bad = []
    for kind, k in KINDS.items():
        root = VIDEO / k["folder"]
        if not root.is_dir():
            continue
        for p in root.iterdir():
            ok = p.name.startswith(".") or p.name in (k["manifest"], "all") or (
                p.is_dir() and re.match(rf"^{k['stem']}-\d+$", p.name))
            if not ok:
                bad.append(p)
    bad += [p for p in VIDEO.glob("*") if p.is_file() and (p.name.endswith(".flow-batch.json") or p.suffix == ".log")]
    return bad


def ffprobe_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def frame(video, t, dest):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1", "-q:v", "3", str(dest)],
                   check=True)
    return dest


def montage(tiles, cols, size, dest):
    """tiles: [(label, path)]; one labelled contact sheet."""
    cmd = ["magick", "montage", "-background", "#111114", "-fill", "#f4f4f5", "-pointsize", "22"]
    if FONT:
        cmd += ["-font", FONT]
    for label, path in tiles:
        cmd += ["-label", label, str(path)]
    cmd += ["-tile", f"{cols}x", "-geometry", f"{size}+10+10", str(dest)]
    subprocess.run(cmd, check=True)
    return dest


def _pick_ref_frame(job):
    """Best-effort pick of the extracted reference-video frame from a still job's ingredients."""
    explicit = job.get("ref_frame")
    if explicit and Path(explicit).is_file():
        return Path(explicit)
    ings = [Path(p) for p in job.get("ingredient", []) if Path(p).is_file()]
    non_sheets = [p for p in ings if "sheets" not in [part.lower() for part in p.parts]]
    for p in non_sheets:
        low = str(p).lower()
        if any(k in low for k in ("ref-frame", "ref_frame", "reference", "breakdown", "/brief/", "/refs/", "frame")):
            return p
    for p in non_sheets:
        if "assets" not in [part.lower() for part in p.parts]:
            return p
    return None


def cmd_crop(args):
    """Crop a 9:16 region from an approved still for master-anchor close-ups (extra=[...])."""
    src = Path(args.shot)
    if not src.is_file():
        src = newest_in_all("stills", args.shot)
    if not src or not src.is_file():
        die(f"no still found for {args.shot!r}")
    r = subprocess.run(["magick", "identify", "-format", "%w %h", str(src)], capture_output=True, text=True, check=True)
    W, H = (int(v) for v in r.stdout.strip().split()[:2])
    if args.box:
        bx, by, bw, bh = (float(v) for v in args.box.split(","))
        cw, ch = max(1, int(round(W * bw))), max(1, int(round(H * bh)))
        x0, y0 = max(0, int(round(W * bx))), max(0, int(round(H * by)))
    else:
        z = max(1.05, args.zoom)
        cw, ch = int(round(W / z)), int(round(H / z))
        if args.side == "left":
            x0, y0 = 0, (H - ch) // 3
        elif args.side == "right":
            x0, y0 = W - cw, (H - ch) // 3
        elif args.side == "top":
            x0, y0 = (W - cw) // 2, 0
        elif args.side == "bottom":
            x0, y0 = (W - cw) // 2, H - ch
        else:
            x0, y0 = (W - cw) // 2, (H - ch) // 3
    x0, y0 = min(max(0, x0), max(0, W - cw)), min(max(0, y0), max(0, H - ch))
    if args.out:
        out = Path(args.out)
    else:
        tag = "box" if args.box else args.side
        stem = src.stem.split("-v")[0].replace("scene-", "") if not Path(args.shot).is_file() else src.stem
        out = VIDEO / "scenes" / "crops" / f"{stem}-{tag}.jpg"
    if not out.is_absolute():
        out = VIDEO / out
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["magick", str(src), "-crop", f"{cw}x{ch}+{x0}+{y0}", "+repage", "-resize", "1080x1920^",
                    "-gravity", "center", "-extent", "1080x1920", "-quality", "95", str(out)], check=True)
    try:
        print(out.relative_to(VIDEO))
    except ValueError:
        print(out)


def cmd_review(args):
    kind = args.kind
    base = "clips" if kind == "finals" else ("stills" if kind in ("compare", "pairs") else kind)
    jobs = select(load_jobs(base), args.shots)
    if not jobs:
        die("nothing to review")
    out_dir = VIDEO / "review"
    out_dir.mkdir(exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".frames-", dir=out_dir))
    try:
        sheets, missing = review_sheets(kind, jobs, out_dir, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for p in sheets:
        print(p)
    if missing:
        print("not generated yet: " + ", ".join(missing))


def review_sheets(kind, jobs, out_dir, tmp):
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    rows, missing = [], []  # each row: list of (label, path)
    if kind == "pairs":
        present = []
        for j in jobs:
            s, v = shot(j), version(j)
            out = Path(j["output"])
            if out.is_file():
                present.append((f"{s} v{v}", out))
            else:
                missing.append(f"{s} v{v}")
        tiles = []
        for a, b in zip(present, present[1:]):
            tiles += [a, b]
        sheets = []
        for i in range(0, len(tiles), 6):  # 3 adjacent [Shot N-1 | Shot N] pairs per sheet at 480x854
            sheets.append(montage(tiles[i:i + 6], 2, "480x854", out_dir / f"pairs-{stamp}-{i // 6 + 1}.jpg"))
        return sheets, missing
    if kind == "compare":
        pairs = []
        blank = None
        for j in jobs:
            s, v = shot(j), version(j)
            out = Path(j["output"])
            candidates = [(f"{s} v{v}", out)] if out.is_file() else [
                (f"{s} v{v} take {take_no(p)}", p) for p in variant_paths(out) if p.is_file()]
            if not candidates:
                missing.append(f"{s} v{v}")
                continue
            ref = _pick_ref_frame(j)
            if ref is None:
                if blank is None:
                    blank = tmp / "no-ref.jpg"
                    subprocess.run(["magick", "-size", "300x533", "xc:#111114", str(blank)], check=True)
                ref_tile = (f"REF {s} (none)", blank)
            else:
                ref_tile = (f"REF {s}", ref)
            for label, path in candidates:
                pairs.append((ref_tile, (label, path)))
        sheets = []
        for i in range(0, len(pairs), 5):
            chunk = pairs[i:i + 5]
            tiles = [p[0] for p in chunk] + [p[1] for p in chunk]
            sheets.append(montage(tiles, len(chunk), "300x533", out_dir / f"compare-{stamp}-{i // 5 + 1}.jpg"))
        return sheets, missing
    for j in jobs:
        s, v = shot(j), version(j)
        out = Path(j["output"])
        if kind == "finals":
            hd = out.parent / "final" / f"{out.stem}-1080p.mp4"
            if not hd.is_file():
                missing.append(f"{s} v{v} final")
                continue
            d = ffprobe_duration(hd)
            ts = [min(max(0.2 + k * max(d - 0.4, 0.1) / 5, 0.05), max(d - 0.1, 0.05)) for k in range(6)]
            rows.append([(f"{s} {t:.1f}s", frame(hd, t, tmp / f"{s}-f-{k}.jpg")) for k, t in enumerate(ts)])
            continue
        candidates = [(f"{s} v{v}", out)] if out.is_file() else [
            (f"{s} v{v} take {take_no(p)}", p) for p in variant_paths(out) if p.is_file()]
        if not candidates:
            missing.append(f"{s} v{v}")
        for label, path in candidates:
            if kind == "stills":
                rows.append([(label, path)])
            else:
                d = ffprobe_duration(path)
                n = label.replace(" ", "-")
                ts = [min(max(0.2 + k * max(d - 0.4, 0.1) / 5, 0.05), max(d - 0.1, 0.05)) for k in range(6)]
                rows.append([(f"{label} {t:.1f}s", frame(path, t, tmp / f"{n}-{k}.jpg")) for k, t in enumerate(ts)])
    sheets = []
    if kind == "stills":
        tiles = [t for row in rows for t in row]
        for i in range(0, len(tiles), 10):
            sheets.append(montage(tiles[i:i + 10], 5, "300x533", out_dir / f"stills-{stamp}-{i // 10 + 1}.jpg"))
    else:
        for i in range(0, len(rows), 3):  # 6 evenly spaced frames per clip, 3 clips per sheet at 320x569
            tiles = [t for row in rows[i:i + 3] for t in row]
            sheets.append(montage(tiles, 6, "320x569", out_dir / f"{kind}-{stamp}-{i // 3 + 1}.jpg"))
    return sheets, missing


def real_voiceover():
    vo = VIDEO / "voiceover"
    found = [p for ext in ("wav", "mp3", "m4a", "aac") for p in [vo / f"recording.{ext}"] if p.is_file()]
    if found:
        return found[0]
    takes = VIDEO / "song" / "takes"
    return next((takes / f"hook-1.{e}" for e in ("mp3", "wav", "m4a", "aac") if (takes / f"hook-1.{e}").is_file()), None)


def encode_segment(src, seconds, label, dest, still, lead=0.0):
    vf = "scale=540:960:force_original_aspect_ratio=decrease,pad=540:960:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p"
    if FONT:
        vf += f",drawtext=fontfile='{FONT}':text='{label}':x=16:y=16:fontsize=28:fontcolor=white:box=1:boxcolor=black@0.5:boxborderw=8"
    if not still:  # a clip shorter than its slot holds its last frame (and says so in the table): never slowed
        vf += f",tpad=stop_mode=clone:stop_duration={seconds}"
    inp = ["-loop", "1", "-t", f"{seconds}", "-i", str(src)] if still else ["-ss", f"{lead}", "-i", str(src), "-t", f"{seconds}"]
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inp, "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", str(dest)],
                   check=True)


def plan_slots():
    """{shot: (start, end)} from PLAN.md's Time column, in song/voiceover time."""
    p = VIDEO / "PLAN.md"
    out = {}
    for l in (p.read_text().splitlines() if p.is_file() else []):
        if m := re.match(r"^\|\s*(\d+[a-z]?)\s*\|\s*([\d.]+)\s*[–-]\s*([\d.]+)\s*s\s*\|", l):
            out[m[1]] = (float(m[2]), float(m[3]))
    return out


def shot_list_lengths():
    """{shot: seconds} from PLAN.md's Time column (| 1a | 12.6 – 14.4 s | ...), or the Clip column of older plans
    (| 1a | ... | 6 s |; SHOT-LIST.md in the oldest videos)."""
    p = next((f for f in (VIDEO / "PLAN.md", VIDEO / "SHOT-LIST.md") if f.is_file()), VIDEO / "PLAN.md")
    rows = [l.strip().strip("|").split("|") for l in p.read_text().splitlines() if l.lstrip().startswith("|")] if p.is_file() else []
    out = {}
    for r in rows:
        if len(r) > 1 and (m := re.match(r"^\s*([\d.]+)\s*[–-]\s*([\d.]+)\s*s\s*$", r[1])):
            out[r[0].strip().lower()] = float(m[2]) - float(m[1])
        elif len(r) > 1 and (m := re.match(r"^\s*(\d+(?:\.\d+)?)\s*s\s*$", r[-1])):
            out[r[0].strip().lower()] = float(m[1])
    return out


def cmd_animatic(args):
    clip_len = {**shot_list_lengths(), **{shot(j): j["duration"] for j in load_jobs("clips") if "duration" in j}}
    edit = VIDEO / "edit"
    edit.mkdir(exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".animatic-", dir=edit))
    try:
        animatic(clip_len, edit, tmp, args.trim, args.lead)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def animatic(clip_len, edit, tmp, trim=0.0, lead=0.5):
    """Each shot fills its PLAN.md slot (start to the next shot's start), so picture and song stay in step; a shot
    with no PLAN time gets its clip length or 4 s. Clips start `lead` s in (Flow's lead-in) and hold their last frame
    if short; the table flags them, because a short clip must be remade longer, not slowed."""
    slots = plan_slots()
    made = story_order()
    if slots:  # PLAN.md times rule: song order, and shots the plan doesn't time (other hooks' openers) stay out
        order = sorted((s for s in made if s in slots), key=lambda s: slots[s][0])
        left = [s for s in made if s not in slots]
        if left:
            print(f"not in PLAN.md's times, left out: {' '.join(left)}")
    else:
        order = made
    segs, total, lines = [], 0.0, []

    def black(seconds, dest):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=black:s=540x960:r=30:d={seconds}",
                        "-pix_fmt", "yuv420p", "-c:v", "libx264", str(dest)], check=True)

    for i, s in enumerate(order):
        clip, still = newest_in_all("clips", s), newest_in_all("stills", s)
        if slots:
            gap = slots[s][0] - trim - total
            if gap > 0.05:  # unmade PLAN shots before this one: black, so no made shot stretches over their slots
                seg = tmp / f"{len(segs):03d}.mp4"
                black(gap, seg)
                segs.append(seg)
                lines.append(f"  {'--':>4}  {total:6.1f}s  {gap:4.1f}s  (black: shots not made yet)")
                total += gap
            # the shot's own PLAN end, or the next made shot's start when that is adjacent in PLAN
            nxt = slots[order[i + 1]][0] if i + 1 < len(order) else slots[s][1]
            end = nxt if abs(nxt - slots[s][1]) <= 0.5 else slots[s][1]
            dur = max(end - trim - total, 1 / 30)  # runs to the next shot's start: picture can't drift off the song
        else:
            dur = float(clip_len.get(s, 4))
        note = ""
        if clip:
            have = ffprobe_duration(clip) - lead
            note = f"  SHORT by {dur - have:.1f}s: remake longer" if have < dur - 0.05 else ""
            src, is_still, what = clip, False, clip.name
        elif still:
            src, is_still, what = still, True, still.name
        else:
            src, is_still, what = None, True, "(nothing yet: black)"
        seg = tmp / f"{len(segs):03d}.mp4"
        if src:
            encode_segment(src, dur, s, seg, is_still, lead)
        else:
            black(dur, seg)
        segs.append(seg)
        lines.append(f"  {s:>4}  {total:6.1f}s  {dur:4.1f}s  {what}{note}")
        total += dur
    if not segs:
        die("no stills or clips yet")
    (tmp / "list.txt").write_text("".join(f"file '{p}'\n" for p in segs))
    vo = real_voiceover() or next((p for p in [VIDEO / "voiceover" / "scratch.wav"] if p.is_file()), None)
    dest = edit / "animatic.mp4"
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt")]
    cmd += ["-ss", f"{trim}", "-i", str(vo), "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-shortest"] if vo else []
    subprocess.run(cmd + ["-c:v", "copy", str(dest)], check=True)
    print("\n".join(lines))
    print(f"\n{dest}\npicture {total:.1f}s" + (f" · audio {vo.name} from {trim:.2f}s" if vo else " · no voiceover/recording.* or song take yet"))


def cmd_speech(args):
    """Transcribe each talking clip and check its quoted line came out whole, once, and where it starts."""
    tr = shutil.which("transcribe")
    if not tr:
        die("needs the transcribe skill's `transcribe` command")
    rows = []
    for j in select(load_jobs("clips"), args.shots):
        text = Path(j["prompt_file"]).read_text() if Path(j["prompt_file"]).is_file() else ""
        m = re.search(r"(?:says|sings|saying)[^\"]{0,60}:\s*\"([^\"]+)\"", text)
        if not m:
            continue
        out = Path(j["output"])
        hd = out.parent / "final" / f"{out.stem}-1080p.mp4"
        media = hd if hd.is_file() else out if out.is_file() else None
        if not media:
            rows.append(f"  {shot(j):>5}  not made yet")
            continue
        tmp = Path(tempfile.mkdtemp(prefix="speech-"))
        try:
            subprocess.run([tr, str(media), "--out-dir", str(tmp)], capture_output=True, check=True)
            heard = json.loads((tmp / f"{media.stem}.words.json").read_text())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        norm = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())
        want = [norm(w) for w in m[1].split() if norm(w)]
        got = [norm(w["word"]) for w in heard if norm(w["word"])]
        missing = [w for w in want if w not in got]
        repeats = sorted({w for w in got if got.count(w) > want.count(w) and w in want})
        start = heard[0]["start"] if heard else None
        end = heard[-1]["end"] if heard else None
        dur = ffprobe_duration(media)
        verdict = "ok" if not missing and not repeats and end and end < dur - 0.3 else "CHECK"
        rows.append(f"  {shot(j):>5}  {verdict:5}  line {start if start is not None else 0:.2f}-{end or 0:.2f}s of {dur:.1f}s"
                    + (f"  missing: {' '.join(missing)}" if missing else "") + (f"  repeated: {' '.join(repeats)}" if repeats else "")
                    + ("  cut off at the end: remake longer" if end and end >= dur - 0.3 else "")
                    + (f"  -> in-point {max(0, start - 0.15):.2f}s" if start is not None else ""))
    print("\n".join(rows) if rows else "no clip prompt quotes a spoken or sung line")


def cmd_handoff(args):
    dest = VIDEO / "edit" / "clips"
    dest.mkdir(parents=True, exist_ok=True)
    for old in dest.glob("[0-9][0-9]-*.mp4"):
        old.unlink()
    lines = []
    for s in story_order():
        clip = newest_in_all("clips", s)
        if not clip:
            lines.append(f"--  {s}: no clip")
            continue
        n = len([l for l in lines if not l.startswith("--")]) + 1
        name = f"{n:02d}-{clip.name}"
        shutil.copy2(clip, dest / name)
        lines.append(f"{name}  {ffprobe_duration(clip):.1f}s" + ("" if clip.name.endswith("-1080p.mp4") else "  (draft, no 1080p yet)"))
    if not any(dest.glob("[0-9][0-9]-*.mp4")):
        die("no clips yet")
    (dest / "ORDER.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\n{dest}")


def cmd_status(args):
    sync(quiet=True)
    stills = {shot(j): j for j in load_jobs("stills")}
    clips = {shot(j): j for j in load_jobs("clips")}
    plan, pdf = VIDEO / "PLAN.md", VIDEO / "PLAN.pdf"
    if plan.is_file() and (not pdf.is_file() or pdf.stat().st_mtime < plan.stat().st_mtime):
        print("PLAN.pdf is older than PLAN.md: reprint it with the video-plan skill's plan.py pdf\n")
    bad = loose_files()
    if bad:
        print(f"{len(bad)} files outside the layout (move media into its shot folder, delete stray manifests, logs "
              "and flow state; make.py keeps its own in .flow/):")
        for p in bad[:12]:
            print(f"  {p.relative_to(VIDEO)}")
        print("  ..." if len(bad) > 12 else "")
    envs = [d for root in (VIDEO / "assets" / "environments", VIDEO.parent / "assets" / "environments") if root.is_dir()
            for d in sorted(root.iterdir()) if d.is_dir() and not d.name.endswith("-reverse")]
    lonely = [d.name for d in envs if not (d.parent / f"{d.name}-reverse").is_dir() and any(d.glob("*.jpg"))]
    if lonely:
        print(f"environment sheets without a reverse sheet (make <name>-reverse from the main sheet, "
              f"references/sheets/reverse-sheet.md): {', '.join(lonely)}\n")
    if not story_order():
        die("no jobs yet: add them to scenes/stills-batch.json")
    print(f"{'shot':>5}  {'still':<22}{'clip':<22}final")
    for s in story_order():
        cells = []
        for jobs in (stills, clips):
            j = jobs.get(s)
            if not j:
                cells.append("-")
                continue
            out = Path(j["output"])
            if out.is_file():
                cells.append(f"v{version(j)}")
            elif any(p.is_file() for p in variant_paths(out)):
                cells.append(f"v{version(j)} pick take {','.join(take_no(p) for p in variant_paths(out) if p.is_file())}")
            else:
                cells.append(f"v{version(j)} to make")
        j = clips.get(s)
        hd = j and Path(j["output"]).parent / "final" / f"{Path(j['output']).stem}-1080p.mp4"
        cells.append("1080p" if hd and hd.is_file() else "-")
        print(f"{s:>5}  {cells[0]:<22}{cells[1]:<22}{cells[2]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("stills")
    p.add_argument("shots", nargs="*")
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("clips")
    p.add_argument("shots", nargs="*")
    p.add_argument("--draft", action="store_true", help="opt-in 360p draft mode instead of direct 1080p")
    p.add_argument("--into")
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("finals")
    p.add_argument("shots", nargs="*")
    p.add_argument("--into")
    p.add_argument("--no-draft", action="store_true", help="default behavior (kept for backward compatibility)")
    p.add_argument("--require-draft", action="store_true", help="refuse to run if a 360p draft does not exist")
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("sheet")
    p.add_argument("prompt")
    p.add_argument("--ref", action="append", default=[])
    p.add_argument("--seed", type=int)
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("pick")
    p.add_argument("shot")
    p.add_argument("take", type=int, choices=range(1, MAX_TAKES + 1))
    p.add_argument("--clip", action="store_true")
    p = sub.add_parser("lastframe")
    p.add_argument("from_shot")
    p.add_argument("to_shot")
    p = sub.add_parser("reuse")
    p.add_argument("shot")
    p.add_argument("src")
    p = sub.add_parser("crop")
    p.add_argument("shot", help="shot id or path to an approved still")
    p.add_argument("--side", choices=["left", "right", "center", "top", "bottom"], default="center")
    p.add_argument("--zoom", type=float, default=1.8)
    p.add_argument("--box", help="explicit normalized x,y,w,h (e.g. 0.42,0.05,0.55,0.75)")
    p.add_argument("--out", help="default: scenes/crops/<shot>-<side>.jpg")
    p = sub.add_parser("review")
    p.add_argument("kind", choices=["stills", "pairs", "compare", "clips", "finals"])
    p.add_argument("shots", nargs="*")
    p = sub.add_parser("animatic")
    p.add_argument("--trim", type=float, default=0.0, help="seconds cut off the song/voiceover head in the edit")
    p.add_argument("--lead", type=float, default=0.5, help="seconds of Flow lead-in skipped at each clip's start")
    p = sub.add_parser("speech")
    p.add_argument("shots", nargs="*")
    for name in ("handoff", "sync", "status"):
        sub.add_parser(name)
    args = ap.parse_args()
    {
        "stills": lambda: cmd_generate("stills", args),
        "clips": lambda: cmd_generate("clips", args) if args.draft else cmd_finals(args),
        "finals": lambda: cmd_finals(args),
        "sheet": lambda: cmd_sheet(args),
        "pick": lambda: cmd_pick(args),
        "lastframe": lambda: cmd_lastframe(args),
        "reuse": lambda: cmd_reuse(args),
        "crop": lambda: cmd_crop(args),
        "review": lambda: cmd_review(args),
        "animatic": lambda: cmd_animatic(args),
        "speech": lambda: cmd_speech(args),
        "handoff": lambda: cmd_handoff(args),
        "sync": lambda: sync(),
        "status": lambda: cmd_status(args),
    }[args.cmd]()


if __name__ == "__main__":
    main()
