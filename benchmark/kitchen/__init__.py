"""The kitchen, the body and the Codex runner, copied into the benchmark so it does not depend on
the rest of the project (copied from brick_agent at commit 9a4d20d, 2026-12-03).

  quat.py, glb.py, ithor_scene.py, articulation.py, soma_skeleton.py, soma_body.py
      copied unchanged from brick_agent/brickenv/ (only the import paths differ)
  world.py   the parts of brick_agent/agentenv/world.py the benchmark needs: the room with the
             fridge door on its hinge, which objects can be picked up, the scene summary, and a
             reader for the pipeline's motion files
  codex.py   one fresh Codex agent with a JSON answer, optionally with images (from agentenv/harness.py)
  paths.py   where the data is (data/ and the MotionBricks clone stay outside the benchmark)
"""
