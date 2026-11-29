# Reverse sheet

Every place sheet gets a partner: the same place seen from the other end, made with the approved main sheet as `@image1` (`make.py sheet assets/environments/<place>-reverse/prompts/<place>-reverse-v1.md --ref assets/environments/<place>/<place>-v1.jpg`). Make it right after the main sheet is approved, before any still there, and get it approved the same way.

**Why.** A still only knows what its references show. With the main sheet alone, every shot that looks back toward the camera side of the room (a reverse, a POV of the person at the door, someone sitting on the stairs looking into the hall) invents that wall, and each one invents it differently. In the Bottom Stair ad the hallway reverse decided where the front door, stained glass and coat hooks were for twenty-odd shots; places without one drifted between stills and needed retries.

**Which one goes into a still.** The spec's `facing` field (`prompts.py`): `main` when the camera looks the way the main sheet looks, `reverse` when it looks back, `both` for side-on or close shots where landmarks from both halves show. The clip gets the same sheet(s) as its still.

## How the reverse differs from the main sheet

- Camera turned about 180°: what was behind the main sheet's camera is now in front, and everything that stays visible swaps left and right. Say each swap by landmark ("the stairs now run along the RIGHT wall").
- Describe the wall the main sheet never showed, in the same materials and colours: it is the whole point of this sheet.
- Same time of day and the same light source, seen from its other side (the window that lit faces from behind the camera may now be in frame, backlighting the room).
- Keep the 3/4 view, 16:9 and the empty room of the main sheet.

## JSON (fill from the main sheet's prompt)

```json
{
  "prompt_type": "environment_reverse_angle_reference",
  "objective": "One reverse-angle reference of <place> from @image1, looking from <where> back toward <what was behind the camera>, for reverse shots and POVs.",
  "reference": "@image1 is the approved environment sheet of this exact place. Build the SAME place from the opposite end: a true reverse angle, the camera turned about 180 degrees, so <what was behind the camera> is now in front and everything seen in @image1 swaps left and right.",
  "canvas_and_camera": {
    "output_image_count": 1,
    "aspect_ratio": "16:9 landscape",
    "camera_position": "<where it stands, height>, looking back diagonally toward <landmark>.",
    "view": "True two-point three-quarter angle, two walls receding, floor visible, no wall square to camera.",
    "optics": "Rectilinear 28 mm character, level camera, upright verticals, deep focus."
  },
  "what_we_see": {
    "background": "<the wall @image1 never showed, by landmark, materials and colours>",
    "left": "<what is now on the left, said as a swap: 'the coat hooks, on the right in @image1, are now on the LEFT wall'>",
    "right": "<what is now on the right>"
  },
  "keep_identical_to_image1": "<materials, colours, floor, fixed props that must match>",
  "lighting_and_atmosphere": {
    "time_of_day": "<same as @image1>",
    "primary_source_and_direction": "<the same source, seen from this side>"
  },
  "rendering_and_consistency_locks": ["<the main sheet's style lock, word for word>", "Empty of people and animals. Same place, scale, materials and colours as @image1."],
  "negative_prompt": ["the same view as @image1, a mirrored copy of @image1", "a different room, changed colours or materials", "<the main landmark on its old side>", "people or characters", "fisheye, warped walls, bent verticals", "captions, watermarks, garbled lettering"],
  "final_generation_instruction": "Return one 16:9 reverse angle of the place in @image1, looking back toward <landmark>: <one sentence of the key swaps and the new wall>; empty, upright geometry, deep focus."
}
```

"A mirrored copy of @image1" in the negatives matters: without it the model often flips the main sheet instead of turning around.
