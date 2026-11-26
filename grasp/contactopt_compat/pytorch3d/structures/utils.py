import torch


def list_to_padded(x, pad_size=None, pad_value=0.0, equisized=False):
    """List of (N_i, C) tensors -> (B, max N_i, C), padded with pad_value."""
    n = max(t.shape[0] for t in x) if pad_size is None else pad_size[0]
    c = x[0].shape[1]
    out = x[0].new_full((len(x), n, c), pad_value)
    for i, t in enumerate(x):
        out[i, :t.shape[0]] = t
    return out
