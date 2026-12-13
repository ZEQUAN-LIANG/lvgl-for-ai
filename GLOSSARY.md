# LVGL Verify Loop 术语

本文件只记录当前 skill 特有的术语，不记录实现细节。

## Language

**真源（Source of truth）**：
用户界面的权威表示，在本项目中就是 `user/app/**/*.c`；工具不维护第二份场景或对象树真源。
_Avoid_: 场景真源、UI 文件

**应用变体（App variant）**：
同一个 engine 入口 `app_create` 下由 `user/app/<name>/app.json` 自动发现的用户界面实现，每个变体暴露 `void <name>_create(void)`；构建生成 `app_registry.inc`，不维护中心注册表。
_Avoid_: 页面、demo

**场景（Scenario）**：
描述一次运行输入与证据锚点的 JSON：`app`、可选的 `display`、以及 wait / click / drag / mark / snapshot 等步骤；它不是布局真源。
_Avoid_: UI 文件、工程文件

**宿主 SDK（Host SDK）**：
`dist/lvgl/<version>/` 下预编译的宿主静态库、公共头、`lv_conf.h` 与 `manifest.json`；预编译构建只依赖它和 GCC。
_Avoid_: 工具链、SDK 包

**Engine**：
`engine/` 编译出的 `lvgl_engine.exe`，负责初始化 LVGL、虚拟输入、录帧、timeline 与协议回执。
_Avoid_: 模拟器、运行时（与 Runtime 区分）

**运行时（Runtime）**：
Python 控制层的一个实例，驱动一个 engine 进程并对应一次会话；它不是 Web 重实现的渲染器。
_Avoid_: 渲染器、模拟器

**会话（Session）**：
`user/sessions/<id>/` 下的一次可重放录制，包含 manifest、帧、timeline、日志与标注；AI 与人类共用同一种证据格式。
_Avoid_: 录像、操作记录

**证据（Evidence）**：
会话目录里可供引用的产物：`manifest.json`、`build.log`、`timeline.ndjson`、`frame_diffs.ndjson`、`objects.ndjson`、`bindings.json`、`engine.log`、`frames/`、`snapshots/`、`annotations.json`。
_Avoid_: 测试结果、日志

**对象快照（Object snapshot）**：
录制时每张保留帧写一行到 `objects.ndjson` 的只读对象列表：`path`、`klass`、`rect`、`visible`、`name` 与实际注册的事件 dsc（事件码、回调地址）；快照不是查询通道，不支持实时对象树、`inspect` 或 `set`。
_Avoid_: 对象树、DOM、控件树

**事件绑定（Binding）**：
对象上一条事件与用户业务描述、效果、评论的组合；锚点是对象 `path` 与事件名，存放于 `user/bindings/<app>.json`，AI 读描述与评论后回读 `user/app/**/*.c`。实际回调名由符号解析补上，解析不到时只留地址。
_Avoid_: 监听器、信号连接、期望行为

**普通标注 / 事件标注**：
检视台的两种互斥标注方式。普通标注只画画面、不关联对象；事件标注只写业务描述、效果与评论，并在画面上点选对象。`Tab` 切换。
_Avoid_: 标注模式、画布模式

**标记与快照（Mark / Snapshot）**：
场景里的证据锚点；`mark` 在 timeline 上打点，`snapshot` 额外保存一张命名 PNG。
_Avoid_: 断言、检查点

**录制（Recording）**：
对已有会话的只读视图，通过 `Recording.open()` 读取 manifest、timeline、帧与标注；写标注是唯一可写入口。
_Avoid_: 回放器、播放器

**构建方式（Build mode）**：
源码构建（`engine/lvgl/<version>`，需要 CMake/Ninja/GCC）、预编译构建（`dist/lvgl/<version>`，只需要 GCC）或 `--no-build`（直接复用 engine）；实际选择写在 `build.log` 第一行。
_Avoid_: 编译模式、工具链

**版本包（Pack）**：
与 core 同一 Release 发布的预编译版本资产，包含 `dist/lvgl/<version>`、engine 和 `pack.json`；通过 sha256 校验。
_Avoid_: 安装包、SDK

**虚拟时间（Virtual time）**：
由 tick / wait 推进的确定性时钟，不依赖墙钟；动画、定时器和录制时间轴都以它为准。
_Avoid_: 模拟时间、假时钟

**离屏层（Off-screen layer）**：
LVGL 为一个对象单独申请的渲染缓冲，按对象区域分配并跟随对象生命周期；与绘制瞬间使用的临时缓冲、常规缓存不是同一概念。
_Avoid_: 离屏缓冲、图层、渲染层、离屏渲染

**验收（Acceptance）**：
由人类在对话中给出的界面标准；工具只提供环境、输入和证据，不输出 pass/fail、baseline 或 approval。
_Avoid_: 测试结论、通过率
