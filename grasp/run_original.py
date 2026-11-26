"""Run an unmodified ContactOpt script with the compat layer.

    python run_original.py contactopt/run_contactopt.py --split=demo
    python run_original.py contactopt/run_user_demo.py

The script runs with the ContactOpt repo as working directory (it uses relative
paths such as checkpoints/*.pt and data/...). Set SEED to fix all randomness.
"""
import os
import runpy
import sys

import co_env

if __name__ == '__main__':
    import numpy as np
    import torch
    seed = int(os.environ.get('SEED', '0'))
    torch.manual_seed(seed)
    np.random.seed(seed)
    if not torch.cuda.is_available():       # the checkpoint was saved on a GPU; map it to the CPU
        _load = torch.load
        torch.load = lambda f, *a, **k: _load(f, *a, **{'map_location': 'cpu', **k})
    # absolute path: on Windows the DataLoader workers re-run the main script by its path
    script = os.path.abspath(os.path.join(co_env.CONTACTOPT_DIR, sys.argv[1]))
    sys.argv = [script] + sys.argv[2:]
    os.chdir(co_env.CONTACTOPT_DIR)
    runpy.run_path(script, run_name='__main__')
