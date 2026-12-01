"""README 约束的逐条可测测试（仅标准库 + pytest）。

题面约束：
1. 瞬态包络在起始 N 样本内严格递减且首样本为峰值（≤1e-12）；
2. 尾音按指数衰减且 RT 与解析式 ≤1e-9；
3. 两段拼接处连续（相邻差有上界）；
4. 总能量与解析 ≤1%；
5. 100 万样本不超过 600 ms；
6. 非法衰减常数可区分报错。
"""

import math
import time

import pytest

import audioslamfx
from audioslamfx import SlamFx

RATE = 48000


def _fx(n=32, decay=0.2, rate=RATE):
    return SlamFx(rate, n, decay)


# ---- 1. 瞬态：首样本为峰值 + 严格递减 ---------------------------------- #
def test_first_sample_is_peak():
    fx = _fx()
    assert abs(fx.envelope(0.0) - 1.0) <= 1e-12
    assert abs(fx.render()[0] - 1.0) <= 1e-12


@pytest.mark.parametrize("n", [1, 2, 3, 16, 32, 1000, 10000])
def test_attack_strictly_decreasing(n):
    r = _fx(n=n).render()
    assert len(r) >= n
    for k in range(n - 1):
        assert r[k] > r[k + 1], "attack not strictly decreasing at %d" % k
    # 瞬态各样本幅值不低于尾音起始值
    assert r[n - 1] > 0.0


def test_attack_peak_is_max():
    r = _fx(n=64).render()
    assert max(r) == r[0]


# ---- 2. 尾音：指数衰减 + RT 解析式 -------------------------------------- #
def test_tail_is_exponential():
    fx = _fx(n=16, decay=3.0)
    r = fx.render()
    ratio = math.exp(-fx.decay / fx.rate)
    for k in range(fx.n, min(len(r) - 1, fx.n + 2000)):
        assert r[k + 1] / r[k] == pytest.approx(ratio, rel=1e-12)


def test_rt_matches_analytic():
    for decay in (0.05, 0.2, 1.0, 3.0):
        fx = _fx(decay=decay)
        assert float(fx.rt60) == pytest.approx(math.log(1000.0) / decay, rel=1e-12)
        # RT 处的解析包络应恰为起始幅值的 1e-3
        t_rt = float(fx.rt60)
        assert fx.envelope(t_rt) == pytest.approx(1e-3, rel=1e-9)


def test_rt_envelope_numeric():
    fx = _fx(decay=0.7)
    t_rt = float(fx.rt60)
    assert fx.envelope(t_rt) / fx.envelope(0.0) == pytest.approx(1e-3, rel=1e-9)


def test_rt_samples_consistent():
    fx = _fx(decay=0.2)
    assert fx.rt60_samples == round(float(fx.rt60) * RATE)
    assert abs(fx.rt60_samples / RATE - float(fx.rt60)) <= 1.0 / RATE


# ---- 3. 拼接处连续 ------------------------------------------------------ #
def test_seam_continuous():
    for n, decay in [(2, 0.2), (32, 0.2), (1000, 5.0)]:
        fx = _fx(n=n, decay=decay)
        r = fx.render()
        # 交界点两侧相邻差不超过瞬态 / 尾音单步的量级
        gap = abs(r[n - 1] - r[n])
        typical = max(abs(r[0] - r[1]), abs(r[n] - r[n + 1]))
        assert gap <= typical * (1.0 + 1e-12)
        # 且与解析包络在交界处的取值一致
        t_seam = (n - 1) / RATE
        assert r[n - 1] == pytest.approx(fx.envelope(t_seam), rel=1e-12)

def test_max_adjacent_difference_bounded():
    fx = _fx(n=8, decay=2.0)
    r = fx.render()
    bound = abs(r[0] - r[1]) + 1e-12
    for k in range(len(r) - 1):
        assert abs(r[k] - r[k + 1]) <= bound


# ---- 4. 总能量与解析式 --------------------------------------------------- #
def test_energy_analytic_matches_numeric():
    for n, decay in [(32, 0.2), (1, 1.0), (1000, 0.5)]:
        fx = _fx(n=n, decay=decay)
        # 解析能量：∫_0^inf exp(-2*decay*t) dt = 1/(2*decay)
        assert fx.energy() == pytest.approx(1.0 / (2.0 * decay), rel=1e-15)
        # 数值积分（细分网格）与解析式相对误差 < 1%
        t_end = float(fx.rt60) * 10
        steps = 200000
        h = t_end / steps
        numeric = sum(fx.envelope(i * h) ** 2 for i in range(steps)) * h
        assert abs(numeric - fx.energy()) / fx.energy() < 1e-2


def test_render_energy_matches_analytic():
    for n, decay in [(32, 0.2), (5000, 1.0)]:
        fx = _fx(n=n, decay=decay)
        r = fx.render()
        # 离散样本能量 / 采样率 ≈ 连续能量（相对误差 < 1%）
        discrete = sum(v * v for v in r) / fx.rate
        assert discrete == pytest.approx(fx.energy(), rel=1e-2)


# ---- 5. 性能：100 万样本 < 600 ms ---------------------------------------- #
@pytest.mark.parametrize("decay", [0.2, 0.5, 1.0])
def test_million_samples_within_budget(decay):
    start = time.perf_counter()
    fx = SlamFx(RATE, 1_000_000, decay)
    out = fx.render()
    elapsed = time.perf_counter() - start
    assert len(out) >= 1_000_000
    assert elapsed < 0.6, "render took %.3f s" % elapsed


# ---- 6. 非法衰减常数可区分报错 ------------------------------------------- #
@pytest.mark.parametrize("bad", [0.0, -1.0, -0.5, float("nan"), float("inf")])
def test_bad_decay_distinguishable(bad):
    with pytest.raises(audioslamfx.DecayError) as info:
        SlamFx(RATE, 32, bad)
    # 错误类型是 ValueError 的子类，且与其它字段错误不同
    assert isinstance(info.value, ValueError)
    assert not isinstance(info.value, audioslamfx.RateError)
    assert not isinstance(info.value, audioslamfx.TransientError)


def test_error_classes_are_distinct():
    with pytest.raises(audioslamfx.RateError):
        SlamFx(0, 32, 0.2)
    with pytest.raises(audioslamfx.TransientError):
        SlamFx(RATE, 0, 0.2)
    with pytest.raises(audioslamfx.DecayError):
        SlamFx(RATE, 32, 0.0)


def test_other_invalid_params():
    with pytest.raises((TypeError, ValueError)):
        SlamFx(RATE, 32.0, 0.2)
    with pytest.raises((TypeError, ValueError)):
        SlamFx("48000", 32, 0.2)
    with pytest.raises(audioslamfx.EnvelopeError):
        _fx().envelope(float("nan"))
    with pytest.raises(audioslamfx.EnvelopeError):
        _fx().envelope(float("inf"))


# ---- 基本 API / 确定性 --------------------------------------------------- #
def test_render_contract():
    fx = _fx()
    r = fx.render()
    assert isinstance(r, list)
    assert all(isinstance(v, float) for v in r)
    assert all(-1.0 <= v <= 1.0 for v in r)
    assert r == fx.render()
    # 返回值不暴露内部状态
    r[0] = -1.0
    assert fx.render()[0] == 1.0


def test_envelope_contract():
    fx = _fx()
    assert isinstance(fx.envelope(0.1), float)
    assert fx.envelope(0.5) < fx.envelope(0.1)
    assert fx.envelope(-1.0) == 0.0
    assert fx.envelope(0.0) == 1.0


def test_scales_with_rate():
    for rate in (8000, 22050, 44100, 96000):
        fx = SlamFx(rate, 16, 0.5)
        assert abs(fx.envelope(0.0) - 1.0) <= 1e-12
        r = fx.render()
        assert len(r) > 16
        assert all(r[k] > r[k + 1] for k in range(15))
