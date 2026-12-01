#!/usr/bin/env python3
"""Actions image/video models get wrong, as patterns with the rewrite that worked (references/model-easy-actions.md).

  python3 risks.py "Jo flips the calendar page with her left hand"     # print hits for a text
  python3 risks.py - < PLAN.md                                         # or stdin

Imported by video-plan's plan.py (lint of PLAN.md's What we show) and prompts.py (lint of every still/clip).
A hit is a prompt to look for an easier staging, not a ban. Sentences that negate the action ("never opens the
door", "no pen") are skipped, so boilerplate negatives don't trigger.
"""
import re
import sys

# id, pattern (case-insensitive, matched per sentence), what to do instead[, a pattern that means the safe staging
# is already in the sentence, so it doesn't warn]
RISKS = [
    ("stairs-two-at-a-time", r"\b(two|2) (stairs|steps) at a time|\btakes? the stairs two|\bbounds? up the stairs",
     "rare footage: 'walks briskly down the full flight, jumps off the last three steps, lands on both feet'"),
    ("door-motion", r"\b(opens|opening|closes|closing|shuts|slams?|pushes|pulls)\b(?! on\b)(?! up on\b)[^.;]{0,30}\b(door|larder|fridge|oven|cupboard|gate|wardrobe)\b"
     r"|\b(door|larder|fridge|oven|cupboard|gate)\b[^.;]{0,15}\b(opens|closes|swings|shuts|slams)\b",
     "doors fail: start with it already open (or off frame) and walk through; use a door sound",
     r"already (wide )?open|stands open|propped open"),
    ("calendar-action", r"\bcalendar\b[^.;]{0,40}\b(flip|flips|turn|turns|tick|ticks|writ|mark|circle|tear|crosses)"
     r"|\b(flip|flips|turns?|ticks?|marks?|circles?|crosses)\b[^.;]{0,25}\bcalendar",
     "static calendar; a breeze lifts the page corner; a sticky note already on it; wipe-cut between two calendar stills"),
    ("writing", r"\b(writes?|writing|scribbles?|types?|typing|signs? (the|her|his)|ticks? (the|a)\b)",
     "show the mark already made, or one tick at a stated second with the hand already in frame"),
    ("left-hand", r"\bleft hand\b(?!\s*:\s*(?:her|his|their)?\s*right\b)[^.;:]{0,40}\b(holds?|holding|takes?|picks?|lifts?|pours?|taps?|reaches|grabs?|ticks?|carries|waves?|points?)\b",
     "models swap left-hand actions to the right mid-clip: use the right hand and name its frame side"),
    ("left-hand-with", r"\bwith (her|his|their) left hand\b|\bleft-handed\b",
     "models swap left-hand actions to the right mid-clip: use the right hand and name its frame side"),
    ("two-in-one-hand", r"\b(holds?|holding|carr(y|ies|ying))\b\s+(?:a|an|the|her|his|their)\s+(?!\w+ of\b)\w+(?:\s+\w+)?\s+and\s+(?:a|an|the|her|his|their)\s+\w+[^.;]{0,25}\bin (her|his|their|one) (right |left )?hand\b",
     "one object per hand: put the second one down, or in the other hand"),
    ("hand-off", r"\b(passes|hands (it|her|him|them|the|a|over)|gives (her|him|them|it)(?! an? (thumbs|wink|nod|smile|look|wave|grin|shrug|hug|kiss)\b)|takes it from|handed)\b",
     "split it: one shot holds it out, the next already holds it; or it sits on a table between them"),
    ("tear-open", r"\b(tears?|rips?|unscrews?|unwraps?|peels?)\b[^.;]{0,25}\b(open|sachet|packet|lid|bottle|cap|wrapper|box)\b"
     r"|\bopens? the (jar|lid|bottle|box|tub|sachet|packet|parcel)\b",
     "stage it already open in the still; the clip only pours or lifts"),
    ("appear-vanish", r"\b(appears?|vanish(es|ing)?|disappears?|materiali[sz]es?|pops? up|fades? away|multipl(y|ies))\b",
     "objects that must appear/vanish on cue fail: cut between two stills, or a wipe past a foreground edge"),
    ("spin-dance", r"\b(spins?|twirls?|pirouettes?|cartwheels?|somersaults?|juggles?|backflips?)\b",
     "use a sway, a small two-step, arms up"),
    ("stack", r"\b(stacks?|stacked|towers? of|piles? up|balanc(es|ed|ing) on)\b",
     "a row on a shelf or table; nothing stacked that real life wouldn't stack"),
    ("in-clip-zoom", r"\b(snap zoom|crash zoom|(?<!hard )(?<!hard-)cuts? to a close|zooms? in to)\b",
     "make the close-up its own still and clip, or punch in on a second piece in the edit"),
    ("eating", r"\b(bites?|chews?|munch(es)?|eats? (the|a|her|his))\b",
     "one bite, or food already half-eaten; repeated bites multiply the food"),
    ("contact", r"\b(hugs?|embraces?|dances? with|piggy-?back)\b|\b(lifts?|pulls?|drags?|carries) (her|him)\b"
     r"(?=\s*(?:[.,;!]|$|up\b|off\b|out\b|into\b|onto\b|in\b|to\b|from\b|away\b|close\b|along\b|across\b|back\b))",
     "contact breaks first: a side hug already in place, hands already joined, short and simple"),
    ("big-count", r"\b([6-9]|1\d|six|seven|eight|nine|ten|eleven|twelve|twenty|dozens?) (\w+ )?(jars|bottles|tubs|people|figures|"
     r"helpers|characters|friends|guests|kids|children|stairs|steps|pills|softgels|glasses|candles|boxes|peg-people)\b",
     "counts above five drift: keep it small and say 'exactly N'"),
    ("phone-screen", r"\b(phone|tablet|laptop)\b[^.;]{0,40}\bscreen\b",
     "the screen faces its holder; we see it over the shoulder or filling the frame; quote 2-5 words on it",
     r"faces (her|him|them|its holder)|over (her|his|their) shoulder|fills the frame"),
    ("pour", r"\bpours?\b", "keep the glass fully in frame, camera locked, describe the fill second by second",
     r"fully in frame|locked"),
    ("blank-packaging", r"\b(unbranded|blank[- ]label|plain white|label-?less|no[- ]label)\b[^.;]{0,30}\b(bottle|jar|tub|tube|box|pack|pouch|sachet|product|container|lotion|cream|serum|oil|supplement)s?\b",
     "never use plain/unbranded competitor packaging: invent a realistic fictional brand name + colored retail label (e.g. 'SilkGlide', 'Harbour Glow') with no real trademarks"),
    ("bed-couple", r"\b(in|into|on|under) (the |a |their )?(bed|duvet|covers|mattress)\b[^.;]{0,60}\b(couple|husband|wife|partner|together|both|two)\b"
     r"|\b(couple|husband|wife|partner|both|two)\b[^.;]{0,60}\b(in|into|on|under) (the |a |their )?(bed|duvet|covers|mattress)\b",
     "Flow's safety filter blocks two people in bed: sit them dressed on the edge of the bed, or show the empty bed"),
    ("child-undressed", r"\b(baby|toddler|child|kid|son|daughter|boy|girl)\b[^.;]{0,40}\b(bath|bathing|nappy|diaper|undress|naked|shirtless|in bed)\b",
     "children near bath, bed or undress get blocked: keep them dressed, at a distance, out of bed and bath"),
    ("mirror", r"\b(mirror|reflection|reflected)\b",
     "reflections rarely match the person: shoot her face directly, or the mirror at an angle that shows no reflection",
     r"no (mirror|reflection)"),
]
NEG = re.compile(r"\b(never|no|not|nothing|nobody|don't|doesn't|without|instead of)\b", re.I)
COMPILED = [(r[0], re.compile(r[1], re.I), r[2], re.compile(r[3], re.I) if len(r) > 3 else None) for r in RISKS]


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.;!?])\s+|\n", text) if s.strip()]


def scan(text, skip=()):
    """[(risk id, matched words, rewrite, sentence)] for every risky sentence that isn't a negation."""
    hits = []
    for s in sentences(text):
        for rid, rx, fix, ok in COMPILED:
            if rid in skip:
                continue
            m = rx.search(s)
            if not m or (ok and ok.search(s)):
                continue
            before = s[:m.start()]
            if NEG.search(before[-40:]):  # "never opens the door", "no pen ticks"
                continue
            hits.append((rid, m.group(0), fix, s))
    return hits


def main():
    text = sys.stdin.read() if sys.argv[1:] in ([], ["-"]) else " ".join(sys.argv[1:])
    hits = scan(text)
    for rid, w, fix, s in hits:
        print(f"{rid:20} '{w}'  ->  {fix}\n{'':20} in: {s[:140]}")
    print(f"{len(hits)} risky action(s)" if hits else "no risky actions")


if __name__ == "__main__":
    main()
