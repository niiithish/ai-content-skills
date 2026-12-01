# Multi-Shot Scenes & 2-Character Conversations (Master Anchor Pipeline)

Generating 4–8 shots of a 10–20 second conversation independently from a room sheet guarantees continuity drift: characters swap left/right seats, change scale, drop bags/props, and flip backgrounds between adjacent cuts.

**Always build multi-shot scenes in the same room in TWO phases — never all shots in parallel on pass 1.**

## Phase 1: Lock ONE Master Anchor Still First

1. Pick the establishing wide/medium two-shot that shows **both characters together in the room** (e.g., `23c` on the swim-lobby bench, `20` on the bath edge, `7` at the beauty counter).
2. Lock every spatial fact explicitly by room landmarks (180° line):
   - **Screen-left character:** exact seat/landmark, facing right, outfit, persistent props (bag on lap, phone in hand).
   - **Screen-right character:** exact seat/landmark, facing left, outfit, persistent props.
   - **Background behind each character:** exact wall/window/counter/shelf visible behind them.
3. Generate **ONLY the Master Anchor still**, inspect it at full resolution, and fix it until geometry, scale, outfits, props, and character positions are 100% locked.

## Phase 2: Derive Every Other Angle From the Locked Master Anchor

Never re-invent the room from scratch for shots 2..N of the same conversation. Choose one of three patterns:

### Pattern A — Same-Axis Close-Up / Single on Character A or B (Crop-and-Enhance)
Best for tight singles, reaction shots, and lip-sync close-ups (eliminates background, lighting, hair, and screen-side drift completely):
1. Crop the target character directly from the approved Master Anchor still:
   ```bash
   scripts/make.py crop 20 --side right --zoom 1.8 --out scenes/crops/20-pat.jpg
   # or explicit normalized box x,y,w,h:
   scripts/make.py crop 20 --box 0.42,0.05,0.55,0.75 --out scenes/crops/20-pat.jpg
   ```
2. In `spec/shots.py`, pass the crop via `extra=["scenes/crops/20-pat.jpg"]` alongside the character's sheet (`chars=["pat"]`) and matching `env`/`facing`, prompting Flow to re-render a crisp 9:16 close-up matching the crop's exact background, lighting, hair, and screen direction.

### Pattern B — Over-the-Shoulder (OTS) / Shot-Reverse-Shot (180° Line Lock)
When cutting between Char A speaking and Char B reacting:
- Suppose in the Master Anchor: **Char A is screen-left (facing right)** and **Char B is screen-right (facing left)**.
- **OTS looking at Char B:**
  - `prior="<master>@<v>"` (continuity only), `chars=["charA", "charB"]`, `env` with `facing="main"` or `"both"` (whichever shows the wall behind B).
  - Prompt locks: **Char A's blurred back-of-shoulder in foreground-LEFT**; **Char B in midground-RIGHT facing LEFT** toward A; wall behind B matches the Master Anchor.
- **OTS looking back at Char A (Reverse Angle):**
  - `prior="<master>@<v>"` (continuity only), `chars=["charA", "charB"]`, `env` with **`facing="reverse"` or `"both"`** (NEVER `facing="main"` if A sits on the main landmark — otherwise Flow duplicates the sofa/bench in front of A!).
  - Prompt locks: **Char B's blurred back-of-shoulder in foreground-RIGHT**; **Char A in midground-LEFT facing RIGHT** toward B; background is the opposite wall from the reverse environment sheet.

### Pattern C — Same-Frame Beat Edit (Expression or Prop Change)
When the camera stays on the exact same two-shot and only an expression or prop changes (e.g., pulling a bottle from a bag):
- Pass `prior="<master>@<v>", prior_keep="framing"` so framing, room, and seats stay pixel-locked while only the named action/expression changes.

## Mandatory Continuity Check Before Showing the User
After Phase 2 finishes, run `scripts/make.py review pairs <shots>` to inspect every consecutive `[Shot N-1 | Shot N]` pair side-by-side (and run the Still QA Subagent from `visual-qa-gate.md`). If characters swapped sides, a bag disappeared, or the wall behind someone changed, fix it before the user ever sees it.
