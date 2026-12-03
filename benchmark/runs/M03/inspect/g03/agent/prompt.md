You check one grasp in a computer-generated motion of a person in a 3D kitchen. Look at the
close-up pictures and say whether the grasp is good.

## The task the person was given

Cook an egg.

## The grasp

`left_hand` holds `Fridge_1 door` from frame 463 (15.43 s) to frame 567 (18.90 s); the object moved 13 cm with the hand (carried, pulled or pushed). The pictures show frame 472 (15.73 s).

## The pictures

- picture 1: view_1.png
- picture 2: view_2.png
- picture 3: view_3.png
- picture 4: view_4.png

All pictures show the same instant, about 0.3 s after the hand reached the object, when the
hand should be closed on it. They are taken around the point where the hand and the object are
closest, and only the geometry within about 18 cm of that point is drawn. Colours:
- skin colour: the person's body (hand, fingers, wrist);
- orange: the grasped object (Fridge_1 door);
- grey, half transparent: everything else nearby (shelves, counter, other objects).

Each picture names its view. The azimuth goes around the vertical, measured from the side the
hand comes from: 0 looks from behind the hand at the object, 180 from the opposite side (towards
the palm), 90 and 270 from the two sides. Elevation is positive from above, negative from below.
Distance is from the contact point in metres (0.42 for the standard views; smaller is closer).

## The question

Is this a good grasp, one a real person would use to hold or move this object?
- `good`: the hand is on a sensible part (a door's handle, the body of an egg), the object is held
  by fingers and palm from opposite sides (or, for a door handle, hooked so a pull would move it),
  no fingers visibly pass through the object, and the hand shape is natural.
- `bad`: one of these clearly fails, e.g. the palm only rests on top of the object with nothing
  under it, the hand misses the handle, or fingers go through the object.
- `unsure`: the pictures do not let you decide.

Give the `verdict` and a one- or two-sentence `reason` saying what you see.

If the four pictures do not let you decide, you may ask for up to 4 more in `more_views`, each with its `azimuth`, `elevation` and `distance_m`. You then get them and answer again. Leave `more_views` empty if the pictures are enough.

Answer with the JSON your output format asks for.
