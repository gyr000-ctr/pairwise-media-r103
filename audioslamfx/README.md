# audioslamfx

## 题面（可直接粘贴）

打击音效合成（瞬态 + 衰减尾音）。约束：瞬态包络在起始 N 样本内严格递减且首样本为峰值（≤1e-12）；尾音按指数衰减且 RT 与解析式 ≤1e-9；两段拼接处连续（相邻差有上界）；总能量与解析 ≤1%；100 万样本不超过 600 ms；非法衰减常数可区分报错。 工作目录为仓库内的 audioslamfx/。 验收：cd audioslamfx && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd audioslamfx && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：音视频处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
