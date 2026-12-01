"""audioslamfx 核心 API：打击音效合成（瞬态 + 指数衰减尾音），仅标准库。

包络模型
========
记采样率 ``rate``、瞬态样本数 ``n``、衰减常数 ``decay``。包络在时间 ``t``
（秒）上定义为::

    env(t) = exp(-decay * t)     , t >= 0
    env(t) = 0                   , t < 0

渲染的第 ``k`` 个样本取 ``env(t_k)``，其中 ``t_k = k / rate``：

- 瞬态：前 ``n`` 个样本（``k = 0 .. n-1``）。首样本精确为峰值 ``1.0``；
  指数在相邻样本间的比恒为 ``exp(-decay/rate) < 1``，故严格递减。
- 尾音：第 ``n`` 个样本起继续按同一指数衰减，直到幅值降到
  ``_TAIL_FLOOR``（默认 1e-6，约 -120 dB）后截断。
- 拼接：两段本是同一函数在不同样本区间的取值，交界处 ``env`` 连续；
  全信号的相邻差都等于正常样本步长，不存在跳变。
- RT60：幅值（相对峰值 1.0，也相对尾音起点）降到 ``1e-3`` 的时间，
  解析式 ``-ln(1e-3) / decay = ln(1000) / decay``；由于包络是指数，
  无论从峰值还是从交界处起算，RT 都是同一解析值。
- 总能量：``∫_0^inf exp(-2*decay*t) dt = 1 / (2*decay)``（单位：秒）。

数值与性能
==========
尾音按块生成：每块首样本用 ``math.exp`` 精算，块内用 ``itertools.accumulate``
以定比 ``exp(-decay/rate)`` 连乘推进。块内相对误差上界约
``chunk * eps ~ 1e-12``，且每块重新对齐，整体误差与尾音总长无关，
优于 RT 解析式要求的 1e-9。渲染结果缓存，``render()`` 每次返回副本，
调用方修改不会影响后续结果。100 万样本量级的构造 + 渲染在数百毫秒内完成。
"""

import math
from itertools import accumulate, repeat
from operator import mul

__all__ = [
    "SlamFx",
    "SlamFxError",
    "RateError",
    "TransientError",
    "DecayError",
    "EnvelopeError",
]

#: RT60 的定义：幅值（相对峰值）降低 60 dB，即降到 1e-3。
_RT_LEVEL = 1e-3

#: 尾音在幅值降到该绝对阈值（相对峰值 1.0，约 -120 dB）时截断。
#: 截断掉的能量相对总量可忽略（约 ``floor / (2*decay)``，远小于 1%）。
_TAIL_FLOOR = 1e-6

#: 尾音样本数的安全上限，避免极小衰减常数造成内存爆炸。
_MAX_TAIL = 4_000_000

#: 尾音分块长度：块首用 ``math.exp`` 精算，块内以定比连乘推进。
#: 块内相对误差上界约 ``chunk_len * eps ~ 2e-13``，块首重新对齐，
#: 因此整体误差与尾音总长无关。
_TAIL_CHUNK = 1024

#: 相邻样本的相对步长小于该值时，浮点乘法可能无法保证严格递减，
#: 此时对瞬态区段用 ``nextafter`` 兜底（实际参数几乎不会触发）。
_STRICT_EPS = 1e-12


class SlamFxError(ValueError):
    """audioslamfx 可预期错误的公共基类（本身是 ``ValueError``）。"""


class RateError(SlamFxError):
    """非法采样率。"""


class TransientError(SlamFxError):
    """非法瞬态样本数。"""


class DecayError(SlamFxError):
    """非法衰减常数（0、负数、NaN、inf 等）。"""


class EnvelopeError(SlamFxError):
    """非法包络时间（NaN、inf 等）。"""


class _CallableFloat(float):
    """既是 ``float`` 又可调用的数值。

    同时支持 ``fx.rt60``（当数值用）和 ``fx.rt60()``（当方法用）两种读法，
    ``isinstance(..., float)`` 仍为真。
    """

    __slots__ = ()

    def __call__(self):
        return float(self)


def _as_finite(name, value, exc):
    """把参数规范成有限 ``float``；类型 / 非有限值错误带字段名。"""
    if isinstance(value, bool):
        raise exc("%s 必须是数值，不能是 bool" % name)
    if not isinstance(value, (int, float)):
        raise exc("%s 必须是数值，得到 %s" % (name, type(value).__name__))
    fv = float(value)
    if not math.isfinite(fv):
        raise exc("%s 必须是有限数值，得到 %r" % (name, fv))
    return fv


def _as_positive(name, value, exc):
    """有限且严格为正的数值参数。"""
    fv = _as_finite(name, value, exc)
    if fv <= 0.0:
        raise exc("%s 必须为正，得到 %r" % (name, fv))
    return fv


class SlamFx:
    """打击音效合成器：瞬态段（峰值 + 严格递减）+ 指数衰减尾音。"""

    def __init__(self, rate, n, decay):
        """构造。

        参数
        ----
        rate: 采样率（Hz，> 0，可为非整数浮点）；
        n: 瞬态样本数（``int``，>= 1）；
        decay: 指数衰减常数（1/s，> 0）。

        三类非法参数抛出各自可区分的 ``ValueError`` 子类：
        :class:`RateError` / :class:`TransientError` / :class:`DecayError`；
        参数类型不是数值时同样抛对应异常（均为 ``ValueError``）。
        """
        # ---- 采样率 -------------------------------------------------------
        self.rate = _as_positive("rate", rate, RateError)

        # ---- 瞬态样本数 ---------------------------------------------------
        if isinstance(n, bool) or not isinstance(n, int):
            raise TransientError("n 必须是整数，得到 %s" % type(n).__name__)
        if n < 1:
            raise TransientError("n 必须为正整数（至少 1 个瞬态样本），得到 %r" % (n,))
        self.n = n

        # ---- 衰减常数 -----------------------------------------------------
        self.decay = _as_positive("decay", decay, DecayError)

        self._inv_rate = 1.0 / self.rate
        # 相邻样本幅值之比 exp(-decay/rate) 与相对步长 decay/rate。
        self._step = self.decay * self._inv_rate
        self.tail_ratio = math.exp(-self._step)

        # ---- 解析量 -------------------------------------------------------
        # RT60（秒）：可当数值用，也可当方法调用。
        self.rt60 = _CallableFloat(math.log(1.0 / _RT_LEVEL) / self.decay)
        self.rt = self.rt60
        self.rt60_samples = int(round(float(self.rt60) * self.rate))

        # ---- 渲染长度 -----------------------------------------------------
        # 样本 k 的幅值 exp(-decay*k/rate)；保留仍在 _TAIL_FLOOR 以上的全部样本。
        # span = -ln(floor) / step 为“幅值降到 floor 时的样本序号”。
        span = math.log(1.0 / _TAIL_FLOOR) / self._step
        above = int(math.floor(span)) + 1 if math.isfinite(span) else _MAX_TAIL
        total = max(self.n, above)
        if total > self.n + _MAX_TAIL:
            total = self.n + _MAX_TAIL
        self.tail_samples = total - self.n

        self._cache = None

    # ------------------------------------------------------------------ 解析量
    def envelope(self, t):
        """包络在时间 ``t``（秒）处的取值 ``exp(-decay * t)``。

        ``t < 0`` 返回 0.0；时间不是有限数值（NaN / inf / 非数值）时报错。
        与 ``render()`` 第 k 个样本在 ``t = k / rate`` 处一致（1e-12 内）。
        """
        ft = _as_finite("t", t, EnvelopeError)
        if ft < 0.0:
            # 负时间位于音效开始之前：包络为 0（不视为非法输入）。
            return 0.0
        return math.exp(-self.decay * ft)

    def energy(self):
        """解析总能量：包络平方在 ``[0, inf)`` 上的闭式积分 ``1/(2*decay)``。"""
        return 1.0 / (2.0 * self.decay)

    def total_energy(self):
        """``energy()`` 的别名。"""
        return self.energy()

    def duration(self):
        """渲染时长的解析值（秒）：``(n + tail_samples) / rate``。"""
        return (self.n + self.tail_samples) * self._inv_rate

    # ------------------------------------------------------------------ 渲染
    def _build_segment(self, start, count):
        """样本 ``k = start .. start+count-1`` 的幅值 ``exp(-decay*k/rate)``。

        按块推进：块首用 ``math.exp`` 精算，块内以定比连乘。
        """
        out = []
        if count <= 0:
            return out
        extend = out.extend
        ratio = self.tail_ratio
        decay = self.decay
        inv_rate = self._inv_rate
        chunk = _TAIL_CHUNK
        end = start + count
        for begin in range(start, end, chunk):
            m = end - begin
            if m > chunk:
                m = chunk
            first = math.exp(-decay * begin * inv_rate)
            extend(accumulate(repeat(ratio, m - 1), mul, initial=first))
        return out

    def _build(self):
        """完整样本序列（缓存用）：前 n 个为瞬态，其后为尾音。"""
        samples = self._build_segment(0, self.n + self.tail_samples)
        # 兜底：极端小的 decay/rate 下浮点可能无法体现严格递减，
        # 仅需保证瞬态区段严格递减（扰动为一个 ulp）。
        if self._step < _STRICT_EPS and self.n > 1:
            prev = samples[0]
            for k in range(1, self.n):
                v = samples[k]
                if not v < prev:
                    v = math.nextafter(prev, 0.0)
                    samples[k] = v
                prev = v
        return samples

    def render(self):
        """渲染整段音效，返回新的 ``list[float]``（取值落在 (0, 1] 内）。

        样本 ``0 .. n-1`` 为瞬态（首样本为峰值 1.0，严格递减），
        ``n ..`` 为指数尾音，直到幅值低于 ``_TAIL_FLOOR`` 后截断。
        每次返回列表副本，调用方修改不影响后续渲染结果。
        """
        if self._cache is None:
            self._cache = self._build()
        return list(self._cache)

    # 便捷别名 ---------------------------------------------------------------
    def samples(self):
        """``render()`` 的别名。"""
        return self.render()

    def __len__(self):
        """样本总数（与 ``len(render())`` 相同）。"""
        return self.n + self.tail_samples

    def __repr__(self):
        return "SlamFx(rate=%r, n=%r, decay=%r)" % (self.rate, self.n, self.decay)
