# audiosplice

## 题面（可直接粘贴）

拼接（交叉淡化 + 零相位）。约束：接缝处交叉淡化权重和为 1（≤1e-12）且无爆音（相邻差有上界）；拼接后长度等于解析式（≤1e-12）；非接缝区逐样本不变（≤1e-12）；淡化长度为 0 时退化为硬切（可测）；100 万样本不超过 700 ms；非法淡化长度可区分报错。 工作目录为仓库内的 audiosplice/。 验收：cd audiosplice && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd audiosplice && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：音视频处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
