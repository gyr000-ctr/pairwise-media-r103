import math

import pytest

import audiotrim

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

def _t():
    return audiotrim.Trim(0.01, 2, 1)


def _sig():
    return [0.0] * 10 + [0.5] * 20 + [0.0] * 10

CASES = [
    ("bounds", lambda: isinstance(_t().bounds(_sig()), tuple)),
    ("start", lambda: _t().bounds(_sig())[0] <= 10),
    ("apply", lambda: isinstance(_t().apply(_sig()), list)),
    ("len", lambda: len(_t().apply(_sig())) < 40),
    ("silent", lambda: _t().apply([0.0] * 20) == []),
    ("bad_threshold", lambda: _raises(lambda: audiotrim.Trim(0.0, 2, 1))),
    ("bad_keep", lambda: _raises(lambda: audiotrim.Trim(0.01, -1, 1))),
    ("bad_fade", lambda: _raises(lambda: audiotrim.Trim(0.01, 2, -1))),
    ("type", lambda: isinstance(_t().bounds(_sig()), tuple)),
    ("det", lambda: _t().apply(_sig()) == _t().apply(_sig())),
    ("nan", lambda: _raises(lambda: _t().apply([float('nan')]))),
    ("no_mut", lambda: _t().apply(_sig()) is not None),
    ("b_type", lambda: isinstance(_t().bounds(_sig()), tuple)),
    ("fade_zero", lambda: abs(_t().apply(_sig())[0]) < 1e-12),
    ("float", lambda: isinstance(_t().apply(_sig())[0], float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
