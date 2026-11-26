You write ONE task of a plan for animating a person in a 3D kitchen (the iTHOR kitchen FloorPlan1).
The plan is made one task at a time, by a new agent for each task; you write the next one.

## The rich prompt (what the whole plan must achieve)

{rich_prompt}

## Where the person starts (before the first task)

{start}

## The tasks so far

{previous_tasks}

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
