You help build a benchmark that checks whether a generated motion of a person really did a task in a
3D kitchen. A program will detect every touch in the motion and list, in time order, when each touch
starts and when it ends, and measure how the kitchen looks at the end. Your answer is what that
program should find if the task is done well. Both are compared event by event, respecting the order
you say matters, and the end conditions are checked on the last frame.

## The task

Cook an egg.

## The kitchen (iTHOR FloorPlan1)

Units are metres, Y is up, the floor is at y = 0.

- `Tomato_1` (Tomato): centre [0.385, 1.134, -0.812], size [0.106, 0.075, 0.11], on StandardIslandHeight
- `Burner` (Burner): centre [0.038, 0.935, -2.372], size [0.203, 0.032, 0.203], on Stove
- `StoveKnob_61f5d5b9` (StoveKnob): centre [0.329, 0.886, -2.183], size [0.073, 0.061, 0.061], on Stove
- `Wine_Bottle_1` (WineBottle): centre [1.0, 1.808, -2.584], size [0.088, 0.325, 0.087], on UpperCabinets, inside UpperCabinets, behind Cabinet_afbfa706
- `Book_1` (Book): centre [-0.155, 1.13, 0.617], size [0.535, 0.062, 0.533], on PaperClutter1
- `Drawer_feba4efa` (Drawer): centre [-0.95, 0.365, -2.353], size [0.48, 0.15, 0.409]
- `StoveKnob_e0c0e452` (StoveKnob): centre [0.484, 0.886, -2.183], size [0.073, 0.061, 0.061], on Stove
- `Drawer_8f754799` (Drawer): centre [1.735, 0.825, 0.205], size [0.433, 0.09, 0.36]
- `bin_1` (GarbageCan): centre [1.938, 0.198, 2.029], size [0.334, 0.6, 0.499]
- `Bowl_1` (Bowl): centre [-0.273, 1.145, -0.753], size [0.187, 0.087, 0.187], on StandardIslandHeight
- `Drawer_f0dcbe39` (Drawer): centre [1.735, 0.275, -0.2], size [0.433, 0.31, 0.4]
- `Toaster_1` (Toaster): centre [1.826, 1.003, 0.134], size [0.337, 0.203, 0.189], on StandardCounterHeightWidth
- `Plate_1` (Plate): centre [-0.956, 1.655, -2.606], size [0.209, 0.015, 0.209], on UpperCabinets, inside UpperCabinets, behind Cabinet_b69a8cbf
- `Cabinet_b69a8cbf` (Cabinet): centre [-0.949, 2.015, -2.437], size [0.474, 0.75, 0.046]
- `StoveKnob_39559252` (StoveKnob): centre [0.022, 0.886, -2.183], size [0.073, 0.061, 0.061], on Stove
- `Cabinet_07bf9f23` (Cabinet): centre [-0.45, 0.495, -2.177], size [0.47, 0.75, 0.046]
- `Mug_1` (Mug): centre [1.773, 0.951, -0.621], size [0.125, 0.103, 0.1], on StandardCounterHeightWidth
- `StandardIslandHeight` (KitchenIsland): centre [0.06, 0.55, -0.005], size [1.124, 1.1, 2.034]
- `Drawer_454fdaaf` (Drawer): centre [1.735, 0.605, -0.2], size [0.433, 0.31, 0.4]
- `Hand_Statue_1` (HandStatue): centre [-1.961, 0.249, -2.5], size [0.381, 0.136, 0.193], on Shelving_Unit_001_1, inside Shelving_Unit_001_1
- `StoveKnob_b57953af` (StoveKnob): centre [0.183, 0.886, -2.183], size [0.073, 0.061, 0.061], on Stove
- `UpperCabinets` (UpperCabinets): centre [0.488, 1.25, -0.549], size [3.425, 2.5, 4.502]
- `Stool_2_1` (Stool2): centre [-0.741, 0.377, 0.568], size [0.534, 0.761, 0.667]
- `Bread_1` (Bread): centre [0.522, 1.17, -0.027], size [0.119, 0.143, 0.277], on StandardIslandHeight
- `Door_1` (Door): centre [-2.4, 1.0, 0.4], size [0.125, 2.0, 0.85]
- `Dish_Sponge_1` (DishSponge): centre [1.938, 0.764, -1.711], size [0.127, 0.025, 0.152], on Sink_41af8f72
- `Burner_3` (Burner): centre [0.463, 0.935, -2.372], size [0.203, 0.032, 0.203], on Stove
- `Dishwasher` (Dishwasher): centre [1.791, 0.448, -0.718], size [0.63, 0.854, 0.613]
- `Kitchen_Faucet_1` (KitchenFaucet): centre [2.073, 1.065, -1.541], size [0.179, 0.317, 0.172]
- `coffee_machine_1` (CoffeeMachine): centre [1.872, 1.118, -0.189], size [0.486, 0.437, 0.286]
- `Soap_Bottle_1` (SoapBottle): centre [1.991, 0.989, -2.032], size [0.067, 0.179, 0.07], on StandardCounterHeightWidth
- `Cabinet_67e9cbea` (Cabinet): centre [1.536, 0.44, 0.205], size [0.046, 0.64, 0.36]
- `Shelving_Unit_001_1` (ShelvingUnit001): centre [-1.751, 0.744, -2.56], size [0.936, 1.488, 0.465]
- `Cabinet_4223545f` (Cabinet): centre [1.527, 0.495, -1.504], size [0.046, 0.75, 0.941]
- `Lettuce_1` (Lettuce): centre [1.805, 0.974, -0.931], size [0.24, 0.149, 0.146], on StandardCounterHeightWidth
- `Drawer_45b02cbc` (Drawer): centre [-0.95, 0.685, -2.353], size [0.48, 0.11, 0.409]
- `Sink_41af8f72` (Sink): centre [1.9, 0.782, -1.499], size [0.547, 0.25, 0.848]
- `Cabinet_41c7fc3b` (Cabinet): centre [-0.45, 2.015, -2.437], size [0.47, 0.75, 0.046]
- `Potato_1` (Potato): centre [1.659, 0.934, -2.152], size [0.083, 0.062, 0.086], on StandardCounterHeightWidth
- `CreditCard_4` (CreditCard): centre [0.464, 1.103, 0.865], size [0.092, 0.001, 0.094], on StandardIslandHeight, inside StandardIslandHeight
- `StandardCounterHeightWidth` (CounterTop): centre [0.487, 0.45, -1.188], size [3.425, 0.9, 3.225]
- `Vase_Flat_2` (VaseFlat): centre [-1.562, 0.592, -2.5], size [0.158, 0.071, 0.158], on Shelving_Unit_001_1, inside Shelving_Unit_001_1
- `Fridge_1` (Fridge): centre [2.016, 0.973, 1.08], size [0.722, 1.963, 1.001]
- `Salt_Shaker_1` (SaltShaker): centre [-0.347, 0.953, -2.567], size [0.054, 0.11, 0.054], on StandardCounterHeightWidth
- `Stove` (Stove): centre [0.25, 0.467, -2.433], size [0.85, 0.934, 0.684]
- `Houseplant_1` (Houseplant): centre [1.999, 1.226, -2.604], size [0.665, 0.647, 0.61]
- `Apple_1` (Apple): centre [0.466, 1.156, 0.476], size [0.099, 0.109, 0.096], on StandardIslandHeight
- `DoorFrame_1` (DoorFrame): centre [-2.397, 1.01, 0.4], size [0.154, 2.02, 0.921]
- `Drawer_814ccbab` (Drawer): centre [-0.95, 0.815, -2.353], size [0.48, 0.11, 0.409]
- `Cabinet_83d77a74` (Cabinet): centre [1.827, 2.015, 0.099], size [0.046, 0.75, 0.581]
- `Pepper_Shaker_1` (PepperShaker): centre [-0.3, 0.955, -2.465], size [0.054, 0.11, 0.054], on StandardCounterHeightWidth
- `Burner_2` (Burner): centre [0.463, 0.935, -2.576], size [0.203, 0.032, 0.203], on Stove
- `Cabinet_afbfa706` (Cabinet): centre [0.958, 2.015, -2.437], size [0.47, 0.75, 0.046]
- `Microwave_1` (Microwave): centre [0.238, 1.864, -2.49], size [0.606, 0.349, 0.425]
- `Cabinet_7d7a3425` (Cabinet): centre [1.1, 0.495, -2.177], size [0.77, 0.75, 0.046]
- `Drawer_51f98f55` (Drawer): centre [1.735, 0.825, -0.2], size [0.433, 0.09, 0.4]
- `ButterKnife_1` (ButterKnife): centre [0.416, 1.103, -0.46], size [0.03, 0.006, 0.27], on StandardIslandHeight, inside StandardIslandHeight
- `Egg_1` (Egg): centre [2.038, 0.813, 1.244], size [0.059, 0.058, 0.074], inside Fridge_1, behind Fridge_1 door
- `Door` (Door): centre [0.2, 1.0, 2.5], size [0.85, 2.0, 0.125]
- `Burner_1` (Burner): centre [0.038, 0.935, -2.576], size [0.203, 0.032, 0.203], on Stove
- `Kettle_1` (Kettle): centre [-1.037, 0.995, -2.595], size [0.203, 0.18, 0.206], on StandardCounterHeightWidth
- `Cup_1` (Cup): centre [-0.371, 1.716, -2.579], size [0.085, 0.142, 0.084], on UpperCabinets, inside UpperCabinets, behind Cabinet_41c7fc3b
- `Paper_Towel_1` (PaperTowel): centre [2.069, 1.007, -0.815], size [0.072, 0.214, 0.06], on StandardCounterHeightWidth
- `DoorFrame` (DoorFrame): centre [0.2, 1.019, 2.45], size [0.921, 2.038, 0.154]
- `Pot_19` (Pot): centre [1.218, 0.925, -2.356], size [0.284, 0.048, 0.223], on StandardCounterHeightWidth
- `Vase_Open_3` (VaseOpen): centre [-1.987, 0.677, -2.487], size [0.195, 0.243, 0.195], on Shelving_Unit_001_1, inside Shelving_Unit_001_1
- `Spatula_1` (Spatula): centre [-0.41, 0.908, -2.405], size [0.11, 0.015, 0.292], on StandardCounterHeightWidth
- `PaperClutter1` (PaperClutter): centre [-0.23, 1.11, 0.753], size [0.309, 0.015, 0.406], on Book_1, inside Book_1
- `Pan_22` (Pan): centre [-0.721, 0.918, -2.489], size [0.244, 0.036, 0.409], on StandardCounterHeightWidth
- `Bottle_1` (Bottle): centre [-1.54, 1.013, -2.54], size [0.111, 0.254, 0.111], on Shelving_Unit_001_1
- `Stool_2_1#2` (Stool2): centre [-0.698, 0.377, -0.512], size [0.591, 0.761, 0.687]
- `Cabinet_64c8b7ce` (Cabinet): centre [1.454, 2.015, -2.439], size [0.482, 0.75, 0.046]
- `Drawer_b7714dd0` (Drawer): centre [-0.95, 0.535, -2.353], size [0.48, 0.15, 0.409]
- `Drawer_14af4910` (Drawer): centre [-0.95, 0.195, -2.353], size [0.48, 0.15, 0.409]
- `Fridge_1 door` (FridgeDoor): centre [1.762, 0.64, 1.081], size [0.175, 1.04, 0.982]

Touching each other already, before anything happens (measured on the meshes, gap of 5 mm or less):

- `Apple_1` and `StandardIslandHeight` (gap 1.7 mm)
- `Book_1` and `StandardIslandHeight` (gap 0.0 mm)
- `Book_1` and `PaperClutter1` (gap 0.0 mm)
- `Bowl_1` and `StandardIslandHeight` (gap 1.0 mm)
- `Bread_1` and `StandardIslandHeight` (gap 0.0 mm)
- `ButterKnife_1` and `StandardIslandHeight` (gap 0.1 mm)
- `CreditCard_4` and `StandardIslandHeight` (gap 2.5 mm)
- `Cup_1` and `UpperCabinets` (gap 0.0 mm)
- `Dish_Sponge_1` and `Sink_41af8f72` (gap 0.0 mm)
- `Egg_1` and `Fridge_1` (gap 0.0 mm)
- `Kettle_1` and `StandardCounterHeightWidth` (gap 4.6 mm)
- `Kitchen_Faucet_1` and `Sink_41af8f72` (gap 0.0 mm)
- `Lettuce_1` and `StandardCounterHeightWidth` (gap 0.0 mm)
- `Mug_1` and `StandardCounterHeightWidth` (gap 0.1 mm)
- `Pan_22` and `StandardCounterHeightWidth` (gap 0.1 mm)
- `PaperClutter1` and `StandardIslandHeight` (gap 2.5 mm)
- `Paper_Towel_1` and `StandardCounterHeightWidth` (gap 0.6 mm)
- `Pepper_Shaker_1` and `StandardCounterHeightWidth` (gap 0.3 mm)
- `Plate_1` and `UpperCabinets` (gap 2.4 mm)
- `Pot_19` and `StandardCounterHeightWidth` (gap 1.1 mm)
- `Potato_1` and `StandardCounterHeightWidth` (gap 2.5 mm)
- `Salt_Shaker_1` and `StandardCounterHeightWidth` (gap 0.0 mm)
- `Soap_Bottle_1` and `StandardCounterHeightWidth` (gap 0.0 mm)
- `Spatula_1` and `StandardCounterHeightWidth` (gap 0.9 mm)
- `Toaster_1` and `StandardCounterHeightWidth` (gap 1.2 mm)
- `Tomato_1` and `StandardIslandHeight` (gap 0.0 mm)
- `Vase_Open_3` and `Shelving_Unit_001_1` (gap 4.6 mm)
- `Wine_Bottle_1` and `UpperCabinets` (gap 0.0 mm)

What can move: small objects can be picked up. Of all doors and drawers, only `Fridge_1 door` opens.
Nothing changes state (no cooking, no cracking): only touches count.

## The objects that matter (chosen by the previous step)

- `Egg_1`: Retrieved from the fridge and placed in the pan to mime cooking.
- `Fridge_1`: The egg initially touches the fridge and stops touching it when retrieved.
- `Fridge_1 door`: Opened to reach the egg.
- `Pan_22`: Picked up and placed on a burner to hold the egg.
- `StandardCounterHeightWidth`: The pan and spatula initially touch this counter and leave it when picked up.
- `Burner`: Supports the pan during the cooking action.
- `StoveKnob_39559252`: Touched to mime operating the stove.
- `Spatula_1`: Picked up to manipulate the egg in the pan, touching the egg and pan.

## What counts as a touch

- A touch is two surfaces meeting (within a few millimetres). It **starts** when they meet and
  **ends** when they part.
- The person's hands are `left_hand` and `right_hand`, separately. Only hands count, not feet or
  the rest of the body.
- Hand touches: grasping an object, pressing or pushing it, holding a door handle. Letting go is an
  end.
- Object touches: an object leaving what it stood on or lay in is an end (the egg lifted off the
  fridge shelf: `Egg_1`–`Fridge_1` ends). An object put down is a start (`Egg_1`–`Pan_22` starts).
- A door and the appliance it belongs to are one object: opening `Fridge_1 door` is not an end of
  `Fridge_1 door`–`Fridge_1`. Write the hand's touches with the door instead.
- Objects inside a closed fridge also touch the fridge's shelf, which is part of `Fridge_1`.

## Your job

### 1. The touch events

Write the touch events in the order they would happen when a careful person does the task the
simple, direct way in this kitchen. Each event has `a`, `b` (ids from the list above, or
`left_hand`/`right_hand`), `type` (`start` or `end`), `after` and a short `why`.
- Use only the objects above and the two hands.
- Pick the hand that makes sense (for example, a hand that holds something cannot also open a door).
- A touch that is already there at the beginning (see the list above) gets no `start`; its first
  event is its `end`.
- Every touch you start should end, unless it is still there when the task is done (the egg lying
  in the pan). The hands are free at the end.
- Do not add touches that are not needed (no wiping, no testing).

`after` says which order matters. It lists the numbers (1 = your first event) of the earlier
events that **must** have happened before this one, because the task cannot be done otherwise:
the egg can leave the shelf only after the door was opened and the hand took the egg. Leave out
events whose order does not matter: a person may close the fridge before or after putting the egg
in the pan, so "close the door" and "egg into the pan" do not list each other. Only earlier
numbers are allowed; links follow through chains (if 3 is after 2 and 2 is after 1, 3 is after 1),
so list only the direct ones. The start and end of the same touch are always in order; you need
not list that. An event that may happen at any time has `after: []`.

### 2. The end state

List the conditions that must hold when the task is done, using only these:
- `touching` a b: the two surfaces touch at the end (a, b: objects or hands).
- `apart` a b: they do not touch at the end.
- `on` a b: a rests on b (b is the surface right under a, and they touch). Use it for where a
  moved object ends up.
- `closed` door: the door is closed at the end (b is ""). `open` door: it is open (b is "").

Write only what the task asks for or what a careful person would leave behind (a fridge door
closed again). Do not write conditions that hold anyway and nothing in the task changes.

Answer with the JSON your output format asks for.
