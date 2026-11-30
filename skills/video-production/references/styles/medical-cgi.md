# Style Module: Medical / Anatomical 3D CGI (`--style medical-cgi`)

Realistic 3D anatomical and supplement mechanism visualisations (gut lining, microbiome, skin layers, collagen fibers, blood vessels, oil absorption) — typically intercut with photoreal lifestyle B-roll (`photoreal.md`).

## 1. Biological & Physical Plausibility Lock (Critical)

The #1 user complaint on medical CGI is **"random BS that doesn't match the voiceover or breaks basic physics"** (e.g., blobs falling off the side of a floating skin slab, strands cutting and rejoining, unrecognizable abstract tunnels).

- **Every visual must directly illustrate the exact VO line.** Before writing a prompt, map each spoken phrase to a literal, recognizable physical action:
  - *"oil sinks in, ingredients don't"* → clear golden oil droplets soaking down into the top dermal layer while distinct active-ingredient blocks sit cleanly **on top** of the surface (never falling off the edge of an island!).
  - *"rebuilds collagen fibers"* → taut, interwoven amber-gold fibers thickening and tightening cleanly — never snapping and randomly rejoining.
  - *"supports the gut barrier"* → tightly sealed peach-coral intestinal villi walls with gentle drifting beneficial microbes inside the lumen.
- **No floating islands or falling-off-the-edge slabs** unless the plan explicitly asks for a 3D cross-section block. Even on a cross-section, keep all droplets/particles **contained strictly on the top surface or inside the layers** — explicitly negate `"liquid or particles spilling off the edges, floating island in empty void"`.
- **No accidental gore, clinical ugliness, or blue glass bodies:** Clean, premium luxury skincare/supplement CGI — warm translucent peach/coral tissue, amber-gold droplets, soft subsurface scattering, clean shallow macro DOF. Never blood, gore, slime, neon sci-fi lasers, or semi-transparent blue glass/x-ray whole human bodies (to show an internal area on a person, show the real person with a soft localized overlay instead).

## 2. Visual Direction & Palette

- **Match client style references** (`assets/style-refs/`) when provided.
- **Problem vs. Solution contrast:**
  - *Problem state:* muted dusty beige, dry cracked surface, thin sparse fibers, dull lighting.
  - *Solution state:* warm hydrated peach-pink, rich amber/gold active liquid, plump dense tissue, brighter clean backlight.
- **Keep each shot distinct:** When a video has 4+ consecutive internal CGI shots, vary camera scale (wide lumen → macro barrier surface → extreme close-up absorption) and environment angle so the sequence doesn't look like the same shot repeated.

## 3. Clips

`prompts.py clips` writes the clip prompt from `spec/shots.py` (`STYLE = "medical-cgi"`, or `style="medical-cgi"` on the row inside another style's video): @image1 the approved still for tissue texture, light, palette and composition; the CGI style lock (soft subsurface scattering, no gore, no neon, no textbook arrows); soft organic ambience, no speech or labels (anatomy labels go in FilmCraft). What you write is the clip row:

- `action`: one clear, physically plausible biological motion matching the VO, as timed beats ("0–2 s: ... 2–4 s: ..."). Droplets and particles stay on or within the tissue layers; nothing spills off the edges, vanishes or reverses.
- `cam`: one smooth slow push-in or gentle lateral drift; locked when the shot shows precise absorption.

## 4. Optional: Stylized "Inner World" Action Sequence

A playful Pixar/clay inside-the-body mini-action-movie (see `../look/inner-world/`), only when the brief or the user asks for one. It suits 3D, clay and sung ads; in a photoreal or medical ad it is a deliberate style switch, so raise it as an Open question first.
- Product enters as a hero (e.g., golden softgel flying through a glowing tunnel), fixes the dull problem world into warm white-gold glow.
- **Generated transitions:** Pass both start still (`@image1`) and arrival world still (`@image2`) in one 8–10 s clip (`"no cut, no fade, no dissolve; one continuous fly-through transition inside the shot"`).
- Add any HUD/status words (`CLEAR`, `LOCKED`) in `filmcraft-edit`, never in the prompt.
