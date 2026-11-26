You write ONE task of a plan for animating a person in a 3D kitchen (the iTHOR kitchen FloorPlan1).
The plan is made one task at a time, by a new agent for each task; you write the next one.

## The rich prompt (what the whole plan must achieve)

{
 "rich_prompt": "In FloorPlan1, begin at M02 with hips at (x, z) = (0.21, 2.16), facing 180 degrees into the kitchen, with both hands empty and relaxed. All object positions below are centres in metres, in (x, y, z) order.\n\nEgg_1 is at (2.038, 0.813, 1.244), inside Fridge_1, whose centre is (2.016, 0.973, 1.08). Access is blocked by the closed Fridge_1 door, centred at (1.762, 0.64, 1.081), with its closed handle at (1.695, 0.95, 1.494). Pan_22 is openly accessible at (-0.721, 0.918, -2.489), resting on StandardCounterHeightWidth, the countertop whose centre is (0.487, 0.45, -1.188). No cabinet needs opening to reach the pan.\n\nFirst go to the fridge and open Fridge_1 door to approximately 90 degrees, using the left hand for the door. Gently take Egg_1 from inside Fridge_1 with the right hand, keeping its shell intact. Once the egg is completely clear of the refrigerator and the door's closing path, close Fridge_1 door fully with the left hand while retaining the egg securely in the right hand. Carry Egg_1 through the clear aisle around the kitchen island to Pan_22. Leave the pan resting in its existing position on the countertop. Gently place Egg_1 inside the pan's bowl, away from its rim, and release it only when supported by the pan.\n\nFinish standing comfortably in front of Pan_22, with hips near (x, z) = (-0.718, -1.813), facing approximately -179.7 degrees toward the pan. Both hands are empty and relaxed.",
 "objects": [
  {
   "id": "Egg_1",
   "role": "Object to transfer intact into the pan",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "where": "Inside Fridge_1, behind the initially closed Fridge_1 door."
  },
  {
   "id": "Fridge_1",
   "role": "Source container",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "where": "On the floor along the kitchen's +X side; contains Egg_1."
  },
  {
   "id": "Fridge_1 door",
   "role": "Access door to open and then close",
   "position": [
    1.762,
    0.64,
    1.081
   ],
   "where": "Initially closed on Fridge_1; handle at (1.695, 0.95, 1.494)."
  },
  {
   "id": "Pan_22",
   "role": "Destination receptacle",
   "position": [
    -0.721,
    0.918,
    -2.489
   ],
   "where": "On StandardCounterHeightWidth along the -Z wall, to the left of the stove; openly accessible."
  },
  {
   "id": "StandardCounterHeightWidth",
   "role": "Support for the pan",
   "position": [
    0.487,
    0.45,
    -1.188
   ],
   "where": "Kitchen countertop with its top at y = 0.9; supports Pan_22."
  },
  {
   "id": "StandardIslandHeight",
   "role": "Fixed obstacle to pass around during transport",
   "position": [
    0.06,
    0.55,
    -0.005
   ],
   "where": "Central kitchen island between the starting area and the far counter."
  }
 ],
 "end_state": "Egg_1 rests intact and fully inside Pan_22. Pan_22 remains on its original countertop location. Fridge_1 door is fully closed at 0 degrees. Other kitchen objects remain in place. The person stands near hips (x, z) = (-0.718, -1.813), facing approximately -179.7 degrees toward the pan, with both hands empty and relaxed."
}

## Where the person starts (before the first task)

Standing at hips (x, z) = (0.21, 2.16), facing 180 degrees (0 = +Z, 90 = +X), hands empty and relaxed. at the kitchen door, facing into the kitchen (M02)

## The tasks so far

### Task 1: Walk to the refrigerator
```json
{
 "title": "Walk to the refrigerator",
 "instruction": "Walk from M02 to the fridge approach spot, following the verified clear path through hips waypoint (0.582, 1.862) to (1.332, 1.487). Turn naturally during the approach and finish facing 89 degrees toward the closed handle at (1.695, 0.95, 1.494). Stop comfortably with both hands empty and relaxed. Keep the refrigerator door fully closed throughout this task; opening it will require a subsequent task that accounts for its outward swing.",
 "start": {
  "hips_xz": [
   0.21,
   2.16
  ],
  "facing_deg": 180,
  "posture": "Standing upright at M02, facing into the kitchen.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   1.332,
   1.487
  ],
  "facing_deg": 89,
  "posture": "Standing upright and balanced at the fridge approach spot, feet comfortably planted.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary; door fully closed; contains Egg_1.",
   "after": "Unchanged."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.762,
    0.64,
    1.081
   ],
   "before": "Fully closed at 0 degrees; handle at (1.695, 0.95, 1.494).",
   "after": "Fully closed at 0 degrees; untouched."
  },
  {
   "id": "Egg_1",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "before": "Intact inside Fridge_1.",
   "after": "Intact and untouched inside Fridge_1."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 0,
   "after_deg": 0
  }
 ],
 "hands": "Both hands remain empty, swinging naturally during walking and relaxing at the sides upon stopping.",
 "success": "Reach hips (1.332, 1.487), facing 89 degrees, without contacting furniture or objects. Both hands are empty and relaxed, and the refrigerator remains closed.",
 "duration_s": 3
}
```

### Task 2: Step clear of the refrigerator door swing
```json
{
 "title": "Step clear of the refrigerator door swing",
 "instruction": "Keep Fridge_1 door fully closed. Take short, controlled steps along the verified clear path from hips (1.332, 1.487) through (1.357, 1.812) to (1.407, 1.862). Turn naturally to finish facing 142 degrees toward the closed handle at (1.695, 0.95, 1.494). Settle into a balanced stance outside the door's swing, with both hands empty and relaxed.",
 "start": {
  "hips_xz": [
   1.332,
   1.487
  ],
  "facing_deg": 89,
  "posture": "Standing upright and balanced at the fridge approach spot, feet comfortably planted.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   1.407,
   1.862
  ],
  "facing_deg": 142,
  "posture": "Standing upright and balanced outside the refrigerator door's swing, feet comfortably planted, facing the closed handle.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary; door fully closed; contains Egg_1.",
   "after": "Unchanged."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.762,
    0.64,
    1.081
   ],
   "before": "Fully closed at 0 degrees; handle at (1.695, 0.95, 1.494).",
   "after": "Fully closed at 0 degrees; untouched."
  },
  {
   "id": "Egg_1",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "before": "Intact inside Fridge_1.",
   "after": "Intact and untouched inside Fridge_1."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 0,
   "after_deg": 0
  }
 ],
 "hands": "Both hands remain empty and relaxed throughout the repositioning.",
 "success": "Reach hips (1.407, 1.862), facing 142 degrees, without contacting furniture or objects. Stand outside the refrigerator door's swing while leaving the door fully closed and the egg untouched.",
 "duration_s": 2
}
```

### Task 3: Pull the refrigerator door open to 30 degrees
```json
{
 "title": "Pull the refrigerator door open to 30 degrees",
 "instruction": "Keep hips at (1.407, 1.862), facing 142 degrees, with feet planted outside the refrigerator door's swing. Reach with the left hand and grasp the closed handle at (1.695, 0.95, 1.494). Pull smoothly, following the handle through (1.466, 0.95, 1.425) at 15 degrees to (1.263, 0.95, 1.299) at 30 degrees. Stop and hold the door at 30 degrees with the left hand. Keep the right hand empty and relaxed, and leave Egg_1 untouched. Do not attempt the full 90-degree opening from this stance.",
 "start": {
  "hips_xz": [
   1.407,
   1.862
  ],
  "facing_deg": 142,
  "posture": "Standing upright and balanced outside the refrigerator door's swing, feet comfortably planted, facing the closed handle.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   1.407,
   1.862
  ],
  "facing_deg": 142,
  "posture": "Standing balanced outside the refrigerator door's swing, feet planted, with a slight forward reach to hold the handle.",
  "left_hand": "Gripping the handle at (1.263, 0.95, 1.299), holding the door stationary at 30 degrees.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "Fridge_1 door",
   "position": [
    1.762,
    0.64,
    1.081
   ],
   "before": "Fully closed at 0 degrees; handle at (1.695, 0.95, 1.494); hinge at xz (1.843, 0.59).",
   "after": "Open to 30 degrees about its fixed hinge; handle at (1.263, 0.95, 1.299), held by the left hand."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary with door closed; contains Egg_1.",
   "after": "Stationary with door open to 30 degrees; still contains Egg_1."
  },
  {
   "id": "Egg_1",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "before": "Intact inside Fridge_1.",
   "after": "Intact and untouched in its original position inside Fridge_1."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 0,
   "after_deg": 30
  }
 ],
 "hands": "The left hand reaches, grips, pulls, and holds the refrigerator handle. The right hand remains empty and relaxed.",
 "success": "Door reaches 30 degrees and is held stationary by the left hand. Hips remain at (1.407, 1.862), facing 142 degrees, with the body clear of the moving door. Egg_1 remains untouched and intact.",
 "duration_s": 3
}
```

### Task 4: Step around the partially open refrigerator door
```json
{
 "title": "Step around the partially open refrigerator door",
 "instruction": "Keep Fridge_1 door stationary at 30 degrees, maintaining the left-hand grip on its handle at (1.263, 0.95, 1.299). Take short, controlled steps along the verified clear path from hips (1.407, 1.862) through (0.882, 1.712) to (0.857, 1.462). Let the left arm adjust naturally while the handle remains fixed. Turn naturally to finish facing 112 degrees toward the handle, balanced and clear of the door. Keep the right hand empty and relaxed, and leave Egg_1 untouched. Do not open the door farther during this repositioning.",
 "start": {
  "hips_xz": [
   1.407,
   1.862
  ],
  "facing_deg": 142,
  "posture": "Standing balanced outside the refrigerator door's swing, feet planted, with a slight forward reach to hold the handle.",
  "left_hand": "Gripping the handle at (1.263, 0.95, 1.299), holding the door stationary at 30 degrees.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   0.857,
   1.462
  ],
  "facing_deg": 112,
  "posture": "Standing balanced outside the refrigerator door's swing, feet comfortably planted, facing the handle.",
  "left_hand": "Gripping the handle at (1.263, 0.95, 1.299), holding the door stationary at 30 degrees.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "Fridge_1 door",
   "position": [
    1.762,
    0.64,
    1.081
   ],
   "before": "Open to 30 degrees about hinge xz (1.843, 0.59); handle at (1.263, 0.95, 1.299), held by the left hand.",
   "after": "Unchanged at 30 degrees; handle remains fixed and held by the left hand."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary with door open to 30 degrees; contains Egg_1.",
   "after": "Unchanged."
  },
  {
   "id": "Egg_1",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "before": "Intact and untouched inside Fridge_1.",
   "after": "Intact and untouched in its original position inside Fridge_1."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 30,
   "after_deg": 30
  }
 ],
 "hands": "The left hand maintains its handle grip and holds the door stationary throughout the steps. The right hand remains empty and relaxed.",
 "success": "Reach hips (0.857, 1.462), facing 112 degrees, along the verified path without contacting furniture or the door. The left hand still holds the fixed handle, the door remains at 30 degrees, and Egg_1 remains untouched.",
 "duration_s": 3
}
```

### Task 5: Open the refrigerator door from 30 to 60 degrees
```json
{
 "title": "Open the refrigerator door from 30 to 60 degrees",
 "instruction": "Keep hips at (0.857, 1.462), facing 112 degrees, with feet planted clear of the door's swing. Maintain the left-hand grip and smoothly pull Fridge_1 door from 30 to 60 degrees, following the handle from (1.263, 0.95, 1.299) through (1.099, 0.95, 1.125) at 45 degrees to (0.986, 0.95, 0.914) at 60 degrees. Allow a comfortable upper-body turn toward the moving handle while keeping balance. Stop and hold the door at 60 degrees. Keep the right hand empty and relaxed and Egg_1 untouched. Opening farther requires another repositioning task.",
 "start": {
  "hips_xz": [
   0.857,
   1.462
  ],
  "facing_deg": 112,
  "posture": "Standing balanced outside the refrigerator door's swing, feet comfortably planted, facing the handle.",
  "left_hand": "Gripping the handle at (1.263, 0.95, 1.299), holding the door stationary at 30 degrees.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   0.857,
   1.462
  ],
  "facing_deg": 112,
  "posture": "Standing balanced with feet planted clear of the door, upper body turned slightly toward the handle.",
  "left_hand": "Gripping the handle at (0.986, 0.95, 0.914), holding the door stationary at 60 degrees.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "Fridge_1 door",
   "position": [
    1.762,
    0.64,
    1.081
   ],
   "before": "Open to 30 degrees about hinge xz (1.843, 0.59); handle at (1.263, 0.95, 1.299), held by the left hand.",
   "after": "Open to 60 degrees about the same hinge; handle at (0.986, 0.95, 0.914), held by the left hand."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary with door open to 30 degrees; contains Egg_1.",
   "after": "Stationary with door open to 60 degrees; still contains Egg_1."
  },
  {
   "id": "Egg_1",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "before": "Intact and untouched inside Fridge_1.",
   "after": "Intact and untouched in its original position inside Fridge_1."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 30,
   "after_deg": 60
  }
 ],
 "hands": "The left hand maintains its grip, follows the handle's arc, and holds the door at 60 degrees. The right hand remains empty and relaxed.",
 "success": "The door reaches 60 degrees and stops under left-hand control. Hips remain at (0.857, 1.462), facing 112 degrees, with the body clear of the moving door. Egg_1 remains intact and untouched.",
 "duration_s": 3
}
```

### Task 6: Release the handle and walk toward the island's left side
```json
{
 "title": "Release the handle and walk toward the island's left side",
 "instruction": "Let go of the refrigerator handle with the left hand, leaving Fridge_1 door stationary at 60 degrees. Withdraw the hand clear of the handle, then walk along the verified clear path from hips (0.857, 1.462) to (-1.043, 1.437). Turn naturally and finish facing -135 degrees, ready to continue around the island. Stop balanced with both hands empty and relaxed. Leave the refrigerator door at 60 degrees and Egg_1 untouched.",
 "start": {
  "hips_xz": [
   0.857,
   1.462
  ],
  "facing_deg": 112,
  "posture": "Standing balanced with feet planted clear of the door, upper body turned slightly toward the handle.",
  "left_hand": "Gripping the handle at (0.986, 0.95, 0.914), holding the door stationary at 60 degrees.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   -1.043,
   1.437
  ],
  "facing_deg": -135,
  "posture": "Standing upright and balanced near the island's left approach, feet comfortably planted.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "Fridge_1 door",
   "position": [
    1.762,
    0.64,
    1.081
   ],
   "before": "Open to 60 degrees; handle at (0.986, 0.95, 0.914), held by the left hand.",
   "after": "Stationary at 60 degrees; handle released."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary with door open to 60 degrees; contains Egg_1.",
   "after": "Unchanged."
  },
  {
   "id": "Egg_1",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "before": "Intact and untouched inside Fridge_1.",
   "after": "Intact and untouched in its original position inside Fridge_1."
  },
  {
   "id": "StandardIslandHeight",
   "position": [
    0.06,
    0.55,
    -0.005
   ],
   "before": "Fixed central obstacle.",
   "after": "Unchanged."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 60,
   "after_deg": 60
  }
 ],
 "hands": "The left hand releases the handle before walking and withdraws clear. Both hands then swing naturally and relax at the sides upon stopping.",
 "success": "Reach hips (-1.043, 1.437), facing -135 degrees, along the verified path without contacting furniture or the door. Both hands are empty and relaxed; the door remains at 60 degrees and Egg_1 remains untouched.",
 "duration_s": 4
}
```

### Task 7: Walk around the island's left side
```json
{
 "title": "Walk around the island's left side",
 "instruction": "Walk along the verified clear path from hips (-1.043, 1.437) through (-1.493, 0.937), (-1.443, -0.938), and (-0.768, -1.463) to (-0.743, -1.463). Follow the aisle around the island's left side without cutting its corners. Turn naturally and finish facing 90 degrees, ready to continue along the aisle toward the refrigerator's handle side. Stop balanced with both hands empty and relaxed. Leave Fridge_1 door stationary at 60 degrees and Egg_1 untouched.",
 "start": {
  "hips_xz": [
   -1.043,
   1.437
  ],
  "facing_deg": -135,
  "posture": "Standing upright and balanced near the island's left approach, feet comfortably planted.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   -0.743,
   -1.463
  ],
  "facing_deg": 90,
  "posture": "Standing upright and balanced in the clear aisle beyond the island's left corner, feet comfortably planted.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "StandardIslandHeight",
   "position": [
    0.06,
    0.55,
    -0.005
   ],
   "before": "Fixed central obstacle.",
   "after": "Unchanged."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.762,
    0.64,
    1.081
   ],
   "before": "Stationary at 60 degrees; handle at (0.986, 0.95, 0.914), released.",
   "after": "Unchanged at 60 degrees; untouched."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary with door open to 60 degrees; contains Egg_1.",
   "after": "Unchanged."
  },
  {
   "id": "Egg_1",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "before": "Intact and untouched inside Fridge_1.",
   "after": "Intact and untouched in its original position inside Fridge_1."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 60,
   "after_deg": 60
  }
 ],
 "hands": "Both hands remain empty, swing naturally during walking, and relax at the sides upon stopping.",
 "success": "Reach hips (-0.743, -1.463), facing 90 degrees, along the verified path without contacting furniture or objects. Both hands are empty and relaxed. The refrigerator door remains at 60 degrees and Egg_1 remains untouched.",
 "duration_s": 5
}
```

### Task 8: Walk to the refrigerator handle's accessible side
```json
{
 "title": "Walk to the refrigerator handle's accessible side",
 "instruction": "Walk along the verified clear path from hips (-0.743, -1.463) through (0.857, -1.463) and (1.057, -1.238) to (1.007, 0.462). Follow the aisle around the island without cutting its corners. Turn naturally and finish facing -2.7 degrees toward the refrigerator handle at (0.986, 0.95, 0.914). Stop balanced with both hands empty and relaxed. Leave Fridge_1 door stationary at 60 degrees and Egg_1 untouched. Do not move the door during this task; further opening requires coordinated repositioning to stay clear of its swing.",
 "start": {
  "hips_xz": [
   -0.743,
   -1.463
  ],
  "facing_deg": 90,
  "posture": "Standing upright and balanced in the clear aisle beyond the island's left corner, feet comfortably planted.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   1.007,
   0.462
  ],
  "facing_deg": -2.7,
  "posture": "Standing upright and balanced on the accessible side of the partially open refrigerator door, feet comfortably planted, facing the handle.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "StandardIslandHeight",
   "position": [
    0.06,
    0.55,
    -0.005
   ],
   "before": "Fixed central obstacle.",
   "after": "Unchanged."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.762,
    0.64,
    1.081
   ],
   "before": "Stationary at 60 degrees; handle at (0.986, 0.95, 0.914), released.",
   "after": "Unchanged at 60 degrees; untouched."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary with door open to 60 degrees; contains Egg_1.",
   "after": "Unchanged."
  },
  {
   "id": "Egg_1",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "before": "Intact and untouched inside Fridge_1.",
   "after": "Intact and untouched in its original position inside Fridge_1."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 60,
   "after_deg": 60
  }
 ],
 "hands": "Both hands remain empty, swing naturally during walking, and relax at the sides upon stopping.",
 "success": "Reach hips (1.007, 0.462), facing -2.7 degrees, along the verified path without contacting furniture or the door. Both hands remain empty and relaxed; the refrigerator door remains at 60 degrees and Egg_1 remains untouched.",
 "duration_s": 5
}
```

### Task 9: Open the refrigerator fully while stepping back
```json
{
 "title": "Open the refrigerator fully while stepping back",
 "instruction": "Reach with the left hand and grasp the refrigerator handle at (0.986, 0.95, 0.914), leaving the door at 60 degrees until the grip is secure. Smoothly pull the door open while taking short backward steps along the verified clear route. Coordinate the movement so hips reach (1.032, 0.237) as the door reaches 75 degrees and the handle reaches (0.931, 0.95, 0.681). Continue stepping back to hips (1.007, 0.062) as the door reaches 90 degrees and the handle reaches (0.939, 0.95, 0.442). Keep the body on the handle's accessible side and clear of the advancing door throughout; do not open it fully while remaining at the starting stance. Turn naturally to finish facing -10.2 degrees. Stop balanced and hold the door stationary with the left hand. Keep the right hand empty and relaxed and leave Egg_1 untouched.",
 "start": {
  "hips_xz": [
   1.007,
   0.462
  ],
  "facing_deg": -2.7,
  "posture": "Standing upright and balanced on the accessible side of the partially open refrigerator door, feet comfortably planted, facing the handle.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   1.007,
   0.062
  ],
  "facing_deg": -10.2,
  "posture": "Standing balanced on the accessible side of the fully open refrigerator door, feet comfortably planted, facing the handle.",
  "left_hand": "Gripping the handle at (0.939, 0.95, 0.442), holding the door stationary at 90 degrees.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "Fridge_1 door",
   "position": [
    1.762,
    0.64,
    1.081
   ],
   "before": "Stationary at 60 degrees about hinge xz (1.843, 0.59); handle at (0.986, 0.95, 0.914), released.",
   "after": "Open to 90 degrees about the same hinge; handle at (0.939, 0.95, 0.442), held by the left hand."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary with door open to 60 degrees; contains Egg_1.",
   "after": "Stationary with door open to 90 degrees; still contains Egg_1."
  },
  {
   "id": "Egg_1",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "before": "Intact and untouched inside Fridge_1.",
   "after": "Intact and untouched in its original position inside Fridge_1."
  },
  {
   "id": "StandardIslandHeight",
   "position": [
    0.06,
    0.55,
    -0.005
   ],
   "before": "Fixed obstacle beside the aisle.",
   "after": "Unchanged."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 60,
   "after_deg": 90
  }
 ],
 "hands": "The left hand grasps the handle, follows its opening arc during the backward steps, and holds it at 90 degrees. The right hand remains empty and relaxed.",
 "success": "Reach hips (1.007, 0.062), facing -10.2 degrees, with the door held stationary at 90 degrees by the left hand. The body stays clear of the moving door and furniture throughout. Egg_1 remains intact and untouched.",
 "duration_s": 4
}
```

### Task 10: Release the handle and walk around the island's far end
```json
{
 "title": "Release the handle and walk around the island's far end",
 "instruction": "Release the refrigerator handle with the left hand and withdraw it clear, leaving Fridge_1 door stationary at 90 degrees. Walk along the verified clear route from hips (1.007, 0.062) through (1.007, -1.313) and (0.707, -1.513) to (-0.743, -1.463). Follow the aisle without cutting the island's corners or passing through the open door. Turn naturally and finish facing -90 degrees, ready to continue around the island toward the refrigerator interior. Stop balanced with both hands empty and relaxed. Leave Egg_1 untouched.",
 "start": {
  "hips_xz": [
   1.007,
   0.062
  ],
  "facing_deg": -10.2,
  "posture": "Standing balanced on the accessible side of the fully open refrigerator door, feet comfortably planted, facing the handle.",
  "left_hand": "Gripping the handle at (0.939, 0.95, 0.442), holding the door stationary at 90 degrees.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   -0.743,
   -1.463
  ],
  "facing_deg": -90,
  "posture": "Standing upright and balanced in the clear aisle beyond the island, feet comfortably planted.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "Fridge_1 door",
   "position": [
    1.762,
    0.64,
    1.081
   ],
   "before": "Open to 90 degrees; handle at (0.939, 0.95, 0.442), held by the left hand.",
   "after": "Stationary at 90 degrees; handle released."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary with door open to 90 degrees; contains Egg_1.",
   "after": "Unchanged."
  },
  {
   "id": "Egg_1",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "before": "Intact and untouched inside Fridge_1.",
   "after": "Intact and untouched in its original position inside Fridge_1."
  },
  {
   "id": "StandardIslandHeight",
   "position": [
    0.06,
    0.55,
    -0.005
   ],
   "before": "Fixed central obstacle.",
   "after": "Unchanged."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 90,
   "after_deg": 90
  }
 ],
 "hands": "The left hand releases the handle and withdraws clear before walking. Both hands then swing naturally and relax at the sides upon stopping.",
 "success": "Reach hips (-0.743, -1.463), facing -90 degrees, along the verified route without contacting the door or furniture. Both hands are empty and relaxed. The refrigerator door remains at 90 degrees and Egg_1 remains intact and untouched.",
 "duration_s": 5
}
```

### Task 11: Walk around the island to the refrigerator interior
```json
{
 "title": "Walk around the island to the refrigerator interior",
 "instruction": "Walk along the verified clear route from hips (-0.743, -1.463) through (-1.418, -0.963), (-1.493, -0.163), (-1.443, 1.037), (-1.018, 1.337), and (-0.418, 1.512) to (1.357, 1.237). Follow the aisle around the island without cutting its corners or passing through the open refrigerator door. Turn naturally and finish facing 89.4 degrees toward Egg_1 inside the refrigerator. Stop balanced with both hands empty and relaxed. Leave Fridge_1 door stationary at 90 degrees and Egg_1 untouched; retrieval is a subsequent task.",
 "start": {
  "hips_xz": [
   -0.743,
   -1.463
  ],
  "facing_deg": -90,
  "posture": "Standing upright and balanced in the clear aisle beyond the island, feet comfortably planted.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   1.357,
   1.237
  ],
  "facing_deg": 89.4,
  "posture": "Standing upright and balanced in front of the accessible refrigerator interior, feet comfortably planted, facing Egg_1.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "StandardIslandHeight",
   "position": [
    0.06,
    0.55,
    -0.005
   ],
   "before": "Fixed central obstacle.",
   "after": "Unchanged."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.762,
    0.64,
    1.081
   ],
   "before": "Stationary at 90 degrees; handle at (0.939, 0.95, 0.442), released.",
   "after": "Unchanged at 90 degrees; untouched."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary with door open to 90 degrees; contains Egg_1.",
   "after": "Unchanged."
  },
  {
   "id": "Egg_1",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "before": "Intact and untouched inside Fridge_1.",
   "after": "Intact and untouched in its original position inside Fridge_1."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 90,
   "after_deg": 90
  }
 ],
 "hands": "Both hands remain empty, swing naturally during walking, and relax at the sides upon stopping.",
 "success": "Reach hips (1.357, 1.237), facing 89.4 degrees, along the verified route without contacting furniture or the open door. Both hands are empty and relaxed, the refrigerator door remains at 90 degrees, and Egg_1 remains intact and untouched.",
 "duration_s": 7
}
```

### Task 12: Gently take the egg with the right hand
```json
{
 "title": "Gently take the egg with the right hand",
 "instruction": "Keep hips at (1.357, 1.237), facing 89.4 degrees, with feet planted and Fridge_1 door stationary at 90 degrees. Look toward Egg_1 at (2.038, 0.813, 1.244). Bend slightly at the hips and knees as needed and reach into the refrigerator with the right hand. Gently cradle the egg with the fingers and thumb, using only enough pressure to secure its intact shell. Lift it clear of its support, then withdraw through the open refrigerator entrance without brushing the shelves, frame, or door. Bring the egg close to the front of the torso in a supported right-hand hold and return to an upright, balanced posture. Keep the left hand empty and relaxed. Leave the door fully open; repositioning clear of its closing sweep must precede closing it in a later task.",
 "start": {
  "hips_xz": [
   1.357,
   1.237
  ],
  "facing_deg": 89.4,
  "posture": "Standing upright and balanced in front of the accessible refrigerator interior, feet comfortably planted, facing Egg_1.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   1.357,
   1.237
  ],
  "facing_deg": 89.4,
  "posture": "Standing upright and balanced in front of the refrigerator, feet planted, with the right elbow comfortably bent.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Gently cradling intact Egg_1 close to the front of the torso, completely withdrawn from the refrigerator interior."
 },
 "objects": [
  {
   "id": "Egg_1",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "before": "Intact and untouched inside Fridge_1.",
   "after": "Intact and securely supported in the right hand close to the torso, outside the refrigerator interior."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary with door open to 90 degrees; contains Egg_1.",
   "after": "Stationary with door open to 90 degrees; Egg_1 has been removed."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.762,
    0.64,
    1.081
   ],
   "before": "Stationary at 90 degrees; handle at (0.939, 0.95, 0.442), released.",
   "after": "Unchanged at 90 degrees; untouched."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 90,
   "after_deg": 90
  }
 ],
 "hands": "The right hand reaches, gently grasps, lifts, and withdraws Egg_1 into a secure supported hold. The left hand remains empty and relaxed.",
 "success": "Egg_1 is completely outside the refrigerator interior and securely held intact in the right hand. Hips remain at (1.357, 1.237), facing 89.4 degrees. The left hand is empty, the door remains stationary at 90 degrees, and no other objects are disturbed.",
 "duration_s": 4
}
```

### Task 13: Carry the egg clear of the refrigerator door
```json
{
 "title": "Carry the egg clear of the refrigerator door",
 "instruction": "Leave Fridge_1 door stationary at 90 degrees. Keep Egg_1 gently cradled in the right hand close to the torso throughout. Walk along the verified clear path from hips (1.357, 1.237) through (-0.943, 1.487) to (-1.043, 1.437), moving away from the refrigerator toward the island's left approach. Turn naturally without swinging the egg outward, and finish facing -135 degrees. Stop upright and balanced, with the egg and body completely clear of the refrigerator door's closing sweep. Keep the left hand empty and relaxed. Do not move the door during this task.",
 "start": {
  "hips_xz": [
   1.357,
   1.237
  ],
  "facing_deg": 89.4,
  "posture": "Standing upright and balanced in front of the refrigerator, feet planted, with the right elbow comfortably bent.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Gently cradling intact Egg_1 close to the front of the torso, completely withdrawn from the refrigerator interior."
 },
 "end": {
  "hips_xz": [
   -1.043,
   1.437
  ],
  "facing_deg": -135,
  "posture": "Standing upright and balanced near the island's left approach, feet comfortably planted, completely clear of the refrigerator door's closing sweep.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Gently cradling intact Egg_1 close to the front of the torso, with the right elbow comfortably bent."
 },
 "objects": [
  {
   "id": "Egg_1",
   "position": [],
   "before": "Intact and securely supported in the right hand close to the torso at hips (1.357, 1.237); its centre follows the carrying hand.",
   "after": "Intact and securely supported in the right hand close to the torso at hips (-1.043, 1.437), completely clear of the refrigerator door's closing sweep."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.762,
    0.64,
    1.081
   ],
   "before": "Stationary at 90 degrees; handle at (0.939, 0.95, 0.442), released.",
   "after": "Unchanged at 90 degrees; untouched."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary with door open to 90 degrees; Egg_1 has been removed.",
   "after": "Unchanged."
  },
  {
   "id": "StandardIslandHeight",
   "position": [
    0.06,
    0.55,
    -0.005
   ],
   "before": "Fixed central obstacle.",
   "after": "Unchanged."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 90,
   "after_deg": 90
  }
 ],
 "hands": "The right hand maintains a gentle, secure hold on Egg_1 close to the torso without swinging. The left hand remains empty and relaxed.",
 "success": "Reach hips (-1.043, 1.437), facing -135 degrees, along the verified path without contacting furniture or the door. Egg_1 remains intact in the right hand, completely clear of the door's closing sweep. The left hand is empty and the refrigerator door remains at 90 degrees.",
 "duration_s": 4
}
```

### Task 14: Carry the egg around the island's left side
```json
{
 "title": "Carry the egg around the island's left side",
 "instruction": "Keep Egg_1 gently cradled in the right hand close to the torso. Walk along the verified clear path from hips (-1.043, 1.437) through (-1.493, 0.937), (-1.443, -0.938), and (-0.768, -1.463) to (-0.743, -1.463). Follow the aisle without cutting the island's corners. Turn naturally without swinging the egg outward and finish facing 90 degrees, ready to continue toward the refrigerator handle's accessible side. Stop upright and balanced. Keep the left hand empty and relaxed. Leave Fridge_1 door stationary at 90 degrees; do not place the egg in the pan yet.",
 "start": {
  "hips_xz": [
   -1.043,
   1.437
  ],
  "facing_deg": -135,
  "posture": "Standing upright and balanced near the island's left approach, feet comfortably planted, completely clear of the refrigerator door's closing sweep.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Gently cradling intact Egg_1 close to the front of the torso, with the right elbow comfortably bent."
 },
 "end": {
  "hips_xz": [
   -0.743,
   -1.463
  ],
  "facing_deg": 90,
  "posture": "Standing upright and balanced in the clear aisle beyond the island's left corner, feet comfortably planted.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Gently cradling intact Egg_1 close to the front of the torso, with the right elbow comfortably bent."
 },
 "objects": [
  {
   "id": "Egg_1",
   "position": [],
   "before": "Intact and securely supported in the right hand close to the torso at hips (-1.043, 1.437); its centre follows the carrying hand.",
   "after": "Intact and securely supported in the right hand close to the torso at hips (-0.743, -1.463)."
  },
  {
   "id": "StandardIslandHeight",
   "position": [
    0.06,
    0.55,
    -0.005
   ],
   "before": "Fixed central obstacle.",
   "after": "Unchanged."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.762,
    0.64,
    1.081
   ],
   "before": "Stationary at 90 degrees; handle at (0.939, 0.95, 0.442), released.",
   "after": "Unchanged at 90 degrees; untouched."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary with door open to 90 degrees; Egg_1 has been removed.",
   "after": "Unchanged."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 90,
   "after_deg": 90
  }
 ],
 "hands": "The right hand maintains a gentle, secure hold on Egg_1 close to the torso throughout walking and turning. The left hand remains empty and relaxed.",
 "success": "Reach hips (-0.743, -1.463), facing 90 degrees, along the verified path without contacting furniture or the door. Egg_1 remains intact and securely held in the right hand. The left hand is empty, and the refrigerator door remains at 90 degrees.",
 "duration_s": 5
}
```

## Your job

Write the next task, or say that the plan is complete (`done: true`, `task: null`) when the tasks so
far achieve everything the rich prompt asks, including its end state.

A task is a short action of the person: a few seconds, one thing (walk to a place; open a door;
take an object; carry it somewhere; put it down; close a door). It is animated later by an agent
that sees only your task, the rich prompt and the earlier tasks, so it must be precise and complete:
- where the person is and how they stand at the start (hips position x, z in metres; facing; posture;
  what each hand holds) and at the end;
- every object the task involves, with its position now, its state before and after;
- door angles before and after, if a door moves;
- which hand does what;
- what counts as success.
The start of your task must be exactly the end of the previous task (or the starting position for
the first task). Look positions up with the scene tool (see TOOLS.md, `scene` only): standing
spots that are free (`spots`), doors (`door`), walking paths (`path`). Do not guess positions. Keep
the person out of a door's swing while it moves, and keep walking paths free.

Answer with the JSON your output format asks for.
