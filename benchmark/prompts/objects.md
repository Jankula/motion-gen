You help build a benchmark that checks whether a generated motion of a person really did a task in a
3D kitchen. Later, a program will detect every touch in the motion (a hand touching an object, or two
objects touching). Only touches between the objects you choose here will be counted, so choose
carefully.

## The task

{request}

## The kitchen (iTHOR FloorPlan1)

Units are metres, Y is up, the floor is at y = 0. For each object: its id, category, centre, size,
and for small objects what it stands `on`, what it is `inside`, and what it is `behind` (a door that
must be opened first).

{scene}

Touching each other already, before anything happens (measured on the meshes, gap of 5 mm or less):

{initial}

What can move in this kitchen:
- Small objects can be picked up: {movable}.
- Of all doors and drawers, only `Fridge_1 door` (the fridge's lower door) opens. Cabinet doors,
  drawers, the microwave, the dishwasher and the oven stay shut.
- Nothing changes state: the stove does not turn on, an egg does not crack or cook. The benchmark
  only looks at touches.

## Your job

List every object that a person doing this task in this kitchen would touch, or that an object
they move would touch or stop touching. Include:
- the objects the person handles (picks up, carries, puts down, opens, closes, presses);
- what a moved object stands on or lies in before it is moved (it stops touching it), and what it
  ends up on or in (it starts touching it);
- the door to open to reach something.

Do not include objects that are only nearby, walked past, or looked at. Use only the ids listed
above, exactly as written. If something the task would need does not exist in this kitchen (for
example an egg carton), leave it out and say so in `notes`.

Answer with the JSON your output format asks for: for each object, its id and one short sentence
on why it is needed.
