"""Shot spec for scripts/prompts.py: every sheet, light preset, still and clip of this video in one place.

Paths are relative to the video folder (../assets/... reaches the client's shared assets).
Retry a shot = add a new row with the next v (keep the old row: newest v wins, old rows are history).
Run `scripts/prompts.py lint` after every edit, then `prompts.py stills` / `prompts.py clips`, then make.py.
"""

STYLE = "pixar-3d"            # pixar-3d | claymation | photoreal | medical-cgi | storybook-2d: sets the still and clip wording
                               # (talking-head, ai-drama, hybrid-ugc use photoreal wording; a sung ad uses its picture style)
                               # a row can override it: style="medical-cgi" for an inner-world shot in a pixar-3d video
ALIAS = {}                     # non-numeric plan ids -> make.py ids, e.g. {"B1a": "56a"} for hook-2 openers

RENDER = ""                    # empty = the style's default render lock; write one only to match an approved look
NEG = []                       # extra still negatives for every shot (sheet layouts, captions, real logos and
                               # extra fingers are always added)

# Every place has a main sheet and a reverse sheet (made from the main one as a reference).
# main/back say what each sheet shows, by landmark, so the still can be placed in the room.
# reverse=False only when no shot ever looks back (a one-shot place, an inner world seen one way).
ENV = {
    "kitchen": dict(sheet="assets/environments/kitchen/kitchen-v1.jpg",
                    reverse="assets/environments/kitchen-reverse/kitchen-reverse-v1.jpg",
                    main="the kitchen seen from the hall door: sink window LEFT, round pine table centre, red fridge RIGHT",
                    back="the same kitchen seen from the sink: hall door centre, larder LEFT, fridge now on the LEFT edge"),
}

# look = what must never drift (goes in references); identity = one-line lock for the prompt's identity list
# voice = how the clip prompt names the speaker; names = words in a scene that mean this character
# an outfit is its own key with its own sheet (e.g. "jo-tired": dict(sheet=".../jo-tired-pj-v1.jpg", names=["tired jo"], ...))
CHAR = {
    "jo": dict(sheet="assets/characters/jo/jo-v1.jpg", names=["jo"],
               look="Jo's exact face, freckles, hazel eyes, chestnut bun, silver studs and outfit",
               identity="Jo, 46, white British, round warm face, chestnut hair in a bun",
               voice="a warm northern British woman in her mid-forties"),
}

PROP = {
    # "sachet": dict(sheet="../video-2/assets/props/sachet/sachet-v1.jpg", look="the exact sachet: colours and printed label"),
}

LIGHT = {
    "morning": "Gentle morning sun through the window on the left as we see it; warm key on faces, soft fill, no harsh shadows.",
}

# facing: where the camera looks in that place -> which env sheet goes in (main / reverse / both).
# prior: earlier still(s) for continuity ("22a" newest, "22a@3" a version). prior_keep="framing" only for an edit of that still.
# extra: more reference images (paths). hero=True: a one-shot place with no sheet, its still is its own look reference
# (give it extra=[an approved still] so it keeps the series look). objective: replaces the auto one-line goal.
STILLS = [
    dict(id="1a", v=1, env="kitchen", facing="main", chars=["jo"], props=[], light="morning",
         scene="Tired Jo stands at the sink window holding a mug in her right hand (on the left of the frame as we see it).",
         cam="Medium shot at eye height from the hall door, Jo on the left third.", neg=[]),
    # dict(id="1b", v=1, env="kitchen", facing="reverse", chars=["jo"], prior="1a", ...),
]

# action: the beats of the clip, before and after the still's moment ("0-2 s ... 2-5 s ...").
# says: (who, "line", how) with how = says | sings | phone | off.   merge: plan shots this clip also covers.
# dur: only to force a length (lint refuses one shorter than the slot + head-room). still: "1a@2" to pin a still version.
CLIPS = [
    dict(id="1a", v=1, action="0-2 s she lifts the mug and sips; 2-5 s she lowers it and sighs, looking out of the window.",
         cam="a slow push-in"),
]
