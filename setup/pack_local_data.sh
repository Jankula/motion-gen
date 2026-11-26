#!/usr/bin/env bash
# Pack the model and data files that are NOT in git into one archive, to copy to another machine
# (e.g. a GPU node). Run on the laptop, in Git Bash, from the repository root:
#
#     bash setup/pack_local_data.sh                 # SMPL-X neutral only (about 200 MB)
#     ALL_SMPLX=1 bash setup/pack_local_data.sh     # all SMPL-X genders, npz + pkl (about 2.1 GB)
#
# Writes ../motion-gen-data.tar (outside the repository, so it can never be committed).
# SMPL-X and MANO are licensed to you personally for research: copy them only to machines you
# use yourself, keep them private (chmod 700) and never commit or share them.
set -euo pipefail
cd "$(dirname "$0")/.."

files=(
  data/mano_v1_2/mano_v1_2/LICENSE.txt
  data/mano_v1_2/mano_v1_2/__init__.py
  data/mano_v1_2/mano_v1_2/models/MANO_LEFT.pkl
  data/mano_v1_2/mano_v1_2/models/MANO_RIGHT.pkl
  data/mano_v1_2/mano_v1_2/models/LICENSE.txt
  data/mano_v1_2/mano_v1_2/models/info.txt
  data/mano_v1_2/mano_v1_2/webuser
  data/soma-x
  data/ithor
  grasp/objects
)
if [[ "${ALL_SMPLX:-0}" == "1" ]]; then
  files+=(models_smplx_v1_1/models/smplx/SMPLX_NEUTRAL.npz models_smplx_v1_1/models/smplx/SMPLX_FEMALE.npz
          models_smplx_v1_1/models/smplx/SMPLX_MALE.npz models_smplx_v1_1/models/smplx/SMPLX_NEUTRAL.pkl
          models_smplx_v1_1/models/smplx/SMPLX_FEMALE.pkl models_smplx_v1_1/models/smplx/SMPLX_MALE.pkl)
else
  files+=(models_smplx_v1_1/models/smplx/SMPLX_NEUTRAL.npz)
fi

for f in "${files[@]}"; do
  [[ -e "$f" ]] || { echo "missing: $f" >&2; exit 1; }
done
out=../motion-gen-data.tar
tar -cf "$out" "${files[@]}"
echo "written $(cd .. && pwd)/motion-gen-data.tar ($(du -h "$out" | cut -f1))"
echo "copy it:  scp ../motion-gen-data.tar <user>@<node>:~/"
echo "unpack on the node, in the motion-gen folder:  tar -xf ~/motion-gen-data.tar && chmod -R go-rwx data models_smplx_v1_1"
