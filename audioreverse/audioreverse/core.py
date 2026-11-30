"""audioreverse 核心 API（仅使用 Python 标准库）。

分段倒放语义
============
样本按给定段长划分为若干段，**段内倒序、段序不变**：对段 ``[lo, hi]``
（两端均为闭区间），输出位置 ``i`` 的样本来自原索引 ``lo + hi - i``，
段边界两侧绝不跨段取样本。

两种段长规格（``Reverse(seg)``）
--------------------------------
* ``int``：均匀段长。``0`` 表示整段信号作为一个段（普通整段倒放）；
  正数 ``s`` 表示每段 ``s`` 个样本，末尾不足 ``s`` 的部分自成一段。
* ``list``/``tuple`` of ``int``：显式非均匀段长，其总和必须等于样本数，
  否则在 :meth:`apply` / :meth:`index` 时抛 :class:`SegmentError`。

逆映射接口
==========
:meth:`Reverse.index` 给定输出索引 ``i`` 与样本总数 ``n``，直接返回原索引，
无需执行全量反转。均匀段长为纯算术 O(1)；显式段长表在构造期预算前缀和，
查询走 C 实现的二分查找（``bisect``），并与 :meth:`apply` 的逐样本结果一致。
"""

from bisect import bisect_right
import math

__all__ = [
    "Reverse",
    "ReverseError",
    "SegmentError",
    "SignalError",
    "IndexMapError",
]


class ReverseError(ValueError):
    """audioreverse 所有可预期错误的公共基类（本身仍是 ValueError）。"""


class SegmentError(ReverseError):
    """非法段长规格，或段长总和与样本数不一致。"""


class SignalError(ReverseError):
    """非法输入信号（空序列或包含 NaN）。"""


class IndexMapError(ReverseError):
    """逆映射的非法索引（越界等），与非法段长错误可区分。"""


def _is_real_int(x):
    """bool 是 int 的子类，但这里不接受 True/False 充当段长或索引。"""
    return isinstance(x, int) and not isinstance(x, bool)


class Reverse:
    """分段倒放器。

    Parameters
    ----------
    seg:
        段长规格。``int`` 给出均匀段长（``0`` = 整段一个段）；
        非空 ``list``/``tuple`` of 正整数给出非均匀段长。
    """

    def __init__(self, seg):
        if isinstance(seg, (list, tuple)):
            if len(seg) == 0:
                raise SegmentError("segment length list must not be empty")
            lengths = []
            for k, length in enumerate(seg):
                if not _is_real_int(length):
                    raise TypeError(
                        "segment length #%d must be an int, got %s"
                        % (k, type(length).__name__)
                    )
                if length <= 0:
                    raise SegmentError(
                        "segment length #%d must be positive, got %d" % (k, length)
                    )
                lengths.append(length)
            prefix = [0]
            for length in lengths:
                prefix.append(prefix[-1] + length)
            self._mode = "list"
            self._seg = None
            self._lengths = tuple(lengths)
            # 前缀和严格递增，_prefix[j] 为第 j 段的起始样本索引
            self._prefix = tuple(prefix)
            self._total = prefix[-1]
            return

        if not _is_real_int(seg):
            raise TypeError(
                "seg must be an int or a list/tuple of ints, got %s"
                % type(seg).__name__
            )
        if seg < 0:
            raise SegmentError("segment length must be >= 0, got %d" % seg)
        self._mode = "int"
        self._seg = seg
        self._lengths = None
        self._prefix = None
        self._total = None

    # ------------------------------------------------------------------ #
    # 内部工具
    # ------------------------------------------------------------------ #
    def _check_total(self, n):
        """显式段长表模式下校验段长总和 == 样本数。"""
        if self._total != n:
            raise SegmentError(
                "sum of segment lengths (%d) != number of samples (%d)"
                % (self._total, n)
            )

    def _segment_bounds(self, n):
        """生成覆盖 n 个样本的各段 ``(lo, hi)``，``hi`` 为排他上界。"""
        if self._mode == "int":
            step = self._seg
            if step == 0 or step >= n:
                yield 0, n
                return
            lo = 0
            while lo < n:
                hi = lo + step
                if hi > n:
                    hi = n
                yield lo, hi
                lo = hi
            return
        self._check_total(n)
        prefix = self._prefix
        for j in range(len(prefix) - 1):
            yield prefix[j], prefix[j + 1]

    # ------------------------------------------------------------------ #
    # 对外 API
    # ------------------------------------------------------------------ #
    def apply(self, samples):
        """返回分段倒放后的新列表，不修改输入。

        段内样本倒序（输出位置 ``i`` 取原索引 ``lo + hi - i`` 的样本），
        段序保持不变。空信号或含 NaN 抛 :class:`SignalError`；
        显式段长总和与样本数不一致抛 :class:`SegmentError`。
        """
        try:
            n = len(samples)
        except TypeError as exc:
            raise TypeError("samples must be a sized sequence") from exc
        if n == 0:
            raise SignalError("samples must not be empty")
        for x in samples:
            if math.isnan(x):
                raise SignalError("samples must not contain NaN")

        # 快速路径：纯 C 级切片，避免百万样本下的 Python 级逐段循环开销
        if self._mode == "int":
            step = self._seg
            if step == 0 or step >= n:
                return samples[::-1]
            if step == 1:
                return list(samples)

        out = []
        extend = out.extend
        for lo, hi in self._segment_bounds(n):
            # 切片 + 反转均在 C 层完成，天然保证不跨段取样本
            extend(samples[lo:hi][::-1])
        return out

    def index(self, i, n):
        """逆映射：给定输出索引 ``i``，返回其样本在原信号中的索引。

        对包含输出位置 ``i`` 的段 ``[lo, hi]``（闭区间），返回
        ``lo + hi - i``。均匀段长为 O(1) 算术；显式非均匀段长在
        前缀和上做 C 级二分定位。结果与 :meth:`apply` 逐样本一致。
        """
        if not _is_real_int(i):
            raise TypeError("index must be an int, got %s" % type(i).__name__)
        if not _is_real_int(n):
            raise TypeError(
                "sample count must be an int, got %s" % type(n).__name__
            )
        if n < 0:
            raise IndexMapError("sample count must be >= 0, got %d" % n)
        if i < 0 or i >= n:
            raise IndexMapError("index %d out of range for %d samples" % (i, n))

        if self._mode == "int":
            step = self._seg
            if step == 0:
                lo, hi = 0, n - 1
            else:
                k = i // step
                lo = k * step
                hi = lo + step
                if hi > n:
                    hi = n
                hi -= 1  # 转为闭区间上界
        else:
            self._check_total(n)
            prefix = self._prefix
            j = bisect_right(prefix, i) - 1
            lo = prefix[j]
            hi = prefix[j + 1] - 1  # 排他上界转闭区间上界

        return lo + hi - i
