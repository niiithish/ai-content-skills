# Voiceover, Song & Slideshow Edit Reference

Use when generated shots (photoreal B-roll, 3D animation, claymation) or illustrated stills run under a voiceover or AI sung track (typically 15–150 shots per hook).

## Track Layout

| Track | Contents |
|---|---|
| `V1` | Sequential shots from each line's first word to the next shot. Zero gaps, zero black frames. |
| `V2` | Second half of a split screen, or picture-in-picture box / overlay over V1. |
| `V3+` | Captions (`captions-filmcraft`), end cards, CTA overlays. |
| `A1` | Voiceover (normalized to −16 LUFS, sped up 1.1x and pause-tightened) or edited song track. |
| `A2` | Background music (**−16 to −18 dB under voice**, 1–2 s fade-out). Omit for sung ads. |

Clip sound is muted on all video tracks — A1 is the only voice/song audio.

## Building Hook 1

0. **Animatic first (optional, cheap):** `scripts/fc_hooks.py animatic video-N --trim <song_trim> [--clips]` lays every PLAN.md shot on its Time over the song with its id as a big label on V2: the user scrubs pacing before clip spend. Review only, never delivered.
1. **Map `PLAN.md` times to the edited voice.** If `PLAN.md` was already timed with `plan.py voiceover --speed 1.1`, only adjust for pause cuts removed from A1; if `PLAN.md` is 1.0x, divide timestamps by voice speed first. Sung ads: PLAN times are already on the sung onsets (`song.py onsets`); subtract only `song_trim` when the take's silent head is cut.
2. **Select versioned finals.** Use each shot's 1080p final (`clips/clip-N/clip-Nx/final/...-1080p.mp4`), never `clips/all/`.
3. **Trim Flow lead-in.** Skip dead/static lead-in using motion/audio onset (fallback **0.5–1.0 s**).
4. **Fit each clip to its slot without ugly slow-downs:**
   - Start-to-end-state clips: speed up to play whole inside the slot so the end state is seen.
   - Standard clips longer than slot: trim out-point to slot length.
   - Clips shorter than slot: **never slow them down**, not even slightly (user rule). Slide the in-point earlier, pair with a second complementary shot, or list it for a longer remake (`make.py animatic` prints `SHORT by Xs`).
   - Talking/singing clips: set the in-point so the mouth moves on the voice's word (`make.py speech <shot>` prints where the line starts in the clip). Keep talking/dialogue lines as **smooth single takes** — avoid 2–3 rapid jump-cuts inside one spoken line.
5. **Snap cuts onto first words.** Run `fc_captions.py plan` to flag cuts off their spoken phrase, then roll cuts onto the exact first frame of each phrase.
6. **Captions:**
   - For **voiceover ads**: standard `captions-filmcraft` workflow (`words`, `plan`, `build`, `check`).
   - For **AI sung ads (Suno)**: always use vocal-separated timing (`fc_captions.py words --vocals` or `vocals` -> `transcribe`) so instrumental beds don't mask line onsets or drag caption ends. Sync clip 1 to the actual vocal onset (trimming any silent/instrumental intro before the singer starts).
7. **Music:** lay music on A2 at **−16 to −18 dB under voice** (verify with `ffmpeg` `ebur128` / `fc_qa.py`) with a 1–2 s fade-out.

## Stills Slideshow (Storybook / ELI5)

- Match the reference's cut rate.
- Every still gets a centred **2 %/s slow push** (or gentle pan on wide compositions) from its first frame to its last.
- Hard cuts; captions small and centred/mid-frame when the reference uses that look (Template 5).

## Splits (Side-by-Side & Top/Bottom)

- Always build from **two separate clips/stills** whose subjects are centred in the middle half of the frame.
- Side-by-side: crop 25% left and right on each; top/bottom: crop 25% top and bottom on each.
- Add a thin seam line between halves; place labels as text clips and captions on the seam.

## Punch-ins

When one clip must hold under two or more lines (over ~4 s), split it on a word and scale the second piece 115–140% (centred on the face or the action): it reads as a fresh shot without new footage. Keep it to long holds, one punch per clip, never on silence, and never where the user asked for a plain clip.

## Cloning Hooks 2 & 3

- **Voiceover ads:** copy the approved `hook-1.fcproj`, replace only the opening shots and hook voiceover (tightened identically), shift the entire body as one block, re-lay music, and verify body parity with `scripts/audit.py --body-of`.
- **Sung ads:** each Suno take sings the body with slightly different timing (2–7 s drift by the end). `scripts/fc_hooks.py clone video-N --take hook-2 --opening edit/open-2.json` moves every body cut onto the same sung word of the new take and nudges each clip's in-point so lip-sync holds, all at 100% speed; then rebuild captions per hook. Re-run after every hook-1 change unless the user has hand-tweaked hook 2/3 (then apply the change by clip in each).
