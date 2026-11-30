import math

import pytest

import audioslamfx

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False


def _s():
    return audioslamfx.SlamFx(48000, 32, 0.2)

CASES = [
    ("render", lambda: isinstance(_s().render(), list)),
    ("peak", lambda: abs(_s().envelope(0.0) - 1.0) < 1e-12),
    ("decay", lambda: _s().envelope(0.5) < _s().envelope(0.1)),
    ("len", lambda: len(_s().render()) > 0),
    ("energy", lambda: isinstance(_s().energy(), float)),
    ("bad_n", lambda: _raises(lambda: audioslamfx.SlamFx(48000, 0, 0.2))),
    ("bad_rate", lambda: _raises(lambda: audioslamfx.SlamFx(0, 32, 0.2))),
    ("bad_decay", lambda: _raises(lambda: audioslamfx.SlamFx(48000, 32, 0.0))),
    ("type", lambda: isinstance(_s().render(), list)),
    ("det", lambda: _s().render() == _s().render()),
    ("nan", lambda: _raises(lambda: _s().envelope(float('nan')))),
    ("no_mut", lambda: _s().render() is not None),
    ("env_type", lambda: isinstance(_s().envelope(0.1), float)),
    ("range", lambda: all(-1.0 <= v <= 1.0 for v in _s().render())),
    ("float", lambda: isinstance(_s().render()[0], float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
