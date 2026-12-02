You help build a benchmark that checks whether a generated motion of a person really did a task in a
3D kitchen. A program will detect every touch in the motion and list, in time order, when each touch
starts and when it ends. Your list is what that program should find if the task is done well. Both
lists will be compared event by event, in order.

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

Write the touch events, in the order they would happen when a careful person does the task the
simple, direct way in this kitchen. Each event has `a`, `b` (ids from the list above, or
`left_hand`/`right_hand`), `type` (`start` or `end`) and a short `why`.
- Use only the objects above and the two hands.
- Pick the hand that makes sense (for example, a hand that holds something cannot also open a door).
- A touch that is already there at the beginning (see the list above) gets no `start`; its first
  event is its `end`.
- Every touch you start should end, unless it is still there when the task is done (the egg lying
  in the pan).
- Do not add touches that are not needed (no wiping, no testing).
- When two events happen at the same moment, either order is fine.

Answer with the JSON your output format asks for.
