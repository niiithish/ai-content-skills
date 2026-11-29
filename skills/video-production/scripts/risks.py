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

# id, pattern (case-insensitive, matched per sentence), what to do instead
RISKS = [
    ("stairs-two-at-a-time", r"\b(two|2) (stairs|steps) at a time|\btakes? the stairs two|\bbounds? up the stairs",
     "rare footage: 'walks briskly down the full flight, jumps off the last three steps, lands on both feet'"),
    ("door-motion", r"\b(opens|opening|closes|closing|shuts|slams?|pushes|pulls)\b(?! on\b)(?! up on\b)[^.;]{0,30}\b(door|larder|fridge|oven|cupboard|gate|wardrobe)\b"
     r"|\b(door|larder|fridge|oven|cupboard|gate)\b[^.;]{0,15}\b(opens|closes|swings|shuts|slams)\b",
     "doors fail: start with it already open (or off frame) and walk through; use a door sound"),
    ("calendar-action", r"\bcalendar\b[^.;]{0,40}\b(flip|flips|turn|turns|tick|ticks|writ|mark|circle|tear|crosses)"
     r"|\b(flip|flips|turns?|ticks?|marks?|circles?|crosses)\b[^.;]{0,25}\bcalendar",
     "static calendar; a breeze lifts the page corner; a sticky note already on it; wipe-cut between two calendar stills"),
    ("writing", r"\b(writes?|writing|scribbles?|types?|typing|signs? (the|her|his)|ticks? (the|a)\b)",
     "show the mark already made, or one tick at a stated second with the hand already in frame"),
    ("left-hand", r"\bleft hand\b(?!\s*:\s*(?:her|his|their)?\s*right\b)[^.;:]{0,40}\b(holds?|holding|takes?|picks?|lifts?|pours?|taps?|reaches|grabs?|ticks?|carries|waves?|points?)\b",
     "models swap left-hand actions to the right mid-clip: use the right hand and name its frame side"),
    ("left-hand-with", r"\bwith (her|his|their) left hand\b|\bleft-handed\b",
     "models swap left-hand actions to the right mid-clip: use the right hand and name its frame side"),
    ("two-in-one-hand", r"\b(holds?|holding|carr(y|ies|ying))\b\s+(?:a|an|the|her|his|their)\s+\w+(?:\s+\w+)?\s+and\s+(?:a|an|the|her|his|their)\s+\w+[^.;]{0,25}\bin (her|his|their|one) (right |left )?hand\b",
     "one object per hand: put the second one down, or in the other hand"),
    ("hand-off", r"\b(passes|hands (it|her|him|them|the|a|over)|gives (her|him|them|it)|takes it from|handed)\b",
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
    ("in-clip-zoom", r"\b(snap zoom|crash zoom|cuts? to a close|zooms? in to)\b",
     "make the close-up its own still and clip, or punch in on a second piece in the edit"),
    ("eating", r"\b(bites?|chews?|munch(es)?|eats? (the|a|her|his))\b",
     "one bite, or food already half-eaten; repeated bites multiply the food"),
    ("contact", r"\b(hugs?|embraces?|lifts? (her|him)|pulls? (her|him)|drags? (her|him)|carries (her|him)|dances? with|piggy-?back)\b",
     "contact breaks first: a side hug already in place, hands already joined, short and simple"),
    ("big-count", r"\b([6-9]|1\d|twenty|dozens?) (jars|bottles|tubs|people|figures|stairs|steps|pills|softgels|glasses|candles|boxes)\b",
     "counts above five drift: keep it small and say 'exactly N'"),
    ("phone-screen", r"\b(phone|tablet|laptop)\b[^.;]{0,40}\bscreen\b",
     "the screen faces its holder; we see it over the shoulder or filling the frame; quote 2-5 words on it"),
    ("pour", r"\bpours?\b", "keep the glass fully in frame, camera locked, describe the fill second by second"),
]
NEG = re.compile(r"\b(never|no|not|nothing|nobody|don't|doesn't|without|instead of)\b", re.I)
COMPILED = [(rid, re.compile(rx, re.I), fix) for rid, rx, fix in RISKS]


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.;!?])\s+|\n", text) if s.strip()]


def scan(text, skip=()):
    """[(risk id, matched words, rewrite, sentence)] for every risky sentence that isn't a negation."""
    hits = []
    for s in sentences(text):
        for rid, rx, fix in COMPILED:
            if rid in skip:
                continue
            m = rx.search(s)
            if not m:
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
