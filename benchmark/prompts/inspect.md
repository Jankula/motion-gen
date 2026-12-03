You check one moment of a computer-generated motion of a person in a 3D kitchen. A program found,
from the geometry alone, that a hand and an object touch (or should have touched) at this moment.
You look at close-up pictures and judge whether the hand really does what it should.

## The task the person was given

{request}

## The moment

{moment}

## The pictures

{pictures}

Each picture shows six views of the same instant around the point where the hand and the object
are closest: from four sides, from above and from below. Only the geometry within about 18 cm of
that point is drawn. Colours:
- skin colour: the person's body (hand, fingers, wrist);
- orange: the object of this moment ({object});
- grey, half transparent: everything else nearby (shelves, counter, other objects).
There are pictures from 0.3 s before, at, and 0.3 s after the moment, all from the same place on
the object.

## Questions

Answer each with `ok`, `wrong`, `unsure` or `n/a`, and one short reason saying what you see.
1. `contact`: does the hand actually touch the orange object at the moment (no visible gap)?
   For a missed event: does it come close to touching it?
2. `part`: does it touch a sensible part of the object for what it should do (the handle of a
   door, the body of an egg), not an edge or a random spot?
3. `fingers_inside`: are the fingers outside the object? `wrong` if fingers visibly pass through it.
4. `grip`: if the hand holds or carries the object (see the moment's description), is the object
   enclosed by fingers and palm from opposite sides, so it would not fall? `n/a` if not holding.
5. `hand_shape`: is the hand shape natural for the action (no twisted or overlapping fingers, wrist
   bent within normal range)?
6. `scene`: do the hand and the object stay clear of the grey things (no hand through a shelf)?

Then the overall `verdict` for this moment: `correct` (a person would accept this as the action
described), `incorrect`, or `unsure`, with a one-sentence reason.

If the pictures do not let you decide, you may ask for more views in `more_views` (at most 4):
`time` is `before`, `at` or `after`; `azimuth` in degrees (0 looks from +Z, 90 from +X);
`elevation` in degrees (positive is from above); `distance_m` from the point (0.42 is the default;
smaller is closer). You then get those pictures and answer again. Ask only when it matters; leave
`more_views` empty otherwise.

Answer with the JSON your output format asks for.
