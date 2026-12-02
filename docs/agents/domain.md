# Domain docs

布局：**单上下文**。仓库根目录一个 `GLOSSARY.md` + `docs/adr/`。

## 消费者

- `domain-modeling` 技能读写 `GLOSSARY.md` 与 `docs/adr/`。
- 其他技能与 agent 在领域建模时读取它们。
- `CLAUDE.md` 的「每次会话先读」引导先读 `GLOSSARY.md`。

## ADR

放在 `docs/adr/`，命名 `NNNN-<slug>.md`（四位数字 + kebab-case slug）。
三条件触发记录：难以逆转、意外、真实权衡。
