---
name: video-plan
description: Turn a client's video brief into an approved production plan (PLAN.md and matching PLAN.pdf) before generating any stills or clips. Times every shot from a real voiceover read (Cartesia, client recording, or song), locks cast/before-after arc/brand CTA hex colors/asset reuse/engine routing, and produces a Shot | Time | Voiceover | What we show table for any style (photoreal, 3D/Pixar, claymation, talking-head, AI singing, AI drama, informational). Use when starting a new client video or asked for a plan, treatment, shot list, or storyboard. Not for writing ad copy from scratch (use script-generation) or single ad-hoc prompts.
compatibility: Requires python3, chromium, pdf2md, transcribe, and cartesia CLIs.
metadata:
  author: ai-content-skills
  version: "2.0"
---

# Video Plan

The first step of every client video, regardless of style. Outputs `video-N/PLAN.md` (source of truth for `video-production`) and `video-N/PLAN.pdf` (printed directly from `PLAN.md` so the two never drift).

`<skill-dir>` is the folder holding this file. Run every command yourself.

## Mandatory Upfront Plan Locks

Lock these five items in `PLAN.md` **before** generating a single still or clip:

1. **Before/After Visual Arc** *(required for transformation, beauty, health, skincare, or supplement products)*: Define the exact "before" state, the mechanism/product transition, and the visible "after" payoff so stills never contradict the script.
2. **Target Cast & Demographic Lock**: Cast for the **buyer**, not the reference (e.g., women 45–65 → cast ~50–58 even if the reference cast is 28). **Default casting:** for original or non-100%-cloned videos, default to white/Caucasian cast unless the user or brief explicitly specifies otherwise; when cloning a reference video shot-for-shot, matching the reference cast is fine. Lock age, look, outfits, and explicit host vs. guest roles + which lines each speaks. When cloning a reference, change at least one visible attribute per person.
3. **Brand CTA Hex Colors**: Verify exact brand/CTA hex colors from the live product website or client brand kit before locking **End card** and captions. Never guess pure white/black.
4. **Existing Client Asset & Product-Usage Audit**: Before planning new stills or clips, inspect `<client>/assets/` and `<client>/client-assets/` (product photos, real ingredients/mix texture, how the product is prepared/served — e.g. soaked vs. dry, water level — and any proof charts or claim badges like Monash/CSIRO) plus prior approved `video-*/clips/clip-*/final/` folders. Write verified reuses directly into *What we show* (e.g., `reuse assets/clips/pour.mp4, from 1.0 s`) and ask in **Open questions** whether proof charts/badges belong on screen. Ingredients, serving size and claims come only from the brief, label or site; never invent a dose, a texture or a claim.
5. **Configurable Engine Routing**: State in **Look** / **Sheets** which engine generates what:
   - Default: **Google Flow** (direct 1080p for clips; Nano Banana 2.1 for stills).
   - Optional overrides via `elevenlabs-creative`: **Seedream 5.5 (1K)** for realistic human character sheets *(configurable; Google's upcoming Flow image model is expected to supersede it)*, **Seedance 2.0 Mini / MiniMax H3 Max** for Flow policy-blocked scenes, **Kling 4.0 (1080p)** for strict product-label text fidelity.

## Workflow

### 1. Initialize Folders & Read Brief in Full
- Run `python3 <skill-dir>/scripts/plan.py init <client-folder> video-1` (creates `brief/`, `video-1/PLAN.md`, `video-1/voiceover/` without overwriting; files dropped loose in the video folder move to `reference-video/` (videos) and `brief/` (docs, images, audio); the client's top folder is never touched). For standalone video folders that already hold their own brief or `AGENTS.md`, run `plan.py init <client>/video-N .` so it initializes in place.
- Save chat-message briefs verbatim to `brief/message-YYYY-MM-DD.md`.
- Convert PDFs once: `pdf2md --raw "brief/<name>.pdf" > "brief/<name>.md"` and read every `.md` in `brief/` in full (including editing and caption notes).
- **Multi-concept briefs & series continuity:** Never assume `video-N` maps to Concept N — if a brief holds multiple concepts, list them in 1–2 lines and confirm which concept we are making before proposing a voice/workflow plan. In a multi-video client series, check sibling `../video-*/PLAN.md` and `AGENTS.md` first to inherit client-approved overrides (like before/after arcs and ~2.0–2.5 s pacing), and never re-ask already-settled chat decisions under **Open questions**.
- **Reference videos**: run the local `video-breakdown` skill on each reference video before planning. Copy its rhythm, insert cadence, and beat structure into the plan (skip `breakdown.py map` when the reference is for a different product/script — use `rhythm.md` and contact sheets instead). **Never inherit a weak inspo blindly:** if the user already dismissed the reference or is switching formats (e.g., slow spoken ad → vibrant sung musical), confirm whether to discard it completely rather than blending its mood into `PLAN.md`.

### 2. Layout & Style
- Follow [templates/PLAN.md](templates/PLAN.md) strictly: Title (`<Product> "<Concept>" <ad type>: plan`), summary line, bold-labelled paragraphs (**Concept**, **Look**, **Camera**, **Cast**, **Sheets**, **Blocking**, **Light**, **On camera**, **Graphics**, **End card**, **Deliverables**, **Open questions**), then the shot table. No extra headings or stray lists.
- Pick the visual style from the brief/reference/client history (`photoreal`, `pixar-3d`, `claymation`, `talking-head`, `ai-singing`, `ai-drama`, `informational`). If ambiguous, ask the user before proceeding.

### 3. Time the Voiceover First
- **Ask playback speed up front** for talking-head or VO ads (commonly `1.1x`) and pass `--speed 1.1` to `plan.py voiceover` so PLAN times and clip lengths match the edit from day one.
- Copy the script word for word into `video-N/voiceover/script.md` (one spoken line per row, story order).
- **Voice source**:
  - Client recording → save at `voiceover/recording.wav` (or `.mp3`/`.m4a`).
  - TTS → follow `cartesia-tts` in **one concise message** (tool, 3–5 suggested voices with samples in `voiceover/voices/`, speed, emotion), wait for pick, then generate `voiceover/recording.wav` + `recording.words.json`.
  - **On-camera speakers** (Flow generates voice inside clips) → run `plan.py voiceover <video-folder> --on-camera` (estimates at 3.2 words/sec).
  - **Sung ads (AI singing)** → follow `video-production/references/styles/ai-singing.md` (a song or locked lyrics from the client skip the writing and Suno steps): lyrics, the Suno main take in `song/takes/hook-1.mp3` (or `.wav`), `song.py check` for dropped or half-sung lines, then `song.py onsets --write` times every row from where the voice comes in on the vocal stem (never from the brief's times).
  - No spoken words → skip voiceover timing and time shots by action.
- Run `plan.py voiceover <video-folder> [--speed 1.1]` to produce `voiceover/timing.md` (or `timing-1.1x.md`, using `recording.words.json` or local `transcribe` Parakeet).
- **Capability-aware audio fast-path:** If your runtime supports native audio input (e.g., Gemini / Antigravity), listen directly to `voiceover/recording.*` (or the Suno `.mp3`) while planning shots so visual beats match vocal delivery, emotional arc, tempo shifts, and beat drops — while still using `transcribe` / `vocals` for exact timestamps. Text-only agents fall back seamlessly to `timing.md` and `recording.words.json`.

### 4. Build the Shot Table (`Shot | Time | Voiceover | What we show`)
- **Time**: `12.6 – 14.4 s`, back to back from `0.0 s` to the end of the audio, cut where the voice comes in (sung ads: `song.py onsets`). Keep slots under ~8 s: each clip is made about 2 s longer than its slot and trimmed in the edit, so lengths are never a reason to stretch a shot.
- **Voiceover**: exact spoken words heard in that shot; `(cont.)` for continuations; `[instrumental]` / `(intro)` for music-only beats.
- **Picture the line literally, one idea per shot.** Each shot shows what its words say ("before the kettle's boiled" → the kettle). A line with two ideas is two shots. Problems happen in varied places, not the same set again and again. Literal, varied shots were the most common revision request on past videos; getting them right in the plan saves a round.
- **The hook decides the ad.** The first 3–5 s use the hook the brief asks for, picture its line literally, and move in the first second. Never open on someone introducing themselves to camera. Check the **chronology and tense** of the opening lines (e.g., reacting at home at night to a *posted* beach photo → going to bed, vs. still standing on the beach) so present-day and flashbacks make real-life sense. Plan hook 2 and 3 openings in a separate `## Hooks B and C openings` table (`B1`, `B2`, `C1`, `C2`) below the main shot table so they don't mix with Hook 1's runtime.
- **Brief vs. skill conflicts:** the brief decides story, words and cast; the skills' locks are defaults learned from past revisions. When they disagree (a talking-to-camera opener, no before/after on a beauty or supplement ad, a take far over the target runtime), raise each one in **Open questions** with the default you will use if nobody answers, and plan that default: a supplement shows the before/after on the person, and ingredient helpers wear their names. Never follow or override silently.
- **On camera, sparingly:** about 5–15% of shots have a character speak or sing their line in the clip (the turn, the verdict, the payoff); the rest is B-roll under the voice. Mark them `Lip-sync` in *What we show*. Never split a sentence across clips; a line over ~9 s splits at a clause into the fewest chained clips.
- **Shot IDs**: `1`, `2`, or `1a`, `1b` for distinct visual beats within one scene (never alternate takes).
- **No text/captions in the shot table**: captions, end card copy, CTA hex colors and music go in **End card**, overlays (proof cards, charts, badges) in **Graphics**, so they never leak into generation prompts.
- **Visual craft**:
  - Open each *What we show* with place + framing (`Kitchen, low wide, locked:`), and say which way the camera faces when it looks back across a room (`Hallway, reverse toward the front door:`), so the right environment sheet goes in. Change framing between adjacent shots; something new every 2–5 s.
  - Every shot starts from a composable still: characters already in place, facing/eyeline stated, objects already staged (door already open, sachet already torn), one clear action and end state.
  - **Ordinary actions only.** Doors opening, calendar pages flipping, stairs two at a time, hand-offs, left-hand actions, tearing packets and spins fail again and again. Stage the ordinary version (`video-production/references/model-easy-actions.md`); `plan.py lint` flags them.
  - Continuous moments (pour → sip; the same room a beat later) say `continues 22a` so production chains that still.
  - **Multi-shot conversations / rooms:** designate ONE **Master Anchor two-shot** still first (`video-production/references/multi-shot-scenes.md`), locking character sides by landmarks (180° rule), and mark subsequent singles/OTS shots to derive from it (`crop of 20` / `OTS from 20`).
  - Note asset reuses explicitly (`reuse assets/clips/...`).

### 5. Cast, Sheets, Blocking & Light
- **Character sheets**: required for anyone in **2+ shots** or **speaking/singing on camera**. List every outfit with its exact shot range (`everyday (4–23)`, `sleep (1–3, 24–27)`). Base outfit = base sheet; extra outfits = edited from approved base so face stays locked. Include base **Acting** direction per character. For visible body-condition/transformation products (cellulite, wrinkles, acne, sagging skin), also plan dedicated **cropped body-zone Stage 1 (Before) / Stage 2 (Mid) / Stage 3 (After) reference sheets** derived from the hero sheet — never rely on "subtle" text adjectives on full-body sheets, which models smooth away.
- **Extras never get a sheet**: list them at the end of **Sheets** under `Extras, no sheet:` and keep them secondary.
- **Environment sheets** (every style): places with characters in 2+ shots, listing key story items. **Each is a pair: a main 3/4 sheet and a reverse made from it** (`video-production/references/sheets/reverse-sheet.md`), so shots looking back across the room don't invent a wall. When a room transforms for fantasy beats (talking stair, shelf-stage) or appears at both day and night, plan paired sheets from the start (`<room>-normal` + `<room>-fantasy`, or day + night edited from each other) so the room stays identical. A new place or camera angle (a stair top, a window view, a hero crowded shelf) gets its own sheet, approved before any still there. Never make sheets for CGI/macro/voids/product tabletops or one-shot places.
- **Prop sheets**: always make one for the client's product from real product photos (`--ref`); only make other prop sheets if the same item travels across 2+ locations.
- **Blocking & Light**: whenever 2+ sheet characters share a room, lock spatial positions by room landmarks (180° rule) and specify the visible key light, rim light, and shadow areas.

### 6. Verify, Print & Gate
Run `plan.py lint <video-folder>` and work through every note (hard-for-the-model actions with the staging that works, the hook, repeated framings, two-idea lines, the on-camera share): fix it, or keep it knowingly. Then `plan.py pdf <video-folder>` (updates summary line, flags gaps/overlaps/long shots, prints `PLAN.pdf` via Chromium) and check:
- [ ] Every sentence of the script is in Voiceover word for word (rerun after any shot merge/split/cut).
- [ ] Upfront locks present: Before/After arc (if applicable), Buyer demographic cast, verified Brand CTA hex colors, `assets/` reuse check, Engine routing.
- [ ] On-camera lines never split mid-sentence; every shot starts from a composable still; no two consecutive identical framings.
- [ ] Sheet rules followed (2+ shots / on-camera = sheet; extras = no sheet; outfits listed; every environment sheet with its reverse).
- [ ] The first 3–5 s are the brief's hook, literal and moving; on-camera lines about 5–15% of shots.
- [ ] Zero captions or on-screen text inside the shot table.

Send `PLAN.pdf` with a short summary of invented visuals and open questions. Once approved, set the top Status comment to `approved YYYY-MM-DD`. In unattended runs, resolve open questions conservatively, mark them `(agent)`, and self-approve.

### 7. Client feedback and revisions
Text the user pastes and marks as from the client, and any Loom link, is client feedback. Save it before acting on it: `plan.py feedback <video-folder> --from notes.txt` (or piped text) and `--loom URL` (yt-dlp download, transcript with times, frame sheets every 2 s, all in `brief/feedback/<date>/`). Read it all, turn each note into a change (shot, what changes, the client's own words), confirm the list with the user, then apply it to `PLAN.md` and log the agreed decisions, dated, in `AGENTS.md`.

## Hand-Over

Once approved, load **`video-production`** and its matching style reference (all styles share one pipeline and `make.py`):

| Style | Pipeline Skill + Style Reference |
|---|---|
| Photoreal VO / B-roll / VSL / UGC | `video-production` → `references/styles/photoreal.md` |
| 3D feature animation (Pixar / DreamWorks) | `video-production` → `references/styles/pixar-3d.md` |
| Claymation / stop-motion / halfway-clay | `video-production` → `references/styles/claymation.md` |
| Talking head + inserts / podcast / hybrid | `video-production` → `references/styles/talking-head.md` |
| AI singing / Suno story song ad | `video-production` → `references/styles/ai-singing.md` |
| AI drama / VSL cold-open remake | `video-production` → `references/styles/ai-drama.md` |
| Medical / anatomical 3D CGI explainer | `video-production` → `references/styles/medical-cgi.md` |
| Mixed talking head + B-roll + UGC | `video-production` → `references/styles/hybrid-ugc.md` |
| Hand-drawn storybook stills | `video-production` → `references/styles/storybook-2d.md` |
