# audiocue

## 题面（可直接粘贴）

提示音调度（优先级 + 抢占 + 冷却）。约束：同优先级按提交序，高优先级可抢占低优先级（逐事件可测）；冷却期内重复请求被拒绝且计数可测；抢占后剩余时长按比例保留（≤1e-12）；同帧多次提交确定性；1 万次操作不超过 300 ms；非法优先级可区分报错。 工作目录为仓库内的 audiocue/。 验收：cd audiocue && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd audiocue && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：音视频处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
