# Style Module: Pixar 3D Animation (`--style pixar-3d`)

Stylized 3D feature-animation CG (warm, jewel-toned Disney/Pixar theatrical look by default). Open the approved quality-bar stills and prompts in `../look/pixar-3d/` before writing the first still of a project.

## 1. Sheets, References & Continuity

- **Every still gets the place and the people.** No scene still is made without its environment sheet(s) and the sheet of every character in frame (the outfit sheet for that shot), plus the product sheet when the product shows. A still made from text alone invents a new room and a new face. `prompts.py lint` refuses a still with no environment.
- **Environment sheets come in pairs:** the main 3/4 sheet and a reverse made from it (`../sheets/reverse-sheet.md`). The spec's `facing` picks which goes in: `main`, `reverse`, or `both` for side-on and close shots. A new place or camera angle (a stair top, a window view) gets its own sheet, approved before any still there.
- **Chain the previous still when the shot continues it.** When shot 22b is the same moment, room or props as 22a a beat later, pass 22a's approved still too (`prior="22a"`): it carries the exact outfit state, props on the table and light. But a previous still copies its framing, so the prompt says it is for continuity only and names the new camera; pass `prior_keep="framing"` only for a true edit of that still (the same frame, one thing changed). Never chain a rejected still.
- **Product mascots** (product with face/limbs): Edit the client's real product photo with `--ref`, adding only the face and limbs. Never generate the product or its logo from text.
- **Relative scale:** State relative scale in every multi-character prompt (e.g., "the cat's back is at the man's shin"; product bottle at ~1/5 frame height next to a glass).

Write the shots in `spec/shots.py` and let `scripts/prompts.py` assemble the prompts and the reference lists (`prompts.py lint`, then `stills` / `clips`): it orders the references, tags each `@imageN` with its job, and adds the right sheets to every clip. Hand-write a prompt only for a one-off outside a project.

## 2. Visual Direction (Default Pixar Look)

- **Render:** High-end 3D feature-animation CG: appealing sculpted characters, big glossy expressive eyes with catch-lights, soft subsurface glow on skin, clumped sculpted hair, detailed fabric weave. Never 2D, never outlined, never photoreal, never plastic/toy/game-like.
- **Color & Light:** Saturated jewel tones (mustard, magenta, emerald, lavender, burgundy, navy, peach). Warm motivated light from named in-room sources (window sun, brass lamp, string lights) with soft warm rim light and bokeh. Anchor warmth to a real source so models don't drift into unmotivated orange sunset haze. Sad moments use a darker moody key, never flat grey.
- **Depth & Acting:** Every still specifies FOREGROUND, MIDGROUND, BACKGROUND with shallow DOF. Describe expressions muscle by muscle ("brows knitted, biting lower lip, shoulders hunched").
- **Pin positions to landmarks:** Never rely on bare "left/right" with two characters — anchor each to a room landmark ("man on the window side, woman on the lamp side") plus "as the viewer sees it." Around group tables, never place a standing figure where the tabletop runs both behind and in front of them (causes clipping/scale glitches).
- **Age locks:** Older characters drift young in 3D close-ups; state age traits explicitly ("clearly 63: crow's feet, laugh lines, silver streaks") and negate "young woman, smooth wrinkle-free skin."

## 3. Clips

`prompts.py clips` writes every clip prompt from the spec. What it encodes, so a hand-written prompt matches:

- **References:** `@image1` is the approved still, then the environment sheet for the still's `facing`, then the sheets of the characters and product in it (up to 7). A clip given only the still invents whatever turns into view: the back of a head, the other half of the room, a face that turns.
- **The still is the middle moment of the shot,** not frame 0. Write the beats before and after it ("0–2 s she reaches for the mug; 2–4 s she lifts it and sips, as in @image1; 4–6 s she lowers it and sighs"). Start-frame mode only when the user asks for a clip that opens exactly on the still.
- **Length:** the slot plus about 2 s, never less than the slot plus 1 s. A short clip is remade longer, never slowed down. Speech clips need more (see 4). Omni 1.2 takes 3–15 s; 1.1 takes 4/6/8/10.
- **One action per clip, the ordinary version of it:** `../model-easy-actions.md`. `prompts.py lint` flags doors, calendar flips, tearing, left-hand actions, hand-offs and the rest with the staging that worked.
- **Wording that holds:** "one continuous shot with no cuts"; light named by its source and fixed for the whole shot; every face keeps its lit side; everyone acts the whole time with secondary motion; "No on-screen text." as its own sentence.

## 4. Speaking & Singing on Camera

A few on-camera lines lift an animated ad (the turn, the payoff, a callback): about **5–15% of clips**, never every line. Everything else is silent B-roll under the voiceover or song.

- **Pick lines that land a turn:** a friend's verdict, the product reveal, the last line. Lines that only narrate stay voiceover.
- **Flow speaks the line inside the clip.** Quote it once, attached to the speaker by voice and look: `Jo, a northern British woman in her mid-forties, sings: "Now I'll be honest, I'd heard it before." Clear lip-sync, each word once.` Never re-quote the words elsewhere in the prompt, or the model says them twice.
- **Flow starts lines late:** ask for the line "straight away at the very start" and make the clip at least the line's length plus 2.5 s (a 6-word line → 6 s). `prompts.py` sets this from `says=`. In the edit the clip's in-point moves so the first word lands on the song or voiceover (`make.py speech` reports where each line starts and whether a word was dropped or repeated).
- **Whole sentences only;** the clip ends 0.5–2 s after the last word, the speaker holding the expression, mouth closed.
- **Voice lock:** adult age, pitch and accent, worded the same in every clip of that character ("Clearly a grown adult, never a child or squeaky cartoon voice.").
- **On a phone screen:** the speaker is "on the screen" of a phone held by someone else; the screen shows only the live picture, "no subtitles or words on it at any moment".
- **No impact SFX under speech** (thuds and slams make Flow restart words).

## 5. Pixar-Specific Failure Locks

- **Complex actions fail:** see `../model-easy-actions.md` (doors, calendars, stairs two at a time, spins, bite-by-bite eating, hand-offs). One ordinary physical beat per clip; let the camera carry the rest.
- **Blank screens & white bottles:** Quote 2–5 word phone notification text and give competing shelf products colored fictional labels.
- **Cosy inner-body cutaways:** If an animated ad needs a stylized "inside the body" fantasy sequence (only when requested by user/brief — never unprompted), see `../look/inner-world/` and `medical-cgi.md` (Section 5).
- **Couple-in-bed blocks:** Route to `elevenlabs-creative` (`Seedance 2.0 Mini` with `9:16` and `quantity=1`) rather than burning Flow retries.
