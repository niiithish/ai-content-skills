# Shared Failure Locks (Every Style)

Cross-style QA checklist and known failure modes for Flow, ElevenLabs fallbacks, batching, and delivery. Read this alongside your loaded style module in `references/styles/`.

## Autonomous Pre-Review QA Checklist

Check every tile in `make.py review` before showing the user:

1. **Identity & Demographics:** Faces, hair, age, and outfits match approved sheets and `PROJECT_STATE.json` cast locks.
2. **Before/After Arc:** For transformation/beauty/health products, early "problem" shots visibly show the problem state; "after" glow appears only post-product.
3. **Counts & Permanence:** Exact count of characters, pills, softgels, bottles, and papers from first frame to last — nothing multiplies or vanishes.
4. **Anatomy & Real-Life Logic:** Products applied to the right body part (e.g., cellulite on thighs, never calves); monitors/drawers face their user; hands/limbs look natural; mirrors reflect the exact same pose and outfit (never draw a second person in a mirror).
5. **No Burned-In Artifacts:** Zero captions, subtitles, UI buttons, watermarks, film gear (cameras/tripods), or grey reference-sheet backdrops.
6. **Printed Text & Realistic Competitor Branding:** Hero product labels match the real pack photo (`--ref`). **Never make plain white / blank unbranded packaging** for competitor or alternative products just to avoid trademarks — invent a **realistic fictional retail brand** (believable invented name, clean typography, distinct colors, and real store-bought label layout that contrasts with the hero product).
7. **Spatial & Background Continuity:** Adjacent shots in the same location share walls, lighting, and left/right character placement (pin characters to room landmarks, not "left/right").
8. **Staging & Motion:** The still already holds everything the clip needs (doors open, sachet torn, glass on the worktop) and shows the shot's middle moment; clips actually move (never a frozen still-image clip) and stay inside the model's easy actions (`model-easy-actions.md`).
9. **Eyeline & Tone:** Nobody stares into the camera unless the plan says so; facial expression matches the VO emotion (never smiling on a pain/problem line).
10. **Talking Clips (Audio Check):** `make.py speech` transcribes every clip whose prompt quotes a line: every word said once, nothing dropped or repeated, not cut off at the end, and the in-point where the line starts.

## Engine & Batch Failure Locks

| Symptom | Root Cause | Fix |
|---|---|---|
| **Broken/glitched still keeps repeating its flaws** | Rejected image fed back as a reference | **From-Scratch Regeneration Lock:** never pass a broken image as ref. Regenerate cleanly from canonical sheets + simplified prompt. |
| **Clip opens on wrong pose or jumps backward** | End-state still passed as `start_frame`, or `ingredient` confused with start-frame | Default to **reference-image (`ingredient`)** mode. Only use `start_frame` when the still is explicitly frame 0. |
| **ElevenLabs burns 4x credits or returns sideways/cropped 16:9** | ElevenLabs defaults to `quantity=4` and `aspect_ratio=auto/16:9` | Always set explicit `aspect_ratio: 9:16` (or target ratio) and **`generations_count: 1`**. Check output dimensions immediately. |
| **Flow hard blocks (`PROMPT_REJECTED` / `UNSAFE_GENERATION`) on bed/couple, child, or bare-skin/cellulite scenes** | Google hard safety filter | Try once cleanly (scene still only), then **stop and ask the user for confirmation** before spending ElevenLabs credits (`Seedance 2.0 Mini`, `Kling 4.0`, or `MiniMax H3 Max`) — never auto-route to ElevenLabs without explicit user approval. Never silently rewrite the client's script. |
| **Flow soft / false-positive blocks (gym activewear/midriff, pill box/capsules, `IDENTIFIABLE_PERSON` on normal adults)** | Over-literal body/clinical keywords or multi-ref false positive | **Always reword & simplify on Flow first** (blocked runs are refunded): (1) replace body/weight-loss words with emotion/activity ("happy with her gym progress"), (2) replace "pills/medication/dosage" with neutral objects ("compartment organizer box", "amber wellness bottle", "golden softgels"), (3) drop extra refs, simplify to 1–2 plain sentences + new seed, or switch `--ingredient` → `--start-frame` on the approved still for `IDENTIFIABLE_PERSON`. |
| **Flow `UNSAFE_GENERATION` on older men ("60, bald") or legal/religious text** | Keyword trigger in prompt | Drop age numbers + "bald" → "middle-aged, salt-and-pepper hair"; soften formal legal/religious prop text ("DIVORCE AGREEMENT", plain book). |
| **Flow launches/closes Chrome in a loop or hangs >10 min** | Stale session/cookie or stalled queue | Stop immediately (`flow` skill recovery). Report exact command, error code, and last log lines to user; do not poll endlessly. |
| **Scene stills come out landscape (1376×768)** | Missing `"aspect": "9:16"` in job | `make.py` auto-fills `"aspect": "9:16"` for stills/clips; sheets stay 16:9. |
| **Camera/tripod appears inside the scene** | Prompt said "locked off on a tripod" | Never name camera gear in clip prompts. Write "Camera: static, exact framing of @image1; no cameras, tripods, or film gear." |
| **Stray manifests / logs piling up in `scenes/` or `clips/`** | Ad-hoc `flow batch` calls outside `make.py` | Always use `make.py`; all run files and logs stay in `.flow/`. Run `make.py status` to catch stray files. |
| **Still/clip picks up random outfit or background** | Unneeded extra reference passed | Every ingredient must have one explicit job named in the prompt; remove any reference that isn't strictly needed. |
| **Regenerated an already-approved shot after compaction** | Lost conversation history | Check `PROJECT_STATE.json` (`approved_stills` / `approved_clips`) before writing any batch job. |
| **Clip too short for its slot, so someone slows it in the edit** | Clip length = slot, with no room for Flow's lead-in or a late line | Time shots from the real VO/song, then let `prompts.py` size each clip: slot + ~2 s (never under slot + 1 s), speech at least the line + 2.5 s. A clip that still comes up short is **remade longer**, never slowed. |
| **Same failure on retry after retry (stairs, doors, calendars, a hand-off)** | The action is rare footage for the model | Restage the ordinary version of it (`model-easy-actions.md`); `prompts.py lint` flags these before any spend. Shot 1a of the Bottom Stair ad took 22 stills and 23 clips before "two stairs at a time" became "walks briskly down, jumps off the last three". |
| **A reverse angle or POV invents a new wall every time** | Only the main environment sheet exists | Make the reverse sheet from the main one (`sheets/reverse-sheet.md`) and feed it by `facing` in the spec. |
| **New still copies the previous shot's angle** | Previous still passed as a reference for continuity | Say it is for continuity only and name the new camera (`prompts.py` does with `prior=`); keep the framing only for a true edit of that still. |
| **Flow `PUBLIC_ERROR_MINOR` or smoothed-out cellulite on Pixar-3D clips** | `"bare thighs"` / `"dimpled skin"` wording or `--ingredient` re-rendering legs | Use modest knees-together posture / casual shorts on the still, omit thigh/skin-texture words in the video prompt, animate with `--start-frame` locked to the approved still, and try Flow `acc2 --no-rotate` before asking user about ElevenLabs. |
| **Flow clip smears frames in FilmCraft when sought to `sourceIn > 0`** | Malformed Flow H.264 reference header (`mmco: unref short failure`) | Re-encode the clip cleanly in-place: `ffmpeg -y -i in.mp4 -c:v libx264 -crf 16 -pix_fmt yuv420p -g 12 -bf 0 -c:a copy out.mp4`. |
| **Low-res (<720p/360p) clip on timeline** | Draft clip or external low-res asset used | **Never** place sub-720p/1080p clips on a timeline and **never** locally upscale (Real-ESRGAN / ffmpeg) — always regenerate natively at 1080p on Flow. |
