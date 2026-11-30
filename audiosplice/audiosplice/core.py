"""audiosplice 核心 API：交叉淡化拼接（零相位，仅标准库）。

设计
----
- ``weights(n)`` 返回长度为 n 的归一化三角斜坡权重
  ``w[i] = 2*(i+1) / (n*(n+1))``，单调递增且权重和恰为 1。
- ``join`` 在长度为 ``fade`` 的重叠区内做交叉淡化：淡化入比例
  ``c_k = sum(w[0..k])``（权重的累积和），淡化出比例为 ``1 - c_k``，
  两者之和恒为 1（浮点意义下精确成立），因此接缝处权重和为 1、无爆音。
- 重叠区之外的样本按原样拷贝（逐样本不变），淡化长度为 0 时退化为硬切。
- 输出长度解析式：``len(a) + len(b) - fade``。
"""


class Splice:
    def __init__(self, fade):
        """构造交叉淡化拼接器。

        参数:
            fade: 淡化长度（样本数），必须为非负整数。
        """
        if isinstance(fade, bool) or not isinstance(fade, int):
            raise TypeError("fade must be an integer sample count")
        if fade < 0:
            raise ValueError("fade must be non-negative")
        self.fade = fade

    def weights(self, n):
        """返回长度为 n 的淡化权重列表（单调递增，权重和为 1）。"""
        if isinstance(n, bool) or not isinstance(n, int):
            raise TypeError("n must be a positive integer")
        if n <= 0:
            raise ValueError("n must be positive")
        denom = float(n * (n + 1))
        return [2.0 * (i + 1) / denom for i in range(n)]

    def join(self, a, b):
        """拼接两段音频，返回新的 list（不修改输入）。"""
        fade = self.fade
        la = len(a)
        lb = len(b)
        if la == 0 or lb == 0:
            raise ValueError("input signals must be non-empty")
        if fade > la or fade > lb:
            raise ValueError("fade length must not exceed either input length")

        # NaN 校验（NaN 唯一不等于自身的值，无需 math 调用，循环更快）
        for x in a:
            if x != x:
                raise ValueError("input a contains NaN")
        for x in b:
            if x != x:
                raise ValueError("input b contains NaN")

        # 淡化长度为 0：硬切，逐样本保持原样
        if fade == 0:
            return a + b

        # 重叠区之前：a 的样本原样保留（C 级切片，逐样本不变）
        out = a[: la - fade]

        # 重叠区：w_k = (k+1)/total，累积和 c_k 即淡化入比例，
        # 淡化出比例 1-c_k，两者之和恒为 1。
        total = float(fade * (fade + 1)) * 0.5
        c = 0.0
        tail = la - fade
        append = out.append
        for k in range(fade):
            c += (k + 1) / total
            if k == fade - 1:
                c = 1.0  # 末点权重精确为 (0, 1)，与 b 的非接缝区自然衔接
            x = a[tail + k]
            y = b[k]
            append(x * (1.0 - c) + y * c)

        # 重叠区之后：b 的剩余样本原样保留
        out.extend(b[fade:])
        return out
