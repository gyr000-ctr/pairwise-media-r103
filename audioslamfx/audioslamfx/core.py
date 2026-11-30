"""audioslamfx 核心 API（初始未实现，仅标准库）。"""


class SlamFx:
    def __init__(self, rate, n, decay):
        """构造"""
        raise NotImplementedError

    def envelope(self, t):
        """包络"""
        raise NotImplementedError

    def render(self):
        """渲染"""
        raise NotImplementedError
