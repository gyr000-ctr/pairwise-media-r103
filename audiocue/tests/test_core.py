import math

import pytest

import audiocue

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

def _c():
    return audiocue.Cue(4)

CASES = [
    ("post", lambda: isinstance(_c().post('a', 1, 1.0, 0.5), bool)),
    ("active", lambda: (lambda q: (q.post('a', 1, 1.0, 0.5), q.active())[1] == 'a')(_c())),
    ("preempt", lambda: (lambda q: (q.post('a', 1, 1.0, 0.0), q.post('b', 5, 1.0, 0.0), q.active())[2] == 'b')(_c())),
    ("tick", lambda: isinstance(_c().tick(0.1), list)),
    ("cd", lambda: (lambda q: (q.post('a', 1, 1.0, 5.0), q.post('a', 1, 1.0, 5.0))[1])(_c()) is False),
    ("bad_cap", lambda: _raises(lambda: audiocue.Cue(0))),
    ("bad_prio", lambda: _raises(lambda: _c().post('a', -1, 1.0, 0.0))),
    ("bad_dur", lambda: _raises(lambda: _c().post('a', 1, 0.0, 0.0))),
    ("type", lambda: isinstance(_c().post('a', 1, 1.0, 0.0), bool)),
    ("det", lambda: (lambda q: (q.post('a', 1, 1.0, 0.0), q.active()))(_c()) == (lambda q: (q.post('a', 1, 1.0, 0.0), q.active()))(_c())),
    ("nan", lambda: _raises(lambda: _c().tick(float('nan')))),
    ("no_mut", lambda: _c().post('a', 1, 1.0, 0.0) is not None),
    ("active_type", lambda: (lambda q: (q.post('a', 1, 1.0, 0.0), isinstance(q.active(), str))[1])(_c())),
    ("tick_type", lambda: isinstance(_c().tick(0.1), list)),
    ("idle", lambda: _c().active() is None),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
