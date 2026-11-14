# Glossary

**MotionBricks.** A neural network from NVIDIA (SIGGRAPH 2026) that fills in human motion between poses. It learned from about 700 hours of recorded human motion. It knows nothing about text or about the room; we tell it where the person should go.

**ONNX, ONNX Runtime.** ONNX is a standard file format for a trained network. ONNX Runtime is a small library that runs such files on any computer, also without a graphics card.

**TensorRT.** NVIDIA's library for running networks fast on NVIDIA graphics cards. MotionBricks' official code uses it; this laptop's card is too old for it.

**SOMA, SOMA-X.** NVIDIA's human body model. The skeleton has 77 joints (body, face, fingers). MotionBricks moves 30 of them. SOMA-X adds the body surface (mesh) and body shapes.

**Pose.** The position of the hips and the rotation of every joint at one moment.

**Context.** The last four poses of the person (0.1 s). MotionBricks reads them to know how the person is moving right now.

**Target.** One to four poses the motion should reach. One pose means "arrive here and stop". Four poses also give the speed at arrival, so the person can keep moving.

**Generation.** One run of the network: from the context to the target, 18 to 58 frames (0.6 to 1.9 s) at 30 frames per second. Long motions are chains of generations.

**Token.** Four poses, the unit MotionBricks works in. A generation has 6 to 16 tokens; the network chooses how many.

**Alignment.** Before the network sees the poses, they are turned and moved so the person stands at the origin facing one fixed direction. Afterwards this is undone. It makes the result independent of where in the room the person is.

**Endpoint correction.** Small corrections spread over a generation so it starts exactly at the last context pose and ends exactly at the target.

**Early transition ("Transition Early By").** Moving on to the next target a few frames before reaching the current one, so the person walks through it instead of stopping.

**6D rotation.** A way to store a rotation as the first two columns of its 3×3 rotation matrix (six numbers). Networks learn it more easily than angles.

**Foot contact.** For each heel and toe, the network's confidence (0 to 1) that it is planted on the floor.

**Foot sliding.** A planted foot moving along the floor. Real planted feet hardly move; sliding is a typical flaw of generated motion.

**iTHOR, FloorPlan1.** iTHOR is a set of 120 single-room 3D scenes from the AI2-THOR project. FloorPlan1 is a kitchen. We use the Habitat version (`hssd/ai2thor-hab`), which stores the rooms as plain 3D files.
