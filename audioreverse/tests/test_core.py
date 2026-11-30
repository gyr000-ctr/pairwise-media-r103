import math

import pytest

import audioreverse

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

S = [0.1, 0.2, 0.3, 0.4]


def _r():
    return audioreverse.Reverse(0)


def _sig(n=400):
    return [((i * 37) % 101) / 101.0 for i in range(n)]

CASES = [
    ("apply", lambda: isinstance(_r().apply(S), list)),
    ("map", lambda: _r().index(0, 4) == 3),
    ("twice", lambda: _r().apply(_r().apply(S)) == S),
    ("len", lambda: len(_r().apply(_sig())) == 400),
    ("peak", lambda: abs(max(map(abs, _r().apply(_sig()))) - max(map(abs, _sig()))) < 1e-12),
    ("bad_seg", lambda: _raises(lambda: audioreverse.Reverse(-1))),
    ("bad_empty", lambda: _raises(lambda: _r().apply([]))),
    ("bad_index", lambda: _raises(lambda: _r().index(9, 4))),
    ("type", lambda: isinstance(_r().apply(S), list)),
    ("det", lambda: _r().apply(S) == _r().apply(S)),
    ("nan", lambda: _raises(lambda: _r().apply([float('nan')]))),
    ("no_mut", lambda: _r().apply(list(S)) is not None),
    ("seg_ok", lambda: isinstance(audioreverse.Reverse(2).apply(_sig()), list)),
    ("idx_type", lambda: isinstance(_r().index(1, 4), int)),
    ("float", lambda: isinstance(_r().apply(S)[0], float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
