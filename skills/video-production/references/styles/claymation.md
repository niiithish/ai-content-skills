# Style Module: Claymation & Stop-Motion (`--style claymation`)

Handmade plasticine stop-motion (both full claymation and "halfway-clay" stylized miniature worlds). Open the approved quality-bar stills and clay sheets in `../look/claymation/` and `../look/claymation-sheets/` before writing the first still.

## 1. Visual Direction

Never rely on the word "claymation" alone — it produces smooth toy-like CGI. Describe the physical craft in every prompt:
- **Material:** Hand-sculpted matte plasticine with visible fingerprints, thumb-pressed edges, tool marks, and slight asymmetry. Costumes are sculpted clay (pressed knit texture, rolled trim). Eyes are matte white clay discs with glossy black bead pupils and a tiny catch-light under heavy sculpted lids. Props and furniture are carved wood, clay, painted card, and felt.
- **Light & Color:** Warm golden practical light (lamps, lanterns, window glow, candles) with soft falloff and rich shadows. Saturated jewel tones (emerald, teal, ruby, saffron, royal blue, dusty rose) against warm wood and ochre walls. Never flat, even, or cold blue fluorescent light.
- **Camera:** Shallow macro depth of field with creamy bokeh, extreme close-ups of hands/props, low miniature-scale angles.
- **Literal visual metaphors:** One instantly readable object per beat (a stopwatch reading `"90 SECONDS"`, a crowd for a stat, bottles knocked into a bin).
- **Avoid:** Pingu-style simple flat characters with tiny dot eyes, smooth glossy 3D CGI, plastic/vinyl sheen, real feathers/fur.

## 2. Reference Sheets

Use the shared layouts in `../sheets/` adapted for clay:
- **Characters & Creatures:** Three-panel sheet as a hand-sculpted plasticine puppet. For repeating inside-world helper creatures, make one sheet of one creature and state the count in stills.
- **Places:** Sheet for each recurring miniature set, always with its reverse (`../sheets/reverse-sheet.md`) so shots looking back don't invent the other wall; stills pick main/reverse by `facing` in `spec/shots.py` (`prompts.py`, as in `pixar-3d.md` §1). Note: for tight macro/pillow close-ups filled by one surface, **omit the room look-still** so background lamps don't leak into the edges.
- **Clay Product Sheet:** Make from the client's real product photo (`make.py sheet ... --ref <photo>`). Keep the exact silhouette, cap, and label wording, transformed into hand-rolled matte clay with deep thumbprints, slightly uneven walls, and painted front-only print (no glossy wraparound plastic).

## 3. Still & Clip Rules

- **Still = state BEFORE the action.** If a still already shows the end state (e.g., capsules already in the hand), the video model invents extra actions and mutates hands.
- **Few, separate props held still.** Piles of loose papers or cluttered tables drift and multiply in video. Pin exact counts: `"exactly two pages, held in place; they do not bend, swap, multiply or disappear."`
- **No-character shots:** Keep framing locked (or imperceptible push-in), state `"nothing enters or leaves the frame"`, and move only one small element (flame, dust motes, one layer rising). Never tilt or pan outside the still.
- **Pain indicators:** Never write "red glow on jaw/cheeks" (reads as blush). Use hands holding the painful spot plus sculpted zig-zag pain marks; negate `"red on cheeks like blush"`.

## 4. Clips

`prompts.py clips` writes the whole clip prompt from `spec/shots.py` (`STYLE = "claymation"`): the head, the references (the approved still as @image1, then the environment sheet(s) the still used and the sheets of characters in frame, which keep faces and the set from drifting when someone turns or the camera moves), the stop-motion style lock (matte plasticine, fingerprints, animated on twos, never smooth CGI) and the sound. Length is the PLAN slot plus about 2 s, never slowed in the edit. What you write is the clip row:

- `action`: timed beats ("0–2 s: ... 2–4 s: ..."), the expression change, exact prop counts and fixed positions. Held props or hands: small secondary motion only.
- `cam`: one gentle move, or "locked off, perfectly still" when handling products or props.

## 5. Review Locks

- Frame reads as real matte clay (fingerprints visible, zero plastic shine, not smooth CGI).
- Real-world object logic holds (drawer knobs on fronts, props at real puppet scale).
- Zero multiplying/vanishing props or drifting camera reveals on no-character shots.
