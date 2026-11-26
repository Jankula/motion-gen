You write ONE task of a plan for animating a person in a 3D kitchen (the iTHOR kitchen FloorPlan1).
The plan is made one task at a time, by a new agent for each task; you write the next one.

## The rich prompt (what the whole plan must achieve)

{
 "rich_prompt": "In iTHOR FloorPlan1, begin at the kitchen doorway M02 with hips at (x,z)=(0.21,2.16), facing 180\u00b0, hands empty and relaxed. Coordinates are metres, Y up.\n\nRetrieve Egg_1, centred at (2.038,0.813,1.244) inside Fridge_1, behind the initially closed Fridge_1 door. Fridge_1 is centred at (2.016,0.973,1.080). The door's closed handle is at (1.695,0.950,1.494), with hinge at (x,z)=(1.843,0.590). The destination is the bowl of Pan_22, centred at (-0.721,0.918,-2.489), resting on StandardCounterHeightWidth, whose top is at y=0.900. The pan is directly accessible without opening anything.\n\nFirst take the short clear route to the fridge operating area near hips (1.050,1.650), via (0.582,1.862). Open Fridge_1 door with the right hand to approximately 50\u00b0, only far enough to retrieve the egg. Keep clear of its swing. This operating location has checked clearances of at least 0.336 m at the sampled door angles 0\u00b0,15\u00b0,30\u00b0,45\u00b0,50\u00b0.\n\nWith the door held at 50\u00b0, access Egg_1 from the checked standing spot hips (1.382,1.412), facing 104.4\u00b0. This spot has 0.300 m clearance and puts the egg 0.676 m horizontally from the hips. Take the intact egg gently in the left hand and remove it fully from the fridge. Keep it secure while returning to the operating area, then use the free right hand to close Fridge_1 door completely to 0\u00b0. The open-door route between the operating area and egg spot is 0.41 m, essentially its straight distance, with 0.300 m minimum clearance.\n\nClose the fridge before walking toward the pan: the scene checks show that a 50\u00b0 opening obstructs the short fridge-side aisle route. From the operating area, the open-door route to the pan would be 5.77 m versus 3.93 m straight distance. Closing the door restores a checked 4.79 m route with 0.300 m minimum clearance. Carry the egg along that route, down the clear aisle via (1.057,-1.263), then to the pan standing spot at hips (-0.718,-1.863), facing -179.7\u00b0. This spot has 0.300 m clearance and a 0.626 m horizontal reach to the pan.\n\nGently place Egg_1 whole and uncracked inside the bowl of Pan_22, resting on its interior base, and release it once supported. Leave the pan on its counter. Finish standing comfortably at the pan, facing it, with both hands empty and relaxed.",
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
   "where": "Contains Egg_1; access requires opening Fridge_1 door."
  },
  {
   "id": "Fridge_1 door",
   "role": "Access door to open and close",
   "position": [
    1.695,
    0.95,
    1.494
   ],
   "where": "Position identifies its closed handle; hinge is at x=1.843, z=0.590. Initially at 0\u00b0."
  },
  {
   "id": "Pan_22",
   "role": "Destination receptacle",
   "position": [
    -0.721,
    0.918,
    -2.489
   ],
   "where": "On StandardCounterHeightWidth; directly accessible."
  },
  {
   "id": "StandardCounterHeightWidth",
   "role": "Support surface for Pan_22",
   "position": [
    0.487,
    0.45,
    -1.188
   ],
   "where": "Counter assembly supporting the pan; top surface at y=0.900."
  }
 ],
 "end_state": "Egg_1 rests whole and uncracked inside Pan_22. Pan_22 remains on StandardCounterHeightWidth. Fridge_1 door is fully closed at 0\u00b0. The person stands at hips approximately (-0.718,-1.863), facing -179.7\u00b0 toward the pan, hands empty and relaxed."
}

## Where the person starts (before the first task)

Standing at hips (x, z) = (0.21, 2.16), facing 180 degrees (0 = +Z, 90 = +X), hands empty and relaxed. at the kitchen door, facing into the kitchen (M02)

## The tasks so far

### Task 1: Walk to the fridge operating area
```json
{
 "title": "Walk to the fridge operating area",
 "instruction": "Walk from doorway M02 at hips (0.210, 2.160) through (0.582, 1.862) to hips (1.050, 1.650). Turn naturally while walking and finish facing 103.6\u00b0, toward the closed fridge handle. Stop upright with balanced footing, both hands empty and relaxed. Leave the fridge door closed and do not reach for it yet.",
 "start": {
  "hips_xz": [
   0.21,
   2.16
  ],
  "facing_deg": 180,
  "posture": "Standing upright at kitchen doorway M02, arms relaxed.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   1.05,
   1.65
  ],
  "facing_deg": 103.6,
  "posture": "Standing upright with balanced footing in the fridge operating area, arms relaxed.",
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
   "before": "Stationary; contains Egg_1 behind its closed door.",
   "after": "Unchanged; contains Egg_1 behind its closed door."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.695,
    0.95,
    1.494
   ],
   "before": "Fully closed at 0\u00b0; position identifies the handle.",
   "after": "Fully closed at 0\u00b0; handle untouched."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 0,
   "after_deg": 0
  }
 ],
 "hands": "Both hands remain empty, with relaxed fingers and natural arm swing during walking; settle beside the body on stopping.",
 "success": "Reach hips (1.050, 1.650), facing 103.6\u00b0, without contacting furniture or the closed fridge door; finish standing comfortably with both hands empty.",
 "duration_s": 3,
 "plan_after_this_task": [
  "From the operating area, use the right hand to open Fridge_1 door from 0\u00b0 to 50\u00b0, keeping the body clear of its swing; release the handle with the door remaining at 50\u00b0.",
  "With the door remaining at 50\u00b0, walk the checked 0.41 m route to hips (1.382, 1.412), facing 104.4\u00b0, with both hands empty.",
  "Gently grasp Egg_1 at (2.038, 0.813, 1.244) with the left hand and withdraw it fully from the fridge, keeping it whole and secure.",
  "Carry the egg in the left hand along the checked 0.41 m return route to hips (1.050, 1.650), keeping the right hand free and the door at 50\u00b0.",
  "Keep the egg secure in the left hand while using the right hand to close Fridge_1 door completely from 50\u00b0 to 0\u00b0; release the handle.",
  "With the fridge closed, carry the egg along the checked 4.79 m route via (1.057, -1.263) to hips (-0.718, -1.863), finishing facing -179.7\u00b0 toward Pan_22.",
  "Gently lower Egg_1 whole into the bowl of Pan_22 at (-0.721, 0.918, -2.489), release it once supported on the interior base, and finish upright at the same standing spot with both hands empty and relaxed."
 ]
}
```

### Task 2: Open the fridge door to 50°
```json
{
 "title": "Open the fridge door to 50\u00b0",
 "instruction": "Remain at hips (1.050, 1.650), initially facing 103.6\u00b0. Reach with the right hand to the closed fridge handle at (1.695, 0.950, 1.494), using a slight balanced lean if needed, and grasp it. Pull Fridge_1 door smoothly from 0\u00b0 to 50\u00b0, following the handle's curved path around hinge (x,z)=(1.843,0.590). The handle passes approximately through (1.466,0.950,1.425) at 15\u00b0, (1.263,0.950,1.299) at 30\u00b0, and (1.099,0.950,1.125) at 45\u00b0, reaching approximately (1.055,0.950,1.058) at 50\u00b0. Keep hips at the operating spot and feet, torso and left arm clear of the swinging panel; allow a small natural upper-body turn. Stop the door at 50\u00b0, release the handle, and lower the right hand. Leave the door stationary at 50\u00b0. Finish upright, facing 103.6\u00b0, with both hands empty and relaxed. Do not approach or take the egg yet.",
 "start": {
  "hips_xz": [
   1.05,
   1.65
  ],
  "facing_deg": 103.6,
  "posture": "Standing upright with balanced footing in the fridge operating area, arms relaxed.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   1.05,
   1.65
  ],
  "facing_deg": 103.6,
  "posture": "Standing upright with balanced footing in the fridge operating area, arms relaxed.",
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
   "before": "Stationary; contains Egg_1 behind its closed door.",
   "after": "Stationary; contains Egg_1, now accessible through its door opened to 50\u00b0."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.695,
    0.95,
    1.494
   ],
   "before": "Fully closed at 0\u00b0; position identifies its closed handle. Hinge at (x,z)=(1.843,0.590).",
   "after": "Stationary at 50\u00b0 with handle approximately at (1.055,0.950,1.058); released by the right hand."
  },
  {
   "id": "Egg_1",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "before": "Whole and uncracked inside Fridge_1.",
   "after": "Unchanged, whole and uncracked inside Fridge_1; untouched."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 0,
   "after_deg": 50
  }
 ],
 "hands": "Right hand reaches, grasps the handle, guides the door to 50\u00b0, releases, and returns to rest. Left hand stays empty and relaxed, clear of the moving door.",
 "success": "Door remains at 50\u00b0 after handle release. Hips remain at (1.050,1.650), the body stays clear of the door's swing, and both hands finish empty and relaxed. Egg_1 remains untouched inside the fridge.",
 "duration_s": 4.5,
 "plan_after_this_task": [
  "With the door remaining at 50\u00b0, walk the checked 0.41 m route to hips (1.382,1.412), finishing facing 104.4\u00b0 with both hands empty.",
  "Gently grasp Egg_1 at (2.038,0.813,1.244) with the left hand and withdraw it fully from the fridge, keeping it whole and secure.",
  "Carry the egg in the left hand along the checked 0.41 m return route to hips (1.050,1.650), keeping the right hand free and the door at 50\u00b0.",
  "Keep the egg secure in the left hand while using the right hand to close Fridge_1 door completely from 50\u00b0 to 0\u00b0; release the handle.",
  "With the fridge closed, carry the egg along the checked 4.79 m route via (1.057,-1.263) to hips (-0.718,-1.863), finishing facing -179.7\u00b0 toward Pan_22.",
  "Gently lower Egg_1 whole into the bowl of Pan_22 at (-0.721,0.918,-2.489), release it once supported on the interior base, and finish upright at the same standing spot with both hands empty and relaxed."
 ]
}
```

### Task 3: Walk to the egg standing spot
```json
{
 "title": "Walk to the egg standing spot",
 "instruction": "From hips (1.050,1.650), facing 103.6\u00b0, walk the checked short straight route to hips (1.382,1.412), keeping Fridge_1 door stationary at 50\u00b0. Take small natural steps, keeping feet, torso and arms clear of the open panel and fridge. Finish facing 104.4\u00b0 toward Egg_1, upright with balanced footing and both hands empty and relaxed. Do not reach for or touch the egg yet.",
 "start": {
  "hips_xz": [
   1.05,
   1.65
  ],
  "facing_deg": 103.6,
  "posture": "Standing upright with balanced footing in the fridge operating area, arms relaxed.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   1.382,
   1.412
  ],
  "facing_deg": 104.4,
  "posture": "Standing upright with balanced footing at the egg access spot, arms relaxed.",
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
   "before": "Stationary; contains Egg_1, accessible through its door opened to 50\u00b0.",
   "after": "Unchanged; contains Egg_1 with its door remaining at 50\u00b0."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.055,
    0.95,
    1.058
   ],
   "before": "Stationary at 50\u00b0, released; position identifies its approximate current handle location.",
   "after": "Unchanged at 50\u00b0; untouched throughout the walk."
  },
  {
   "id": "Egg_1",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "before": "Whole and uncracked inside Fridge_1.",
   "after": "Unchanged, whole and uncracked inside Fridge_1; untouched."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 50,
   "after_deg": 50
  }
 ],
 "hands": "Both hands remain empty with relaxed fingers and small natural arm movement, clear of the open door; settle beside the body on stopping.",
 "success": "Reach hips (1.382,1.412), facing 104.4\u00b0, without contacting the fridge or open door. Finish balanced with both hands empty. The door remains at 50\u00b0 and Egg_1 remains untouched inside the fridge.",
 "duration_s": 2,
 "plan_after_this_task": [
  "Gently grasp Egg_1 at (2.038,0.813,1.244) with the left hand and withdraw it fully from the fridge, keeping it whole and secure; leave the door at 50\u00b0.",
  "Carry the egg in the left hand along the checked 0.41 m return route to hips (1.050,1.650), keeping the right hand free and the door at 50\u00b0.",
  "Keep the egg secure in the left hand while using the right hand to close Fridge_1 door completely from 50\u00b0 to 0\u00b0; release the handle.",
  "With the fridge closed, carry the egg along the checked 4.79 m route via (1.057,-1.263) to hips (-0.718,-1.863), finishing facing -179.7\u00b0 toward Pan_22.",
  "Gently lower Egg_1 whole into the bowl of Pan_22 at (-0.721,0.918,-2.489), release it once supported on the interior base, and finish upright at the same standing spot with both hands empty and relaxed."
 ]
}
```

### Task 4: Take the egg gently in the left hand
```json
{
 "title": "Take the egg gently in the left hand",
 "instruction": "Remain at hips (1.382,1.412), facing 104.4\u00b0. Look toward Egg_1 at (2.038,0.813,1.244). With balanced footing, soften the knees and lean forward naturally to reach through the fridge opening with the left hand. Gently cradle the egg with the fingers and thumb, using only enough pressure to secure it. Lift it clear of its support, then withdraw the hand and egg through the opening without touching the fridge frame or open door. Bring the egg fully outside the fridge into a comfortable supported hold close in front of the torso, with the left elbow bent, and straighten upright. Keep the right hand empty and clear. Leave Fridge_1 door stationary at 50\u00b0. Do not walk or begin closing the door.",
 "start": {
  "hips_xz": [
   1.382,
   1.412
  ],
  "facing_deg": 104.4,
  "posture": "Standing upright with balanced footing at the egg access spot, arms relaxed.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   1.382,
   1.412
  ],
  "facing_deg": 104.4,
  "posture": "Standing upright with balanced footing at the egg access spot, left elbow bent to support the egg close in front of the torso.",
  "left_hand": "Gently holding Egg_1 whole and uncracked, fully outside the fridge.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "Egg_1",
   "position": [
    2.038,
    0.813,
    1.244
   ],
   "before": "Whole and uncracked, supported inside Fridge_1; position identifies its initial centre.",
   "after": "Whole and uncracked, removed fully from Fridge_1 and securely supported in the left hand close in front of the torso."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary; contains Egg_1 with its door open to 50\u00b0.",
   "after": "Stationary; Egg_1 has been removed, and its door remains open to 50\u00b0."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.055,
    0.95,
    1.058
   ],
   "before": "Stationary at 50\u00b0; position identifies its approximate current handle location.",
   "after": "Unchanged at 50\u00b0; untouched throughout retrieval."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 50,
   "after_deg": 50
  }
 ],
 "hands": "Left hand reaches, gently cradles and lifts Egg_1, then withdraws it into a secure supported hold. Right hand remains empty and relaxed, clear of the fridge and door.",
 "success": "Egg_1 is fully outside the fridge, whole and uncracked, securely held in the left hand. Hips remain at (1.382,1.412), facing 104.4\u00b0, with upright balanced posture. The right hand is empty and the door remains at 50\u00b0.",
 "duration_s": 4.5,
 "plan_after_this_task": [
  "Carry the egg in the left hand along the checked 0.41 m return route to hips (1.050,1.650), finishing facing 103.6\u00b0, with the right hand free and the door at 50\u00b0.",
  "Keep the egg secure in the left hand while using the right hand to close Fridge_1 door completely from 50\u00b0 to 0\u00b0; release the handle.",
  "With the fridge closed, carry the egg along the checked 4.79 m route via (1.057,-1.263) to hips (-0.718,-1.863), finishing facing -179.7\u00b0 toward Pan_22.",
  "Gently lower Egg_1 whole into the bowl of Pan_22 at (-0.721,0.918,-2.489), release it once supported on the interior base, and finish upright at the same standing spot with both hands empty and relaxed."
 ]
}
```

### Task 5: Carry the egg back to the fridge operating area
```json
{
 "title": "Carry the egg back to the fridge operating area",
 "instruction": "From hips (1.382,1.412), facing 104.4\u00b0, take small controlled steps along the checked straight return route to hips (1.050,1.650). Keep Egg_1 gently secured in the left hand close in front of the torso, with the left elbow bent and little arm movement. Keep the egg, feet, torso and arms clear of the fridge and open panel. Keep the right hand empty and free. Leave Fridge_1 door stationary at 50\u00b0. Finish upright with balanced footing, facing 103.6\u00b0, still holding the whole, uncracked egg. Do not reach for the handle or begin closing the door yet.",
 "start": {
  "hips_xz": [
   1.382,
   1.412
  ],
  "facing_deg": 104.4,
  "posture": "Standing upright with balanced footing at the egg access spot, left elbow bent to support the egg close in front of the torso.",
  "left_hand": "Gently holding Egg_1 whole and uncracked, fully outside the fridge.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   1.05,
   1.65
  ],
  "facing_deg": 103.6,
  "posture": "Standing upright with balanced footing in the fridge operating area, left elbow bent to support the egg close in front of the torso.",
  "left_hand": "Gently holding Egg_1 whole and uncracked, fully outside the fridge.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "Egg_1",
   "position": [],
   "before": "Whole and uncracked, supported in the left hand close in front of the torso at hips (1.382,1.412); its current position follows the hand rather than its former fridge coordinates.",
   "after": "Whole and uncracked, still supported in the left hand close in front of the torso at hips (1.050,1.650)."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary; Egg_1 has been removed and its door is open to 50\u00b0.",
   "after": "Unchanged; Egg_1 remains outside and its door remains open to 50\u00b0."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.055,
    0.95,
    1.058
   ],
   "before": "Stationary at 50\u00b0; position identifies its approximate current handle location.",
   "after": "Unchanged at 50\u00b0; untouched throughout the return walk."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 50,
   "after_deg": 50
  }
 ],
 "hands": "Left hand maintains a gentle secure hold on Egg_1 throughout, with the elbow bent and the egg close to the torso. Right hand remains empty and relaxed, clear of the door.",
 "success": "Reach hips (1.050,1.650), facing 103.6\u00b0, balanced and upright, without contacting the fridge or open door. Egg_1 remains whole, uncracked and secure in the left hand. The right hand is empty and the fridge door remains at 50\u00b0.",
 "duration_s": 2.5,
 "plan_after_this_task": [
  "Keep Egg_1 secure in the left hand while using the right hand to close Fridge_1 door completely from 50\u00b0 to 0\u00b0 at the operating spot; release the handle.",
  "With the fridge closed, carry the egg along the checked 4.79 m route via (1.057,-1.263) to hips (-0.718,-1.863), finishing facing -179.7\u00b0 toward Pan_22.",
  "Gently lower Egg_1 whole and uncracked into the bowl of Pan_22 at (-0.721,0.918,-2.489), release it once supported on the interior base, and finish upright at the same standing spot with both hands empty and relaxed."
 ]
}
```

### Task 6: Close the fridge while holding the egg
```json
{
 "title": "Close the fridge while holding the egg",
 "instruction": "Remain at hips (1.050,1.650), initially facing 103.6\u00b0, with Egg_1 gently secured in the left hand close in front of the torso. Reach with the free right hand to the open fridge handle at approximately (1.055,0.950,1.058) and grasp it. Guide Fridge_1 door smoothly closed from 50\u00b0 to 0\u00b0, following the handle's curved path around hinge (x,z)=(1.843,0.590): approximately (1.099,0.950,1.125) at 45\u00b0, (1.263,0.950,1.299) at 30\u00b0, (1.466,0.950,1.425) at 15\u00b0, and (1.695,0.950,1.494) at 0\u00b0. Keep hips at the operating spot with balanced footing; allow a small natural upper-body turn and slight lean as needed. Keep the egg, left arm, torso and feet clear of the moving panel. Maintain the gentle left-hand hold without transferring or squeezing the egg. Close the door fully without slamming, release the handle, and lower the right hand. Finish upright facing 103.6\u00b0, still holding the whole, uncracked egg in the left hand. Do not start walking toward the pan yet.",
 "start": {
  "hips_xz": [
   1.05,
   1.65
  ],
  "facing_deg": 103.6,
  "posture": "Standing upright with balanced footing in the fridge operating area, left elbow bent to support the egg close in front of the torso.",
  "left_hand": "Gently holding Egg_1 whole and uncracked, fully outside the fridge.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   1.05,
   1.65
  ],
  "facing_deg": 103.6,
  "posture": "Standing upright with balanced footing in the fridge operating area, left elbow bent to support the egg close in front of the torso.",
  "left_hand": "Gently holding Egg_1 whole and uncracked, fully outside the fridge.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "Egg_1",
   "position": [],
   "before": "Whole and uncracked, supported in the left hand close in front of the torso at hips (1.050,1.650); its current position follows the hand.",
   "after": "Whole and uncracked, still securely supported in the left hand close in front of the torso, clear of the closed fridge."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary; Egg_1 has been removed and its door is open to 50\u00b0.",
   "after": "Stationary; Egg_1 remains outside and its door is fully closed at 0\u00b0."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.055,
    0.95,
    1.058
   ],
   "before": "Stationary at 50\u00b0; position identifies its approximate current handle location. Hinge at (x,z)=(1.843,0.590).",
   "after": "Fully closed at 0\u00b0, with handle at (1.695,0.950,1.494); released by the right hand."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 50,
   "after_deg": 0
  }
 ],
 "hands": "Left hand maintains a gentle secure hold on Egg_1 throughout, keeping it close to the torso and clear of the panel. Right hand reaches for and grasps the handle, guides the door fully closed, releases it, and returns to rest.",
 "success": "Fridge_1 door remains fully closed at 0\u00b0 after handle release. Hips remain at (1.050,1.650), facing 103.6\u00b0, with upright balanced posture. Egg_1 remains whole, uncracked and secure in the left hand; the right hand finishes empty and relaxed. The body and egg remain clear of the door throughout.",
 "duration_s": 4.5,
 "plan_after_this_task": [
  "With the fridge closed at 0\u00b0, carry Egg_1 securely in the left hand along the checked 4.79 m route via (1.057,-1.263) to hips (-0.718,-1.863), finishing facing -179.7\u00b0 toward Pan_22.",
  "Gently lower Egg_1 whole and uncracked into the bowl of Pan_22 at (-0.721,0.918,-2.489), release it once supported on the interior base, and finish upright at the same standing spot facing the pan with both hands empty and relaxed."
 ]
}
```

### Task 7: Carry the egg to the pan
```json
{
 "title": "Carry the egg to the pan",
 "instruction": "From hips (1.050,1.650), facing 103.6\u00b0, turn naturally into the aisle and carry Egg_1 along the checked 4.79 m route via (1.057,-1.263) to hips (-0.718,-1.863). Keep Fridge_1 door fully closed at 0\u00b0 throughout. Walk smoothly with controlled steps, gently securing the egg in the left hand close in front of the torso with the left elbow bent and little arm movement. Keep the right hand empty with a small natural arm swing. Keep the body and egg clear of furniture along the route. Turn naturally toward Pan_22 as you arrive and finish facing -179.7\u00b0, upright with balanced footing. Stop with the egg still held securely; do not reach toward the pan or release the egg yet.",
 "start": {
  "hips_xz": [
   1.05,
   1.65
  ],
  "facing_deg": 103.6,
  "posture": "Standing upright with balanced footing in the fridge operating area, left elbow bent to support the egg close in front of the torso.",
  "left_hand": "Gently holding Egg_1 whole and uncracked, fully outside the fridge.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   -0.718,
   -1.863
  ],
  "facing_deg": -179.7,
  "posture": "Standing upright with balanced footing at the pan standing spot, left elbow bent to support the egg close in front of the torso.",
  "left_hand": "Gently holding Egg_1 whole and uncracked, fully outside the fridge.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "Egg_1",
   "position": [],
   "before": "Whole and uncracked, securely supported in the left hand close in front of the torso at hips (1.050,1.650); its position follows the hand.",
   "after": "Whole and uncracked, still securely supported in the left hand close in front of the torso at hips (-0.718,-1.863)."
  },
  {
   "id": "Fridge_1",
   "position": [
    2.016,
    0.973,
    1.08
   ],
   "before": "Stationary; Egg_1 has been removed and its door is fully closed at 0\u00b0.",
   "after": "Unchanged; door remains fully closed at 0\u00b0."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.695,
    0.95,
    1.494
   ],
   "before": "Fully closed at 0\u00b0 and released; position identifies its closed handle.",
   "after": "Unchanged, fully closed at 0\u00b0 and untouched."
  },
  {
   "id": "Pan_22",
   "position": [
    -0.721,
    0.918,
    -2.489
   ],
   "before": "Stationary on StandardCounterHeightWidth, directly accessible; Egg_1 is not yet inside.",
   "after": "Unchanged on its counter and untouched; Egg_1 remains in the left hand."
  },
  {
   "id": "StandardCounterHeightWidth",
   "position": [
    0.487,
    0.45,
    -1.188
   ],
   "before": "Stationary counter assembly supporting Pan_22; top at y=0.900.",
   "after": "Unchanged, still supporting Pan_22."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 0,
   "after_deg": 0
  }
 ],
 "hands": "Left hand maintains a gentle secure hold on Egg_1 throughout the walk, with the elbow bent and the egg close to the torso. Right hand remains empty and settles relaxed beside the body on stopping.",
 "success": "Reach hips (-0.718,-1.863), facing -179.7\u00b0 toward Pan_22, upright and balanced without contacting furniture. Egg_1 remains whole, uncracked and secure in the left hand. The right hand is empty, the fridge remains fully closed, and the pan remains untouched on its counter.",
 "duration_s": 8,
 "plan_after_this_task": [
  "From the same standing spot, gently lower Egg_1 with the left hand into the bowl of Pan_22 at (-0.721,0.918,-2.489), release it whole and uncracked once supported on the interior base, then withdraw the hand and finish upright facing -179.7\u00b0 with both hands empty and relaxed."
 ]
}
```

### Task 8: Place the whole egg gently inside the pan
```json
{
 "title": "Place the whole egg gently inside the pan",
 "instruction": "Remain at hips (-0.718,-1.863), facing -179.7\u00b0. Look toward the bowl of Pan_22, centred at (-0.721,0.918,-2.489). With balanced footing, soften the knees and lean forward naturally while extending the left hand, maintaining its gentle hold on Egg_1. Bring the egg above the bowl with enough clearance over the rim, then lower it slowly inside until it rests on the interior base. Keep supporting the egg until the base bears its weight, then gently open the fingers and release it without dropping, cracking or rolling it. Withdraw the left hand upward clear of the rim and back toward the body, straighten upright, and relax both arms beside the body. Keep the right hand empty throughout. Leave the pan stationary on its counter and Fridge_1 door fully closed at 0\u00b0. Finish comfortably at the same hips position and facing, with both hands empty and relaxed.",
 "start": {
  "hips_xz": [
   -0.718,
   -1.863
  ],
  "facing_deg": -179.7,
  "posture": "Standing upright with balanced footing at the pan standing spot, left elbow bent to support the egg close in front of the torso.",
  "left_hand": "Gently holding Egg_1 whole and uncracked, fully outside the fridge.",
  "right_hand": "Empty and relaxed."
 },
 "end": {
  "hips_xz": [
   -0.718,
   -1.863
  ],
  "facing_deg": -179.7,
  "posture": "Standing comfortably upright with balanced footing at the pan standing spot, arms relaxed beside the body.",
  "left_hand": "Empty and relaxed.",
  "right_hand": "Empty and relaxed."
 },
 "objects": [
  {
   "id": "Egg_1",
   "position": [],
   "before": "Whole and uncracked, securely supported in the left hand close in front of the torso; its current position follows the hand.",
   "after": "Whole and uncracked, released and resting securely on the interior base inside the bowl of Pan_22."
  },
  {
   "id": "Pan_22",
   "position": [
    -0.721,
    0.918,
    -2.489
   ],
   "before": "Stationary on StandardCounterHeightWidth; Egg_1 is not yet inside. Rim reaches approximately y=0.936.",
   "after": "Stationary in the same position on StandardCounterHeightWidth, containing Egg_1 on its interior base."
  },
  {
   "id": "StandardCounterHeightWidth",
   "position": [
    0.487,
    0.45,
    -1.188
   ],
   "before": "Stationary counter assembly supporting Pan_22; top at y=0.900.",
   "after": "Unchanged, supporting Pan_22 with Egg_1 inside."
  },
  {
   "id": "Fridge_1 door",
   "position": [
    1.695,
    0.95,
    1.494
   ],
   "before": "Fully closed at 0\u00b0; position identifies its closed handle.",
   "after": "Unchanged, fully closed at 0\u00b0 and untouched."
  }
 ],
 "doors": [
  {
   "id": "Fridge_1 door",
   "before_deg": 0,
   "after_deg": 0
  }
 ],
 "hands": "Left hand gently carries the egg over the rim, lowers it onto the pan's interior base, releases only once supported, then withdraws and relaxes. Right hand remains empty and relaxed.",
 "success": "Egg_1 rests whole and uncracked on the interior base inside Pan_22, with no hand contact remaining. Pan_22 stays on its counter, the fridge door remains fully closed, and the person finishes upright at hips (-0.718,-1.863), facing -179.7\u00b0, with both hands empty and relaxed.",
 "duration_s": 5,
 "plan_after_this_task": []
}
```

## Your job

Write the next task, or say that the plan is complete (`done: true`, `task: null`) when the tasks so
far achieve everything the rich prompt asks, including its end state.

First think the whole rest of the plan through, from where the tasks so far end to the rich prompt's
end state, as a person would do it in their own kitchen: the usual short sequence (walk to a place,
open a door, take an object, close the door, carry the object, put it down), with no detours and
nothing done twice. A request like this takes about 5 to 10 tasks. Then write only the next task
of that plan, and put the rest of the plan, as you see it, in `plan_after_this_task` (one line per
task) for the agent who writes the next task. If an earlier agent left a plan there, follow it
unless you find it does not work; then say why in `reason`.

A task is a short action of the person: a few seconds, one thing. It is animated later by an agent
that sees only your task, the rich prompt and the earlier tasks, so it must be precise and complete:
- where the person is and how they stand at the start (hips position x, z in metres; facing; posture;
  what each hand holds) and at the end;
- every object the task involves, with its position now, its state before and after;
- door angles before and after, if a door moves;
- which hand does what;
- what counts as success.
The start of your task must be exactly the end of the previous task (or the starting position for
the first task).

Check with the scene tool (see TOOLS.md, `scene` only) instead of guessing: free standing spots
(`spots`, with the doors at the angles they will have), the door and its handle at each angle
(`door`), and every walk (`path`, with `doors` as they will be). An open door can block an aisle:
if a walk comes out much longer than the straight distance, the plan is wrong (choose a smaller
door angle, another standing spot or another order), do not walk around it. Keep the person out of
a door's swing while it moves.

Answer with the JSON your output format asks for.
