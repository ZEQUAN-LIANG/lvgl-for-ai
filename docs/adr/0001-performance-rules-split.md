# 0001 性能规则的分发方式：正文留开发树，发布包只带自包含硬规则与扫描器

## 背景

「避免离屏层」规则（`docs/performance/README.md`）同时服务两类读者：开发树里的 AI 与
写应用的人。发布包是 Claude Code skill，解到
`%USERPROFILE%\.claude\skills\lvgl-verify-loop`，包内的 AI 只能看到包内文件。规则正文
约百行，含「三档内存分配」「按对象的替代写法」「判断纪律」等内容，直接塞进 `SKILL.md`
会把入口契约变成手册。

## 决策

规则正文只留在开发树的 `docs/performance/README.md`。发布包只带两样东西：

- 根 `SKILL.md` 的「硬规则」节里一段自包含的硬规则（约 5 行），不出现指向
  `docs/performance/` 的链接。
- 随包分发的 `scripts/scan_lvgl_layers.py`，经 `scripts/release.py` 的
  `PACKAGE_TOOLS_FILES` 白名单进入包内 `scripts/`。

版本相关的符号细节写进 `docs/skill/api-nav/<version>.md` 的「样式」节（包内就是
`api-nav/<version>.md`），因为那里已经按 LVGL 版本校验过符号。

## 理由

- **发布包根目录只能有 `SKILL.md` 一个文件。** `scripts/release.py` 的
  `FORBIDDEN_TOP_LEVEL` 与 `check_hygiene()` 的根文件检查都强制这一点；把规则正文放
  根目录会直接让发布链路失败。
- **包内工具是白名单。** 只有 `PACKAGE_TOOLS_FILES` 里的脚本进入包内 `scripts/`；
  不新增目录、不扩大包的布局，扫描器按既有白名单机制分发即可。
- **两类读者入口不同。** 开发树读者从 `docs/performance/README.md` 进入，包内读者从
  `SKILL.md` 硬规则与 `api-nav/` 样式节进入；硬规则自包含，包内读者不需要、也读不到
  开发树文档。
- **扫描器是报告型工具。** 命中数不参与任何门限，退出码恒 0（路径或参数错误为 2），
  不接入 `lint.py`、`verify.py`、pre-commit 或 `bin/lvgl.cmd`。

## 后果

- 规则正文更新时只改开发树一处；包内硬规则若需要同步更新，在 `SKILL.md` 手工维护。
- 包内读者拿不到完整规则正文与判断纪律，只能看到硬规则摘要和版本符号；这是
  `SKILL.md` 必须保持自包含的原因。
- 新增触发项时，要同时检查扫描器 `NEUTRAL` 表、六个版本的 `api-nav` 样式节与
  `SKILL.md` 硬规则三处。
