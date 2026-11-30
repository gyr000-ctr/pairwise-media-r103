"""audiocue 提示音调度：优先级 + 抢占 + 冷却（仅使用 Python 标准库）。

仿真时钟模型：``tick(dt)`` 推进一帧；两次 ``tick`` 之间的多次 ``post``
属于同一帧，按调用顺序赋予单调提交序号，因此同帧多次提交的结果完全确定。

调度规则
--------
- 高优先级（``prio`` 数值更大）可抢占低优先级；优先级相同不抢占，严格按
  提交序（FIFO）执行。
- 被抢占的提示音保留**剩余时长**与原提交序号，回到等待队列；再次轮到它
  时从剩余时长继续播放。
- 每个提示音名带有冷却时间 ``cd``：冷却期内对同名的再次 ``post`` 会被
  拒绝（返回 ``False``）并计入拒绝计数。
- ``tick`` 返回自上一次 ``tick`` 以来发生的全部事件（含本帧 post 触发的
  start / preempt / reject 以及本帧的 finish / start），便于逐事件断言。
"""

from heapq import heappop, heappush
import math

__all__ = ["Cue"]


class _Job:
    """一个已接受的提示音播放任务。"""

    __slots__ = ("seq", "name", "prio", "dur", "remaining", "cd", "run_start")

    def __init__(self, seq, name, prio, dur, cd):
        self.seq = seq          # 全局单调提交序号，同优先级 FIFO 依据
        self.name = name
        self.prio = prio
        self.dur = dur          # 原始时长（用于计算保留比例）
        self.remaining = dur    # 成为 active 时记录的剩余时长（起跑时刻锚定）
        self.cd = cd
        self.run_start = 0.0    # 最近一次成为 active 的仿真时刻


def _finite_number(value, *, positive, label):
    """校验数值参数，返回 float；错误信息带字段名以便区分报错。"""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError("%s must be a real number, got %r" % (label, value))
    fvalue = float(value)
    if math.isnan(fvalue) or math.isinf(fvalue):
        raise ValueError("%s must be finite, got %r" % (label, value))
    if positive:
        if fvalue <= 0.0:
            raise ValueError("%s must be > 0, got %r" % (label, value))
    elif fvalue < 0.0:
        raise ValueError("%s must be >= 0, got %r" % (label, value))
    return fvalue


class Cue:
    """提示音调度器。

    Parameters
    ----------
    cap:
        等待队列容量（正整数）。正在播放的提示音不占队列容量；队列满时
        新的 ``post`` 被拒绝并返回 ``False``。
    """

    def __init__(self, cap):
        if not isinstance(cap, int) or isinstance(cap, bool) or cap <= 0:
            raise ValueError("cap must be a positive int, got %r" % (cap,))
        self._cap = cap
        self._time = 0.0            # 仿真时钟
        self._seq = 0               # 下一个提交序号
        self._active = None         # type: _Job | None
        self._heap = []             # 等待堆：(-prio, seq, _Job)
        self._cooldown = {}         # name -> 冷却到期的仿真时刻
        self._frame_events = []     # 自上次 tick 以来的事件缓冲
        self.history = []           # 全部历史事件（累积，不清空）
        # 可测计数
        self.accepted = 0
        self.cooldown_rejects = 0
        self.full_rejects = 0
        self.preemptions = 0
        self.completed = 0

    # ------------------------------------------------------------------ #
    # 只读视图
    # ------------------------------------------------------------------ #
    @property
    def cap(self):
        return self._cap

    @property
    def time(self):
        """当前仿真时间。"""
        return self._time

    @property
    def rejected(self):
        """被拒绝的 post 总数（冷却 + 队列满）。"""
        return self.cooldown_rejects + self.full_rejects

    def active(self):
        """当前正在播放的提示音名；空闲时返回 ``None``。"""
        return self._active.name if self._active is not None else None

    def remaining(self):
        """当前提示音的剩余时长（秒）；空闲时返回 ``None``。"""
        job = self._active
        if job is None:
            return None
        return job.remaining - (self._time - job.run_start)

    def waiting(self):
        """等待队列中的提示音名，按实际调度顺序（优先级、提交序）返回。"""
        return [job.name for _, _, job in sorted(self._heap)]

    def stats(self):
        """计数器与状态快照。"""
        return {
            "time": self._time,
            "active": self.active(),
            "waiting": len(self._heap),
            "cap": self._cap,
            "accepted": self.accepted,
            "rejected": self.rejected,
            "cooldown_rejects": self.cooldown_rejects,
            "full_rejects": self.full_rejects,
            "preemptions": self.preemptions,
            "completed": self.completed,
        }

    # ------------------------------------------------------------------ #
    # 写操作
    # ------------------------------------------------------------------ #
    def post(self, name, prio, dur, cd):
        """提交一个提示音。

        Returns
        -------
        bool
            ``True`` 表示已接受；``False`` 表示被拒绝（冷却期内同名重复
            请求，或等待队列已满）。

        Raises
        ------
        ValueError
            ``prio`` 不是非负整数、``dur`` 不是正数、``cd`` 为负数或
            非有限值时抛出，报错信息带字段名可区分。
        """
        # --- 参数校验（先于任何状态变更，非法优先级有独立报错信息） ---
        if not isinstance(prio, int) or isinstance(prio, bool):
            raise ValueError("prio must be a non-negative int, got %r" % (prio,))
        if prio < 0:
            raise ValueError("prio must be >= 0, got %r" % (prio,))
        fdur = _finite_number(dur, positive=True, label="dur")
        fcd = _finite_number(cd, positive=False, label="cd")

        # --- 冷却检查 ---
        expiry = self._cooldown.get(name)
        if expiry is not None and self._time < expiry:
            self.cooldown_rejects += 1
            self._emit({"type": "reject", "name": name, "reason": "cooldown"})
            return False

        will_preempt = self._active is not None and prio > self._active.prio
        if not will_preempt and len(self._heap) >= self._cap:
            self.full_rejects += 1
            self._emit({"type": "reject", "name": name, "reason": "full"})
            return False

        # --- 接受 ---
        if fcd > 0.0:
            self._cooldown[name] = self._time + fcd
        else:
            self._cooldown.pop(name, None)
        job = _Job(self._seq, name, prio, fdur, fcd)
        self._seq += 1
        self.accepted += 1

        if self._active is None:
            # 不变量：active 为 None 时等待堆必为空
            self._active = job
            job.run_start = self._time
            self._emit({"type": "start", "name": name, "prio": prio})
        elif will_preempt:
            old = self._active
            # 锚定时刻计算剩余时长，避免逐帧减法累积误差
            old.remaining = old.remaining - (self._time - old.run_start)
            heappush(self._heap, (-old.prio, old.seq, old))
            self._active = job
            job.run_start = self._time
            self.preemptions += 1
            self._emit({
                "type": "preempt",
                "name": old.name,
                "prio": old.prio,
                "by": name,
                "remaining": old.remaining,
                "fraction": old.remaining / old.dur,
            })
            self._emit({"type": "start", "name": name, "prio": prio})
        else:
            # 同级或更低优先级：入队等待，同级靠 seq 保证 FIFO
            heappush(self._heap, (-prio, job.seq, job))
        return True

    def tick(self, dt):
        """推进一帧，返回本帧期间发生的事件列表（同时清空帧缓冲）。

        事件为 dict，``type`` 取值：

        - ``"start"``：提示音开始/恢复播放；
        - ``"preempt"``：被高优先级提示音抢占，带 ``remaining`` /
          ``fraction``（按比例保留的剩余时长）；
        - ``"finish"``：播放完成；
        - ``"reject"``：post 被拒绝，带 ``reason``（``"cooldown"`` /
          ``"full"``）。

        Raises
        ------
        ValueError
            ``dt`` 为负数、NaN 或无穷大。
        """
        fdt = _finite_number(dt, positive=False, label="dt")
        self._time += fdt

        job = self._active
        if job is not None and self._time - job.run_start >= job.remaining:
            self._active = None
            self.completed += 1
            self._emit({"type": "finish", "name": job.name, "prio": job.prio})

        # 本帧播完后立即拉起队首（下一帧才开始扣减其时长）
        if self._active is None and self._heap:
            _, _, nxt = heappop(self._heap)
            self._active = nxt
            nxt.run_start = self._time
            self._emit({"type": "start", "name": nxt.name, "prio": nxt.prio})

        events = self._frame_events
        self._frame_events = []
        return events

    # ------------------------------------------------------------------ #
    def _emit(self, event):
        event = dict(event)
        event["time"] = self._time
        self._frame_events.append(event)
        self.history.append(event)
