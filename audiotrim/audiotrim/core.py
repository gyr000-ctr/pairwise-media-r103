"""audiotrim 核心 API（仅标准库）。

静音裁剪：阈值穿越 + 保留边界 + 淡入淡出。

- 裁剪端点由阈值穿越（|x| >= threshold）的第一/最后样本决定；
- 每段非静音区间向两侧各保留 keep 个样本（不越界），重叠或相邻的
  区间被合并，合并后的区间两两不相交且按起始位置递增；
- 每段输出施加线性淡入淡出，长度为 min(fade, 段长)，端点增益为 0；
- 全静音输入裁剪结果为空；
- 非法阈值 / 保留边界 / 淡入淡出长度分别抛出 ThresholdError /
  KeepError / FadeError（均为 ValueError 的子类，可区分）。
"""

import math
import operator

__all__ = [
    "Trim",
    "TrimError",
    "ThresholdError",
    "KeepError",
    "FadeError",
]

_INF = float("inf")
_NINF = float("-inf")


class TrimError(ValueError):
    """audiotrim 参数错误基类。"""


class ThresholdError(TrimError):
    """非法阈值。"""


class KeepError(TrimError):
    """非法保留边界样本数。"""


class FadeError(TrimError):
    """非法淡入淡出长度。"""


def _nonnegative_int(value, exc, name):
    if isinstance(value, bool):
        raise exc("%s 必须是非负整数，得到 %r" % (name, value))
    try:
        v = operator.index(value)
    except TypeError:
        raise exc("%s 必须是非负整数，得到 %r" % (name, value)) from None
    if v < 0:
        raise exc("%s 必须是非负整数，得到 %r" % (name, value))
    return v


class Trim:
    """静音裁剪器。

    threshold: 阈值，有限正数，|x| >= threshold 视为非静音；
    keep:      保留边界样本数，非负整数；
    fade:      淡入淡出长度（样本数），非负整数。
    """

    __slots__ = ("_threshold", "_keep", "_fade")

    def __init__(self, threshold, keep, fade):
        """构造并校验参数。"""
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
            raise ThresholdError("threshold 必须是有限正数，得到 %r" % (threshold,))
        threshold = float(threshold)
        if not math.isfinite(threshold) or threshold <= 0.0:
            raise ThresholdError("threshold 必须是有限正数，得到 %r" % (threshold,))
        self._threshold = threshold
        self._keep = _nonnegative_int(keep, KeepError, "keep")
        self._fade = _nonnegative_int(fade, FadeError, "fade")

    @property
    def threshold(self):
        return self._threshold

    @property
    def keep(self):
        return self._keep

    @property
    def fade(self):
        return self._fade

    def _crossing_runs(self, samples):
        """返回阈值穿越样本的极大连续区间 [start, end) 列表。"""
        thr = self._threshold
        n = len(samples)
        runs = []
        start = None
        for i in range(n):
            x = samples[i]
            if x != x or x == _INF or x == _NINF:
                raise ValueError("samples 含非有限值（索引 %d）" % i)
            if x >= thr or x <= -thr:
                if start is None:
                    start = i
            elif start is not None:
                runs.append((start, i))
                start = None
        if start is not None:
            runs.append((start, n))
        return runs

    def _segments(self, samples):
        """扩展 keep 并合并后的区间列表（两两不相交、递增）。"""
        n = len(samples)
        keep = self._keep
        merged = []
        for s, e in self._crossing_runs(samples):
            a = s - keep
            if a < 0:
                a = 0
            b = e + keep
            if b > n:
                b = n
            if merged and a <= merged[-1][1]:
                if b > merged[-1][1]:
                    merged[-1][1] = b
            else:
                merged.append([a, b])
        return merged

    def bounds(self, samples):
        """裁剪区间 (start, end)：首段起点与末段终点；全静音为 (0, 0)。"""
        segs = self._segments(samples)
        if not segs:
            return (0, 0)
        return (segs[0][0], segs[-1][1])

    def apply(self, samples):
        """执行裁剪，返回新的 float 列表（不修改输入）。"""
        segs = self._segments(samples)
        if not segs:
            return []
        fade = self._fade
        out = []
        extend = out.extend
        for a, b in segs:
            seg = [float(v) for v in samples[a:b]]
            m = len(seg)
            if fade:
                f = fade if fade < m else m
                for i in range(f):
                    seg[i] *= i / f
                base = m - f
                for j in range(f):
                    seg[base + j] *= (f - 1 - j) / f
            extend(seg)
        return out
