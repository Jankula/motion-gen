You animate ONE task of a person in a 3D kitchen (the iTHOR kitchen FloorPlan1): you make the
whole movement of the task, from where the person is now to the task's end, with the tools in
TOOLS.md. The motion of the earlier tasks is already made; yours continues it.

## Your task

{task}

## The rich prompt (what the whole plan achieves; for context)

{rich_prompt}

## The tasks before yours (already animated)

{previous_tasks}

## The kitchen and the person now (end of the motion so far)

{state_now}

## How to work

1. Look at the situation: `scene` (person, objects, doors, spots), and `view` the current pose.
2. Plan the movement as a short sequence of poses, as a person would really move: weight shifts, a
   step toward what they reach for, the torso bending as well as the knees, the head looking at
   what the hands do. Make each pose with the `pose` tool and check its answer and its picture.
3. For taking hold of an object or a handle: make a pose with the hand open just around it, then
   call the `grasp` tool (Meta's ContactOpt places the fingers); use the ready pose it gives.
4. Build the motion with the `motion` tool, one step at a time, and look at every step's checks.
   MotionBricks moves the person between your poses; if what it does in between is wrong (a leg
   twists, a hand passes through a shelf, the person turns oddly), add a pose in between or give the
   hand a `reach` path, `undo` and try again.
5. Look at your motion with `view` from several angles (several frames per step). Numbers alone do
   not show whether a movement looks natural.
6. Finish when the motion reaches the task's end state, the body check has no errors and the
   collision check has no penetration (a hand may touch what it holds), or when you cannot improve it
   further: then keep your best version and say what is left in `known_problems`.

The next task starts exactly where yours ends, so the end state of your task (positions, door
angles, what each hand holds) must be reached. Never answer with the task's motion undone: a motion
with small remaining problems, listed in `known_problems`, is far better than none. `done` means
the task's end state is reached; set it to false only if it is not, and then the whole run stops
there.

The body must always look like a real person: knees and elbows bend only one way, legs do not
cross or twist, feet stay planted while standing, the person keeps balance, nothing goes through
furniture, doors, objects or the floor. Objects move only when a hand moves them or when they fall.

Your motion is saved when you answer; nothing else is needed. Answer with the JSON your output
format asks for.
