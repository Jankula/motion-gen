You check one moment of a computer-generated motion of a person in a 3D kitchen. A program found,
from the geometry alone, that a hand and an object touch (or should have touched) at this moment.
You look at close-up pictures and judge whether the hand really does what it should.

## The task the person was given

Cook an egg.

## The moment

Detected: `left_hand` starts touching `Fridge_1 door` at frame 463 (15.43 s). During this contact the object moved 13 cm with the hand: the hand holds, carries, pushes or pulls it.

The task's list does not have this contact, but the object moved with the hand, so it is a real action: judge it like a touch the task needs (is it a sensible manipulation of this object?).

Measured at this frame: the hand surface is 6.8 mm from the object surface (0 means touching or overlapping). The detector counts 10 mm or less as touching, so at the first frame of a touch, or the last frame before a release, a gap of up to that size is expected. The same pictures also cover: missed start at frame 464.

## The pictures

- picture 1: before.png
- picture 2: at.png
- picture 3: after.png

Each picture shows six views of the same instant around the point where the hand and the object
are closest: from four sides, from above and from below. Only the geometry within about 18 cm of
that point is drawn. Colours:
- skin colour: the person's body (hand, fingers, wrist);
- orange: the object of this moment (Fridge_1 door);
- grey, half transparent: everything else nearby (shelves, counter, other objects).
There are pictures from 0.3 s before, at, and 0.3 s after the moment, all from the same place on
the object.

## Which pictures to use

A touch is found from distances, so the marked frame is the edge of the contact, not its middle:
- a **start** is the first frame the hand is close enough; the hand is usually still closing.
  Judge contact and grip on the `at` **and** `after` pictures (the hand once it has arrived).
- an **end** is the last frame of the contact; the hand is usually already opening.
  Judge contact and grip on the `before` **and** `at` pictures (the hand while it still held).
- a small gap at `at` (up to the detector's tolerance, see the moment) is not a fault.
- for a missed event, the `at` pictures show the hand's closest approach.

## Questions

Answer each with `ok`, `wrong`, `unsure` or `n/a`, and one short reason saying what you see.
1. `contact`: does the hand touch the orange object in the pictures named above?
   For a missed event: does it come close to touching it?
2. `part`: does it touch a sensible part of the object for what it should do (the handle of a
   door, the body of an egg)? `n/a` for an extra contact.
3. `fingers_inside`: are the fingers outside the object? `wrong` if fingers visibly pass through it.
4. `grip`: if the hand holds or carries the object (see the moment), is the object enclosed by
   fingers and palm from opposite sides, so it would not fall without help? A palm resting on top
   with the object stuck to it is `wrong`. A hook or push on a door handle that moves the door is
   `ok`. `n/a` if not holding.
5. `hand_shape`: is the hand shape natural for the action (no twisted or overlapping fingers, wrist
   bent within normal range)?
6. `scene`: do the hand and the object stay clear of the grey things (no hand through a shelf)?

## Verdict

- For a touch the task needs: `correct` if a person would accept it as the action described
  (contact made, sensible part, a real grip when holding, nothing passing through), `incorrect`
  if any of these clearly fails, `unsure` if you cannot tell.
- For an extra contact (not needed by the task): `correct` if it is a light, harmless brush that a
  real person could make (no fingers through the object, the object not knocked), `incorrect` if
  the hand passes through the object or it is a collision a person would not make.
- For a missed event: `correct` only if the pictures show the action did happen after all (the
  detector was wrong); otherwise `incorrect`.
Give a one-sentence reason.

If the pictures do not let you decide, you may ask for more views in `more_views` (at most 4):
`time` is `before`, `at` or `after`; `azimuth` in degrees (0 looks from +Z, 90 from +X);
`elevation` in degrees (positive is from above); `distance_m` from the point (0.42 is the default;
smaller is closer). You then get those pictures and answer again. Ask only when it matters; leave
`more_views` empty otherwise.

Answer with the JSON your output format asks for.
