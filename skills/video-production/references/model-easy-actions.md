# Model-easy actions

Image and video models draw what they have seen thousands of times. An action they have rarely seen (taking stairs two at a time, flipping a calendar page, a hand-off between two people) comes back wrong, and every retry costs a version. Shot 1a of the Bottom Stair ad took 22 stills and 23 clips because "two stairs at a time" is rare footage; "walks briskly down, jumps off the last three stairs" worked first time. So write every still and clip as the most ordinary version of the idea that still pictures the line.

`scripts/risks.py` holds the same list as patterns. `plan.py lint` runs it on the plan's *What we show* column and `prompts.py lint` on every prompt; each hit prints the safer rewrite. Treat a hit as a question ("is there an easier way to show this?"), not a ban: when the hard action is the point of the shot, keep it, make the clip longer, and expect two or three takes.

## How to make an action easy

1. **One action per clip.** A clip is one verb with a clear start and end state ("she sets the tub down, then pulls her hand away"). Two actions become two clips, or one longer clip with timed beats (`0–3 s … 3–6 s …`).
2. **Stage objects before the clip starts.** Things that must be there are already in the still: the door already open, the sachet already torn, the glass already on the worktop. A clip that has to make an object appear, open, tear, fill or vanish is the one most likely to fail.
3. **Right hand, one object per hand.** Models swap a left-hand action to the right hand mid-clip and merge two held objects. Put the action in the right hand and say which side of the frame that hand is on ("her right hand, on the left of the frame as we see it, holds the mug"). The other hand is empty or resting.
4. **Motion the camera can carry.** If the subject's action is hard, let the camera do the work: a slow push-in on a still pose, a follow camera behind a walk, a reveal wipe past a door edge.
5. **Name counts and keep them small.** "Exactly three jars" beats "some jars". More than five of anything drifts.
6. **Ordinary speed.** Rare speeds (sprinting up stairs, a spin, juggling) break; walking, sitting, turning the head, picking up and putting down hold.

## Known hard actions and what worked instead

| Hard for the model | Easier version that worked |
|---|---|
| Running up or down stairs two at a time; any unusual gait | Walks briskly down the full flight, one hand on the rail, jumps off the last three steps and lands on both feet |
| Opening or closing a door, a larder, a fridge, an oven | Start with it already open (or never in frame); a person walks through an open doorway; an off-screen door sound. Never "the door pushes back" |
| Flipping, writing on or ticking a calendar | A static wall calendar showing a **real month and year** (current month/year or story month, e.g. `DECEMBER 2026`, with all dates printed and only the elapsed days/weeks crossed off — never a fake `"WEEK 2"` calendar header); a light breeze lifts the page corner; jump months/years with a wipe cut between two calendar stills |
| Writing, typing, ticking a form with a pen | Show the finished mark already there, or the pen tip resting on the box; one tick at a stated second, hand already in frame |
| Hand-offs between two people (passing a phone, a box, a drink) | Two shots: one holds it out, the next already holds it. Or the object sits on a table between them |
| Left-hand actions | The same action in the right hand, its frame side named |
| Two objects in one hand, or both hands busy | One object per hand; set the second object down first |
| Tearing a sachet, opening a lid, unscrewing a bottle | Sachet already torn open in the still; the clip only pours. Lid already off |
| Pouring that must read (water, powder) | Glass fully in frame, camera locked, second-by-second fill ("0–2 s the stream starts, 2–4 s the glass fills to half") |
| Eating bite by bite | One bite, or the food already half-eaten; never repeated bites (food multiplies) |
| Spinning 360°, cartwheels, complex dance | A sway, a small two-step, arms up; "a small dance, not too much" |
| A phone screen the viewer must read | The screen faces its holder; the viewer sees it over the shoulder, or the phone fills the frame; 2–5 quoted words on it |
| Objects appearing, vanishing or multiplying on cue | Cut between two stills instead, or a wipe past a foreground edge; if things must disappear, one at a time on a plain background |
| Stacks, towers, balancing piles | A row on a shelf or table; nothing stacked that real life wouldn't stack |
| Hard-cut zoom inside one clip | Make the close-up its own still and clip; punch-ins are an edit move (scale a second piece in FilmCraft) |
| Someone sitting on a step facing the stairs | Sitting on the bottom step faces away from the stairs, toward the hall or the wall opposite; feed the reverse sheet |
| Characters touching (hugs, lifts, pulling someone through a crowd) | Keep contact simple and brief: a side hug already in place, holding hands already joined |
| Counting (stairs, fingers, people) | Avoid needing an exact count; when it matters, say "exactly N" and keep N small |
| A character walking toward the camera for long | Follow camera behind or beside at walking pace; the walk ends at a named landmark |
| Water sports, swimming | A follow camera at water level travelling at her speed |
| A person and their reflection in one frame (mirror, lift wall, shop window) | Aim straight into a full-length mirror that fills the frame so only the reflection shows; or skip the mirror and frame her face. Negate "second copy of her, camera or phone in the mirror" |
| A living object (a talking stair, a smiling tub) | Give it its own sheet with the face part of its material (knot eyes, a grain-line mouth), hidden at rest; it talks only in a close-up of its own, and the face appears by those features moving, never by growing out of the object |
| Two people in bed, a child half-dressed | Flow's safety filter blocks these: sitting on the edge of the bed, one person in frame, children fully dressed; route a must-have shot to the ElevenLabs fallback only after the user approves the credits |

## Before you send a clip

- Does the still already show everything the clip needs (objects in place, doors open, the right outfit)?
- Is the action one ordinary verb a stock-footage library would have a thousand clips of?
- Is every hand action in the right hand with one object?
- If a character speaks, is the clip at least 2 s longer than the line (see `prompts.py` durations)?
