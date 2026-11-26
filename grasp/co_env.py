"""Import this first: puts the compat layer and the ContactOpt repo on sys.path.

The ContactOpt source in C:\\Projects\\contactopt is used unmodified. Its
missing dependencies (PyTorch3D, PyTorch-Geometric, manopth, Open3D) are
replaced by the pure-PyTorch versions in grasp/contactopt_compat/.
"""
import os
import sys
import warnings

GRASP_DIR = os.path.dirname(os.path.abspath(__file__))
COMPAT_DIR = os.path.join(GRASP_DIR, 'contactopt_compat')
CONTACTOPT_DIR = os.environ.get('CONTACTOPT_DIR', r'C:\Projects\contactopt')
CHECKPOINT = os.path.join(CONTACTOPT_DIR, 'checkpoints', 'deepcontact_checkpoint.pt')

for p in (CONTACTOPT_DIR, COMPAT_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

warnings.filterwarnings('ignore', message='.*torch.cross.*')
warnings.filterwarnings('ignore', category=DeprecationWarning)


def load_deepcontact(device='cpu'):
    import torch
    from contactopt.deepcontact_net import DeepContactNet
    model = DeepContactNet()
    state = torch.load(CHECKPOINT, map_location=device, weights_only=True)
    model.load_state_dict(state, strict=True)       # fails loudly if any layer name/shape differs
    model.to(device).eval()
    return model
