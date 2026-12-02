# Issue tracker — 本地 markdown

单个故事的票据是 `.scratch/<effort>/` 下的 markdown 文件。`<effort>` 是一次
effort 的短名（如 `esp32-s3-port`），执行技能（`to-tickets`、`triage`、
`to-spec`、`implement-spec`）读写该目录。

## 目录约定

```
.scratch/<effort>/
  <slug>.md          # 单张票据
```

票据是一份独立的 markdown，文件名是 slug（kebab-case）。文件头写：

```
# <标题>

State: open
Labels: <category> <state>
```

## 状态机

```
open ──▶ claimed ──▶ implemented ──▶ verifying ──▶ resolved
  │          │            │             │
  └──────────┴────────────┴─────────────┴──────────▶ blocked
```

- **open**：票据已建，尚未有人认领。
- **claimed**：有人（人或 agent）已认领，正在处理。
- **implemented**：代码/规格已完成，等待验证。
- **verifying**：正在验证实现是否满足票据。
- **resolved**：验证通过，票据关闭。
- **blocked**：被外部条件阻塞，票据保留，等待解除。

`blocked` 可以来自任何前驱状态；解除后回到前一个状态。

## 读取规则

- 执行技能启动时扫描 `.scratch/<effort>/` 下所有 `*.md`，按状态筛选。
- `triage` 只改状态标签，不删文件；关闭 = 标 `wontfix` 并写理由。
- 票据是本地文件，不进 Git（`.scratch/` 已在 `.gitignore`）；需要持久记录时用 `docs/agents/` 下的文档。
