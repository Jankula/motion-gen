#!/bin/bash
# Long runs, one after another (they would compete for the 4 CPU threads).
cd /c/Projects/motion-gen/grasp
PY=../walking/.venv/Scripts/python.exe
G01=runs/G01-contactopt-ho3d-demo
$PY run_g02.py perturb > runs/G02-contactopt-own-grasps/log_perturb.txt 2>&1
for v in seed1 seed2 radiusnearest_seed0 selfloops_seed0; do
  case $v in
    seed1) export SEED=1 CO_RADIUS_MODE=first CO_PYG_SELF_LOOPS=0;;
    seed2) export SEED=2 CO_RADIUS_MODE=first CO_PYG_SELF_LOOPS=0;;
    radiusnearest_seed0) export SEED=0 CO_RADIUS_MODE=nearest CO_PYG_SELF_LOOPS=0;;
    selfloops_seed0) export SEED=0 CO_RADIUS_MODE=first CO_PYG_SELF_LOOPS=1;;
  esac
  (time $PY run_original.py contactopt/run_contactopt.py --split=demo) > $G01/log_$v.txt 2>&1
  cp /c/Projects/contactopt/data/optimized_demo.pkl $G01/optimized_demo_$v.pkl
done
echo QUEUE DONE
