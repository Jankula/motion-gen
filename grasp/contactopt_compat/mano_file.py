"""Read the official MANO .pkl without chumpy.

The MANO pickles store `shapedirs` as a chumpy object. chumpy does not work on
Python 3.12 / numpy 2, so we unpickle chumpy classes into a stub and rebuild
the plain numpy array from the stored data (`a.x` flattened, indexed by `idxs`).
"""
import os
import pickle
import numpy as np

DEFAULT_MANO_DIR = os.environ.get(
    'MANO_MODELS_DIR', r'C:\Projects\motion-gen\data\mano_v1_2\mano_v1_2\models')


class _ChStub:
    def __init__(self, *a, **k):
        pass

    def __setstate__(self, state):
        self.__dict__.update(state if isinstance(state, dict) else {'state': state})


class _Unpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if module.startswith('chumpy'):
            return _ChStub
        if module == 'scipy.sparse.csc':        # old pickles; avoid the deprecated path
            import scipy.sparse
            return getattr(scipy.sparse, name)
        return super().find_class(module, name)


def _to_array(v):
    if isinstance(v, _ChStub):
        d = v.__dict__
        if 'x' in d:
            return np.asarray(d['x'])
        if 'a' in d and 'idxs' in d:          # chumpy.reordering.Select
            inner = _to_array(d['a'])
            return inner.ravel()[d['idxs']].reshape(d['preferred_shape'])
        raise ValueError('unknown chumpy object with keys %s' % list(d))
    return v


_CACHE = {}


def load_mano(side='right', mano_dir=None):
    mano_dir = mano_dir or DEFAULT_MANO_DIR
    path = os.path.join(mano_dir, 'MANO_%s.pkl' % side.upper())
    if path not in _CACHE:
        with open(path, 'rb') as f:
            raw = _Unpickler(f, encoding='latin1').load()
        out = {k: _to_array(v) for k, v in raw.items() if k != 'J_regressor'}
        out['J_regressor'] = np.asarray(raw['J_regressor'].toarray())
        _CACHE[path] = out
    return _CACHE[path]
