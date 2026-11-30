"""audiocue 核心 API（初始未实现，仅标准库）。"""


class Cue:
    def __init__(self, cap):
        """构造"""
        raise NotImplementedError

    def post(self, name, prio, dur, cd):
        """提交"""
        raise NotImplementedError

    def tick(self, dt):
        """推进"""
        raise NotImplementedError

    def active(self):
        """当前项"""
        raise NotImplementedError
