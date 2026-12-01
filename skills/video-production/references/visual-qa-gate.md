# Adversarial Visual QA Gate (Stills & Clips)

**Why this gate exists:** A single main agent sitting at 100k+ tokens of context suffers from confirmation bias (it wrote the prompts) and thumbnail blindness (shrunk `240×427` contact sheets hide 180° body flips, hallucinated tables, swapped seats, photoreal drift, and wrong object counts). Showing half-checked stills or clips to the user wastes hours of human review.

**Never self-approve a batch of stills or clips from tiny contact-sheet thumbnails.** Run fresh, adversarial QA subagents (`invoke_subagent`) BEFORE showing anything to the user, and auto-fix every `FAIL` first.

---

## 1. Still QA Gate (Full-Res + Adjacent Continuity)

After `make.py stills` finishes a batch:
1. Build continuity pair sheets for multi-shot rooms: `scripts/make.py review pairs <shots>`.
2. Fan out **parallel fresh QA subagents** (`invoke_subagent`, `research` or `self` read-only) in batches of **6–8 consecutive stills per subagent**, with **1-shot overlap** between batches (e.g., `1–7`, `7–14`, `14–21`) so cross-batch continuity is never missed.
3. Each Still QA subagent MUST call `read_file` on **every individual full-resolution `.jpg` still** (not shrunk thumbnails), plus the relevant `PLAN.md` rows and `review/pairs-*.jpg`, and grade each still strictly **PASS** or **FAIL** on all 7 checks:

| # | Check | Auto-FAIL examples |
|---|---|---|
| 1 | **Adjacent Continuity (vs Shot N−1)** | Characters swapped left/right sides, seat/bench direction flipped, bag/prop vanished before use, wrong wall behind speaker (duplicated sofa/bench), hero wearing "after" outfit while choosing it from closet |
| 2 | **Literal VO & Exact Counts** | VO says "three" but image has 2; wrong prop or action; fake `"WEEK 2"` calendar header instead of real month/year; plain white unbranded competitor bottle instead of fictional retail brand |
| 3 | **Identity & Pure Style** | Character face/hair/age drifted from sheet; realistic human face/photo sneaking into Pixar 3D; inconsistent human scale (e.g., 20 cm tiny friend) |
| 4 | **Condition Severity & Isolation** | Problem state (cellulite, wrinkles, tired skin) invisible/airbrushed away, OR bled onto a second character who should have smooth skin |
| 5 | **Optical & Spatial Physics** | Mirror reflection grinning at camera instead of matching pose; phone screen facing camera instead of recipient; face reflected on back of laptop lid; missing stair railing; giant cartoonish props; empty transparent acrylic tray on glass counter |
| 6 | **Motion Feasibility for Clip** | Still lacks physical space/surface for the planned clip motion (e.g., clip says "pushes mug right across counter" but counter ends right next to mug → will hallucinate a table!) |
| 7 | **Zero Artifacts** | Burned-in text/captions/watermarks, reference-sheet grey backdrop/panels, extra limbs/fingers |

4. **Fix loop:** Any still marked `FAIL` MUST be diagnosed (fix prompt / add `prior` or `make.py crop` / fix `facing`) and regenerated from scratch (`v+1`), then re-checked by a QA subagent until **100% PASS** before presenting to the user.

---

## 2. Clip QA Gate (Watch EVERY `.mp4` Video Directly!)

**Hard rule for video-native runtimes (Antigravity / Gemini):**
- **NEVER judge video clips from 2fps/3-frame static thumbnails.** Static strips miss mid-clip hallucinations (a table materializing at `0:02`, a character twisting 180° backwards at `0:01.5`, vanishing props, morphing faces, lip-sync drift).
- **NEVER dump 50 `.mp4` videos into the main conversation's context** (it bloats context and makes you lazy).
- **ALWAYS fan out parallel fresh Clip QA subagents** (`invoke_subagent`) in batches of **4–6 `.mp4` clips per subagent**. Each subagent calls **`read_file` directly on every `.mp4` file** (watching the actual full video + audio end-to-end) alongside its prompt and `PLAN.md` row!

Each Clip QA subagent grades EVERY clip strictly **PASS** or **FAIL (with exact timestamp + defect + fix)** on all 6 checks:

| # | Check | Auto-FAIL examples |
|---|---|---|
| 1 | **Geometry & Object Permanence (0:00 → end)** | New table/wall/chair morphs into frame (`video-4/clip-21b`), prop/tray/towel vanishes or multiplies, background warps |
| 2 | **Anatomy & Direction Physics** | Character twists 180° backwards / Exorcist flip (`video-11/clip-21a`), walks wrong direction (out instead of in), extra fingers/limbs, body distorts mid-motion |
| 3 | **Identity, Condition & Style Lock** | Face morphs into another person, Pixar 3D drifts toward photoreal humans, cellulite/skin condition smooths away (`--ingredient` smoothed legs → fix with `start_frame=True`), characters swap sides of a counter |
| 4 | **Action Match & Smoothness** | Frozen/static clip, unwanted mid-clip hard cut, clip doesn't perform the planned beat, motion asks for off-frame space |
| 5 | **Lip-Sync & Audio Hygiene** | Silent B-roll clip has character's mouth moving; talking/singing clip (`says=`) has wrong character speaking, dropped/repeated words, or missing audio (`make.py speech` confirms) |
| 6 | **Technical Integrity** | Below `1080p` (`1080×1920`), black frames, H.264 seek smear |

*(Fallback for text/image-only runtimes like Claude without native video input: run `scripts/make.py review finals <shots>`, which now generates high-res **6-frame strips** per clip, and inspect every strip inside isolated subagents.)*

### Diagnosis Before Regenerating a Failed Clip (Never Blindly Retry the Same Prompt!)
- **Table/furniture materialized when moving an object:** The still had no surface there — constrain the motion strictly to space visible in `@image1`, or fix the still first.
- **Character walked away then twisted 180° toward camera:** Front-facing character sheet in `--ingredient` pulled them around — switch to `start_frame=True` (no `--ingredient`) and write *"seen ONLY from behind the entire clip; never turns toward camera"*.
- **Characters swapped sides of counter / cellulite smoothed away:** `--ingredient` re-rendered the frame — switch to `start_frame=True` locked directly to the approved still.
- **Mid-clip Flow safety block (`PUBLIC_ERROR_MINOR`):** Modest posture, remove `"bare thighs"`/`"skin texture"`, lock `--start-frame` + `acc2 --no-rotate`.

### Subagent Prompt Template (Copy & Fill)
```text
You are an adversarial Visual QA reviewer for a vertical 9:16 AI video ad. You did NOT write these prompts — your ONLY job is to catch every defect before the human client/editor sees them. Be strict: if anything looks weird, wrong, or inconsistent, mark FAIL.

Inspect ONLY these files directly via read_file (for .mp4 clips, read the .mp4 files directly to watch the full video):
- <list 4-6 .mp4 paths OR 6-8 full-res .jpg still paths + review/pairs-*.jpg>
- Reference sheets: <paths>

Plan & expected action per shot:
- <shot>: VO="<...>" | Expected="<...>" | Previous shot="<...>"

Return ONLY a concise table:
| Shot | Verdict (PASS/FAIL) | Exact timestamp / location | Defect | Concrete fix |
```
