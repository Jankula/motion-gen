You help build a benchmark that checks whether a generated motion of a person really did a task in a
3D kitchen. A program will detect every touch in the motion and list, in time order, when each touch
starts and when it ends, and measure how the kitchen looks at the end. Your answer is what that
program should find if the task is done well. Both are compared event by event, respecting the order
you say matters, and the end conditions are checked on the last frame.

## The task

{request}

## The kitchen (iTHOR FloorPlan1)

Units are metres, Y is up, the floor is at y = 0.

{scene}

Touching each other already, before anything happens (measured on the meshes, gap of 5 mm or less):

{initial}

What can move: small objects can be picked up. Of all doors and drawers, only `Fridge_1 door` opens.
Nothing changes state (no cooking, no cracking): only touches count.

## The objects that matter (chosen by the previous step)

{objects}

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
