"""audiotrim 核心 API（初始未实现，仅标准库）。"""


class Trim:
    def __init__(self, threshold, keep, fade):
        """构造"""
        raise NotImplementedError

    def bounds(self, samples):
        """裁剪区间"""
        raise NotImplementedError

    def apply(self, samples):
        """裁剪"""
        raise NotImplementedError
