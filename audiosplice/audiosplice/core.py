"""audiosplice 核心 API（初始未实现，仅标准库）。"""


class Splice:
    def __init__(self, fade):
        """构造"""
        raise NotImplementedError

    def weights(self, n):
        """淡化权重"""
        raise NotImplementedError

    def join(self, a, b):
        """拼接"""
        raise NotImplementedError
