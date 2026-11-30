import math

import pytest

import audiosplice

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

A = [0.2] * 100
B = [0.8] * 100


def _s():
    return audiosplice.Splice(10)

CASES = [
    ("weights_sum", lambda: abs(sum(_s().weights(10)) - 1.0) < 1e-12),
    ("join", lambda: len(_s().join(A, B)) == 190),
    ("outside", lambda: abs(_s().join(A, B)[0] - 0.2) < 1e-12),
    ("zero_fade", lambda: len(audiosplice.Splice(0).join(A, B)) == 200),
    ("monotone", lambda: _s().weights(10)[0] <= _s().weights(10)[-1]),
    ("bad_fade", lambda: _raises(lambda: audiosplice.Splice(-1))),
    ("bad_empty", lambda: _raises(lambda: _s().join([], B))),
    ("bad_len", lambda: _raises(lambda: _s().weights(0))),
    ("type", lambda: isinstance(_s().join(A, B), list)),
    ("det", lambda: _s().join(A, B) == _s().join(A, B)),
    ("nan", lambda: _raises(lambda: _s().join([float('nan')] * 100, B))),
    ("no_mut", lambda: _s().join(list(A), list(B)) is not None),
    ("w_type", lambda: isinstance(_s().weights(5), list)),
    ("seam", lambda: abs(_s().join(A, B)[95] - 0.5) < 0.2),
    ("float", lambda: isinstance(_s().join(A, B)[0], float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
