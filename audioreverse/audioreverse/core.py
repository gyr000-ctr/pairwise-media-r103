"""audioreverse 核心 API（初始未实现，仅标准库）。"""


class Reverse:
    def __init__(self, seg):
        """构造"""
        raise NotImplementedError

    def apply(self, samples):
        """倒放"""
        raise NotImplementedError

    def index(self, i, n):
        """索引映射"""
        raise NotImplementedError
