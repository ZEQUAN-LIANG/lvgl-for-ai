# Triage labels

每个标签字符串 = 它的规范角色名，用在票据文件的 `Labels:` 行。

| 标签 | 角色 |
| --- | --- |
| `needs-triage` | 维护者需要评估。 |
| `needs-info` | 等报告者补充信息。 |
| `ready-for-agent` | 规格完整，可交给 agent 离线执行。 |
| `ready-for-human` | 需要人来实现。 |
| `wontfix` | 不处理。 |

流转：未标的问题先到 `needs-triage`；从这里到 `needs-info`、`ready-for-agent`、
`ready-for-human` 或 `wontfix`。`needs-info` 在报告者回复后回 `needs-triage`。
