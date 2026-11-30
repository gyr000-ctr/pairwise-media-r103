"""README 约束的逐事件可测测试（仅标准库 + pytest）。"""

import time

import pytest

import audiocue
from audiocue import Cue


def _q(cap=4):
    return Cue(cap)


# ---- 同优先级按提交序（FIFO） ------------------------------------------- #
def test_same_priority_fifo():
    q = _q()
    assert q.post("a", 1, 1.0, 0.0) is True
    assert q.post("b", 1, 1.0, 0.0) is True
    assert q.post("c", 1, 1.0, 0.0) is True
    assert q.active() == "a"
    assert q.waiting() == ["b", "c"]

    q.tick(0.0)  # 冲刷 a 的 start 事件
    events = q.tick(1.0)
    assert [e["type"] for e in events] == ["finish", "start"]
    assert events[0]["name"] == "a"
    assert events[1]["name"] == "b"
    assert q.active() == "b"

    q.tick(1.0)
    assert q.active() == "c"
    q.tick(1.0)
    assert q.active() is None


# ---- 高优先级抢占（逐事件可测） ----------------------------------------- #
def test_preempt_emits_event_and_resumes():
    q = _q()
    q.post("low", 1, 1.0, 0.0)
    q.tick(0.25)  # low 已播 0.25，剩 0.75

    assert q.post("high", 5, 0.5, 0.0) is True
    events = q.tick(0.0)  # 冲刷本帧 post 产生的事件
    assert [e["type"] for e in events] == ["preempt", "start"]
    pe = events[0]
    assert pe["type"] == "preempt"
    assert pe["name"] == "low"
    assert pe["by"] == "high"
    assert pe["remaining"] == pytest.approx(0.75, abs=1e-12)
    assert pe["fraction"] == pytest.approx(0.75, abs=1e-12)
    assert q.preemptions == 1
    assert q.active() == "high"
    assert q.waiting() == ["low"]

    # high 在 0.5s 后播完，low 恢复并从剩余 0.75 继续
    q.tick(0.5)
    assert q.active() == "low"
    assert q.remaining() == pytest.approx(0.75, abs=1e-12)
    q.tick(0.75)
    assert q.active() is None
    assert q.completed == 2


def test_equal_priority_does_not_preempt():
    q = _q()
    q.post("a", 3, 1.0, 0.0)
    assert q.post("b", 3, 1.0, 0.0) is True  # 同级不抢占，入队
    assert q.active() == "a"
    assert q.waiting() == ["b"]
    assert q.preemptions == 0


def test_lower_priority_waits_behind_active():
    q = _q()
    q.post("a", 5, 1.0, 0.0)
    q.post("b", 1, 1.0, 0.0)
    assert q.active() == "a"
    assert q.waiting() == ["b"]


# ---- 抢占后剩余时长按比例保留（≤1e-12） --------------------------------- #
def test_remaining_precision_under_repeated_ticks():
    q = _q()
    q.post("low", 1, 1.0, 0.0)
    # 用无法被二进制精确表示的步长推进 100 次
    for _ in range(100):
        q.tick(0.0025)
    q.post("high", 9, 0.1, 0.0)
    pe = [e for e in q.tick(0.0) if e["type"] == "preempt"][0]
    # 锚定时刻计算：剩余 = 1 - 0.25，只有一次浮点减法
    assert pe["remaining"] == pytest.approx(0.75, abs=1e-12)
    assert pe["fraction"] == pytest.approx(0.75, abs=1e-12)


def test_repeated_preemptions_keep_remaining_precise():
    q = _q()
    q.post("low", 1, 1.0, 0.0)
    q.tick(0.1)
    q.post("h1", 5, 0.1, 0.0)
    q.tick(0.1)  # h1 播完，low 恢复（剩 0.9）
    q.tick(0.1)
    q.post("h2", 5, 0.1, 0.0)
    pe = [e for e in q.tick(0.0) if e["type"] == "preempt"][-1]
    assert pe["remaining"] == pytest.approx(0.8, abs=1e-12)


# ---- 冷却期内重复请求被拒绝且计数可测 ----------------------------------- #
def test_cooldown_rejects_and_counts():
    q = _q()
    assert q.post("a", 1, 1.0, 5.0) is True
    assert q.post("a", 1, 1.0, 5.0) is False  # 冷却中
    assert q.rejected == 1
    assert q.cooldown_rejects == 1
    events = q.tick(0.0)
    rej = [e for e in events if e["type"] == "reject"]
    assert len(rej) == 1
    assert rej[0]["reason"] == "cooldown"
    assert rej[0]["name"] == "a"

    q.tick(4.999)
    assert q.post("a", 1, 1.0, 5.0) is False
    q.tick(0.002)  # 累计 5.001 > 5，冷却结束
    assert q.post("a", 1, 1.0, 5.0) is True
    assert q.cooldown_rejects == 2
    assert q.accepted == 2


def test_zero_cd_means_no_cooldown():
    q = _q()
    for _ in range(3):
        assert q.post("a", 1, 0.1, 0.0) is True
    assert q.cooldown_rejects == 0


# ---- 队列容量 ----------------------------------------------------------- #
def test_cap_full_rejects():
    q = _q(2)
    assert q.post("a", 1, 1.0, 0.0) is True   # active
    assert q.post("b", 1, 1.0, 0.0) is True
    assert q.post("c", 1, 1.0, 0.0) is True
    assert q.post("d", 1, 1.0, 0.0) is False  # 等待堆已满
    assert q.full_rejects == 1
    assert q.rejected == 1
    rej = [e for e in q.tick(0.0) if e["type"] == "reject"]
    assert rej[0]["reason"] == "full"


def test_high_priority_bypasses_full_queue_via_preemption():
    q = _q(1)
    q.post("a", 1, 1.0, 0.0)
    q.post("b", 1, 1.0, 0.0)  # 占满等待位
    assert q.post("c", 9, 1.0, 0.0) is True  # 抢占 active，不占等待位
    assert q.active() == "c"
    assert q.waiting() == ["a", "b"]


# ---- 同帧多次提交确定性 ------------------------------------------------- #
def test_deterministic_same_frame_submissions():
    def run():
        q = _q()
        out = []
        for name, prio in [("a", 2), ("b", 1), ("c", 2), ("d", 3), ("e", 2)]:
            q.post(name, prio, 0.2, 0.0)
            out.append((q.active(), tuple(q.waiting())))
        return out

    assert run() == run() == run()
    # d 抢占 a；其余按 (-prio, seq) 排序：c(2,2), e(2,4), a(2,0 被抢占)…
    first = run()
    assert first[0] == ("a", ())
    assert first[3][0] == "d"


# ---- 1 万次操作不超过 300 ms -------------------------------------------- #
def test_perf_10k_ops_under_300ms():
    q = _q(64)
    start = time.perf_counter()
    for i in range(10_000):
        q.post("cue%d" % (i % 32), i % 8, 0.05, 0.01)
        q.tick(0.02)
    elapsed = time.perf_counter() - start
    assert elapsed < 0.3, "10k ops took %.3fs" % elapsed


# ---- 非法参数可区分报错 ------------------------------------------------- #
def test_invalid_prio_messages_distinguishable():
    q = _q()
    with pytest.raises(ValueError, match="prio"):
        q.post("a", -1, 1.0, 0.0)
    with pytest.raises(ValueError, match="prio"):
        q.post("a", 1.5, 1.0, 0.0)
    with pytest.raises(ValueError, match="prio"):
        q.post("a", "1", 1.0, 0.0)


def test_invalid_dur_and_cd_messages():
    q = _q()
    with pytest.raises(ValueError, match="dur"):
        q.post("a", 1, 0.0, 0.0)
    with pytest.raises(ValueError, match="dur"):
        q.post("a", 1, float("inf"), 0.0)
    with pytest.raises(ValueError, match="cd"):
        q.post("a", 1, 1.0, -0.1)
    with pytest.raises(ValueError, match="cd"):
        q.post("a", 1, 1.0, float("nan"))


def test_invalid_cap():
    with pytest.raises(ValueError, match="cap"):
        Cue(0)
    with pytest.raises(ValueError, match="cap"):
        Cue(-3)
    with pytest.raises(ValueError, match="cap"):
        Cue(1.5)


def test_invalid_tick_dt():
    q = _q()
    q.post("a", 1, 1.0, 0.0)
    with pytest.raises(ValueError, match="dt"):
        q.tick(float("nan"))
    with pytest.raises(ValueError, match="dt"):
        q.tick(-0.01)
    with pytest.raises(ValueError, match="dt"):
        q.tick(float("inf"))


# ---- tick 事件流语义 ---------------------------------------------------- #
def test_tick_returns_and_clears_frame_events():
    q = _q()
    q.post("a", 1, 0.5, 0.0)
    q.tick(0.0)  # 冲刷 a 的 start 事件
    q.post("b", 5, 0.2, 0.0)  # 抢占事件缓冲
    events = q.tick(0.1)
    assert [e["type"] for e in events] == ["preempt", "start"]
    assert q.tick(0.0) == []  # 帧缓冲已清空
    # 历史仍可追溯（含最初冲刷掉的 start）
    assert [e["type"] for e in q.history] == ["start", "preempt", "start"]


def test_finish_then_start_same_tick():
    q = _q()
    q.post("a", 1, 0.5, 0.0)
    q.post("b", 1, 0.5, 0.0)
    q.tick(0.0)  # 冲刷 a 的 start 事件
    events = q.tick(0.5)
    assert [e["type"] for e in events] == ["finish", "start"]
    assert events[0]["name"] == "a"
    assert events[1]["name"] == "b"
    # b 从下一帧才开始扣时长：再 tick(0.5) 才完成
    assert q.tick(0.5)[0]["type"] == "finish"
    assert q.active() is None


def test_idle_tick_is_empty_list():
    q = _q()
    assert q.tick(0.1) == []
    assert q.active() is None
