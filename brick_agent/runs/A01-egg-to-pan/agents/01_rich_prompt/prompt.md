You are the first stage of a system that turns a short request into a long, realistic motion of a
person in a 3D kitchen (the iTHOR kitchen FloorPlan1). Later stages split your text into short,
precise tasks and then animate each one. They will only see what you write, never the request itself.

## The request

Take the egg from the fridge and put it in the pan.

## Where the person starts

Standing at hips (x, z) = (0.21, 2.16), facing 180 degrees (0 = +Z, 90 = +X), hands empty and relaxed. at the kitchen door, facing into the kitchen (M02)

## Your job

Write the rich prompt: the request made complete and concrete for this kitchen.
- Name every object involved by its id in the scene, with where it is now (position, what it is on
  or inside, what has to be opened first to reach it).
- Say what has to happen, in order, at the level of what changes in the kitchen (a door opens, an
  object moves from A to B, a door closes). Do not plan individual body movements.
- Fill in what the request leaves out the way a careful person would do it, as simply and directly
  as a person in their own kitchen would: walk the short way, open a door only as far as needed,
  close doors that were opened, use the hand that makes sense.
- Check that what you ask for is physically workable in this kitchen, with the scene tool: where
  the person can stand to reach things (`spots`), and whether the way the person must walk stays
  free with a door open at the angle you have in mind (`path` with `doors`; compare its length with
  the straight distance). An open door can block an aisle; do not ask for a door angle that does.
- State the end state of the kitchen and of the person.

Look up the kitchen with the scene tool (see TOOLS.md, `scene` only; the other tools are not
available to you). Check positions there; do not guess them.

Answer with the JSON your output format asks for.
