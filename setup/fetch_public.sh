#!/usr/bin/env bash
# Get everything public that the code needs, on a Linux machine (e.g. a GPU node).
# Needs git and git-lfs. Run from the folder that should hold the projects:
#
#     bash fetch_public.sh            # or: PROJECTS=~/projects bash motion-gen/setup/fetch_public.sh
#
# Creates  motion-gen/  (branch motionbrick1), motionbricks/ (with the SOMA model files only)
# and contactopt/. The versions are the ones used on the laptop.
set -euo pipefail
cd "${PROJECTS:-.}"

MOTIONBRICKS_COMMIT=54fc563     # C:\Projects\motionbricks on the laptop
CONTACTOPT_COMMIT=9eeb59a       # C:\Projects\contactopt on the laptop

[[ -d motion-gen ]] || git clone -b motionbrick1 https://github.com/Jankula/motion-gen.git

if [[ ! -d motionbricks ]]; then
  # Skip the large files at clone time, then fetch only the SOMA model (fp32 758 MB, fp16 380 MB).
  GIT_LFS_SKIP_SMUDGE=1 git clone https://github.com/NVlabs/motionbricks.git
  git -C motionbricks checkout -q "$MOTIONBRICKS_COMMIT"
  git -C motionbricks lfs pull --include "motionbricks/assets/onnx/soma/*,tools/onnx/assets/*"
fi

if [[ ! -d contactopt ]]; then
  git clone https://github.com/facebookresearch/ContactOpt.git contactopt     # includes its 5.5 MB checkpoint
  git -C contactopt checkout -q "$CONTACTOPT_COMMIT"
fi

echo
echo "Done. Set these before running (e.g. in ~/.bashrc):"
echo "  export MOTIONBRICKS_ROOT=$(pwd)/motionbricks"
echo "  export CONTACTOPT_DIR=$(pwd)/contactopt"
echo "Then copy the licensed files from the laptop: see motion-gen/setup/README.md, step 2."
