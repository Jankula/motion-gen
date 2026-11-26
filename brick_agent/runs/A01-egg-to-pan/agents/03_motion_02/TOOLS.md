# Tools

Call a tool from your workspace (the folder you start in) with the shell:

```
& "C:\Projects\motion-gen\walking\.venv\Scripts\python.exe" "C:\Projects\motion-gen\brick_agent\agentenv\tool.py" <tool> <request.json>
```

Use these two full paths exactly as written. Write the request as a JSON file in your workspace
first (inline JSON also works but is hard to quote in PowerShell). The answer is printed as JSON:
`{"ok": true, "result": {...}, "seconds": ...}` or `{"ok": false, "error": "..."}`.
Pictures are written to `images/`; open them with your image viewer to look at them.

Units: metres and degrees. The room is Y up; the floor is at y = 0. A facing angle of 0 means
the person faces +Z, 90 means +X, -90 means -X, 180 means -Z. "Left" and "Right" are the person's own.

## scene: what is where (all agents)

```json
{"query": "objects", "match": "egg"}
{"query": "object", "id": "Egg_1"}
{"query": "spots", "for": "Egg_1", "doors": {"Fridge_1 door": 60}}
{"query": "spots", "point": [1.9, 0.9, 1.2]}
{"query": "clearance", "xz": [1.2, 1.4]}
{"query": "path", "from_xz": [0.2, 2.1], "to_xz": [1.3, 1.6]}
{"query": "door", "id": "Fridge_1 door"}
{"query": "person"}
```

- `objects`: id, category, centre, size, and `on` / `inside` / `behind` (what holds it, and a door to open first).
- `spots`: free standing spots (hips position and facing) to work at an object or point, with doors at the given angles.
- `door`: the hinge, the handle position at several opening angles, which way the front face points.
- `person`: (motion agents) where the person is at the end of the motion so far, the hands, what they hold.

## pose: make a whole-body pose (motion agents)

```json
{
  "name": "reach_handle",
  "base": "current",
  "stance": {"hips_xz": [1.15, 1.75], "facing_deg": 90},
  "feet": {"Left": {"forward": 0.15, "left": 0.0, "turn_deg": 10, "lift": 0.0}},
  "hands": {"Right": {"palm_centre": [1.66, 0.95, 1.49], "palm_facing": [0, 0, -1], "fingers_pointing": [1, 0, 0],
                      "elbow_swivel_deg": 0}},
  "joint_angles": {"spine_flexion": 20, "knee_flexion.Left": 30},
  "look_at": [1.7, 0.95, 1.5],
  "doors": {"Fridge_1 door": 0},
  "view": ["front", "right", "hand_right"]
}
```

- `base`: the pose to start from: `"current"` (end of the motion so far, or of your last step),
  `"standing"`, or the name of a pose you made.
- `stance` (optional): put the base pose's hips at `hips_xz`, facing `facing_deg`. Without it the
  feet stay where the base pose has them.
- `feet` (optional): move a foot from where the stance puts it: `forward`/`left` in metres
  (relative to the hips' facing), `turn_deg` (toes turned to the left), `lift` (up, metres),
  `toe_down_deg`. A step forward with one foot helps to reach far and looks natural.
- `hands` (optional): where a palm goes: `palm_centre` (the middle of the palm, on the skin),
  `palm_facing` (out of the palm), `fingers_pointing` (wrist to finger tips). Or
  `{"grasp": "<grasp name>"}` from the grasp tool. `elbow_swivel_deg` turns the elbow about the
  shoulder-hand line (positive: up and out). A hand not named keeps its place in the base pose.
- `joint_angles` (optional): angles with the names the body check reports (below), e.g.
  `spine_flexion` (bend forward), `spine_rotation`, `neck_flexion`, `hip_flexion.Left`,
  `knee_flexion.Right`, `shoulder_flexion.Left`, `elbow_flexion.Left`, `wrist_flexion.Right`.
  Torso angles are goals for the solver; a hip or knee angle frees that leg from its foot spot.
- `look_at` (optional): the head turns toward this point.
- `doors` (optional): door angles to check the pose against (default: as they are now).
- `view` (optional): render the pose from these views at once.

The solver moves hips, spine and collarbones as little as needed; arms and legs are solved exactly,
knees and elbows bend only as real ones do. The answer gives: how far the palm misses
(`palm_centre_error_cm`), balance, the body check, the collision check and all joint angles.

## motion: build the motion of your task, step by step (motion agents)

```json
{"action": "add", "step": {"type": "walk", "label": "walk to the fridge", "walk": {"to_xz": [1.15, 1.75], "facing_deg": 90}}}
{"action": "add", "step": {"type": "pose", "label": "reach for the handle", "pose": "reach_handle", "seconds": 1.0,
                           "hands": {"Right": {"do": "reach"}}}}
{"action": "add", "step": {"type": "hold", "label": "close the hand on the handle", "seconds": 0.6,
                           "hands": {"Right": "stay"}, "fingers": {"Right": {"close": "handle_grip"}}}}
{"action": "add", "step": {"type": "pose", "label": "pull the door open", "pose": "door_open_45",
                           "hands": {"Right": {"do": "door", "door": "Fridge_1 door", "to_deg": 45}}}}
{"action": "add", "step": {"type": "hold", "label": "let go", "hands": {"Right": "stay"}, "fingers": {"Right": "open"}}}
{"action": "add", "step": {"type": "hold", "label": "take the egg", "hands": {"Left": "stay"}, "fingers": {"Left": {"close": "egg_grip"}},
                           "events": [{"grasp": "Egg_1", "hand": "Left"}]}}
{"action": "add", "step": {"type": "pose", "label": "put it down", "pose": "egg_in_pan",
                           "events": [{"release": "Egg_1", "hand": "Left"}]}}
{"action": "add", "step": {"type": "hold", "label": "door swings shut", "events": [{"swing": {"door": "Fridge_1 door", "to_deg": 0, "seconds": 0.5}}]}}
{"action": "undo", "steps": 1}
{"action": "show"}
{"action": "check", "check_every": 2}
```

Step types:
- `pose`: MotionBricks (a motion model learned from real people) moves the person from where they
  are to the named pose, in 0.6 to 1.9 s (`seconds` picks the length). Everything in between is
  MotionBricks'. For a long or complex movement, give several poses in a row: the motion is only as
  good as the poses you give it.
- `walk`: walks along a path planned around the furniture and the doors (as they stand), stops at
  `to_xz` facing `facing_deg`; `via` adds points to pass through.
- `hold`: keeps the last pose for `seconds` (0.6 s each).

Hands per step (`hands`; default: `free`, or `carry` for a hand that holds something):
- `free`: as MotionBricks moves them; `stay`: stays where it is in the room;
- `reach`: travels on straight lines (through optional `via` points) to where the step's pose puts it;
- `carry`: keeps its place in front of the chest; `door`: holds the handle, the door turns with it to `to_deg`.

Pulling or pushing a door (`door`): the hand stays on the handle as it moves along its arc (the
`door` query gives the handle at each angle). The tool itself chooses, frame by frame, how the hand
turns around the vertical handle bar and where the elbow points, to keep the shoulder, elbow and
wrist inside their limits; you choose the body. So:
- Make the step's target pose with that hand at the handle where it is at `to_deg` (pose tool:
  `palm_centre` at the handle there). If it is not, the answer warns how far it is, and the arm is
  pulled to the handle anyway.
- The handle moves sideways a long way (for the fridge, about 0.6 m between 0 and 50 degrees). The
  body has to go with it: turn the chest and the feet toward where the handle goes, step back or
  aside, or pull in two parts with a pose in between. An arm pulled across the chest shows up as
  `shoulder_abduction` errors; then the body is placed or turned badly, not the arm.
- The answer's `processing.hands` shows for a door step `best_arm_beyond_limits_deg` (how far even
  the best arm is beyond a limit; 0 is good), and `processing.warnings` says what to change.
Fingers per step (`fingers`): `{"close": "<grasp name>"}`, `"open"`, or `"keep"`.
Events: `{"grasp": object, "hand": side}` (the object goes with the hand from the end of the step),
`{"release": object, "hand": side}` (let go at the start of the step; it drops onto what is below),
`{"swing": {"door", "to_deg", "seconds"}}` (a door let go of swings to that angle).

Every `add` answers with the new step's frames, how the hands were placed, and the body check and
collision check of the new frames (every 3rd frame). Fix problems before going on: `undo` the
step, change the pose (or add a pose in between), and add it again.

## grasp: make a grasp with ContactOpt (motion agents)

```json
{"name": "egg_grip", "object": "Egg_1", "hand": "Left", "pose": "egg_reach", "restarts": 4}
```

Make a pose (`pose` tool) with the hand open around or against the object where it should take
hold: the palm a few centimetres from the object, the fingers pointing past it. The grasp tool
fits Meta's ContactOpt hand model to that hand, lets ContactOpt place the hand and fingers so they
touch the object where hands touch such objects, without going in, and fits our hand back. It
answers with the grasp's name, a ready whole-body pose `"<pose>+<grasp>"`, how far each finger is
from the object, and a close-up picture. Use the grasp in later poses (`{"grasp": name}`) and in
motion steps (`fingers: {"close": name}`). Takes about a minute.

## body_check: does the body stay within what a human body does (motion agents)

```json
{"pose": "reach_handle"}
{"frames": [0, 120]}
```

Joint angles measured from a relaxed standing pose: hips, knees, ankles, spine, neck, shoulders,
elbows, forearms, wrists, and feet turned against the pelvis (`toe_out`). Errors: beyond the normal
human range (widened to all real recordings); also legs crossed, legs or forearm and torso passing
through each other. Warnings: beyond what MotionBricks' real recordings reach, and joints turning
faster than any recording (a jerk or a flip). Each problem names the frames and the step.

## collision_check: does the body go into anything (motion agents)

```json
{"pose": "reach_handle"}
{"frames": [0, 120], "every": 1}
```

The body against furniture, walls, the floor, the doors and the objects, as DyCraft measures it
(penetration of 5 mm or more): which thing, which body part, how deep, which frames and step.
A hand holding an object may touch it.

## view: look at the person (motion agents)

```json
{"pose": "reach_handle", "views": ["front", "right", "hand_right"]}
{"frames": [10, 40, 70], "views": ["left"]}
{"step": "pull the door open", "views": ["front", "top"]}
{"pose": "reach_handle", "views": ["custom"], "camera": {"position": [0.5, 1.6, 1.0], "look_at": [1.6, 1.0, 1.4], "fov": 50}}
```

Views: `front`, `back`, `left`, `right`, `front_left`, `front_right`, `back_left`, `back_right`
(around the person, at their own left and right), `top`, `feet`, `hand_left`, `hand_right`
(close-ups), or `custom`. Furniture between the camera and the person is drawn see-through. Up to
six frames; all tiles go into one picture in `images/`. Look at your motion: the numbers do not
tell you whether it looks natural.
