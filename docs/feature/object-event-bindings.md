# 对象 / 事件绑定检视：设计说明

状态：**已按本稿实现**（engine 对象快照 + 事件枚举、`user/bindings/<app>.json`、会话证据索引、`bindings.py`、网页端普通标注 / 事件标注双模式）。实现相对本稿的取舍：不写 `trees/<label>.json`；对象行只覆盖保留帧；回调名由 `addr2line` 解析、失败降级为地址；实测当前 exe 未开 ASLR（`module_base` 固定 `0x400000`），协议仍报基址以便将来平移。
原型：[console-inspect.prototype.html](console-inspect.prototype.html)
数据：原型数据是 mock；画面帧来自会话 `20261120-222307-6f48`（xiaohongshu / LVGL 9.6 / 800×600）。

---

## 1. 要解决的问题

现在工具能给出渲染帧、timeline、diff 和 pointer 命中，但**没有对象级的语义**：

- 人看得到画面，不知道当前界面有哪些对象；
- 知道某个区域点了会发生什么，但不知道它绑到了哪个函数、还有哪些事件；
- 用圈选标注只能说明"这块区域"，缺少对象/事件/函数的粒度；
- 写 C 应用时，AI 能读源码，但人没办法用同一个粒度把自己的业务意图说清楚；
- 用户对某条绑定的判断（"这个回调不对""效果不对"）没有统一的地方可写，AI 也读不到。

这个特性的目标是：**点画面里的任意元素，立即看到它的实际对象和实际事件；在同一张小卡片里写业务描述、效果和评论；普通标注单独画画面，不混进事件。** 这些内容保存为绑定数据，AI 直接读取，不依赖复制粘贴。LVGL C 应用保持标准写法，不为了对象名或绑定清单额外改代码。

### 1.1 给 AI 的输入 vs 给程序的索引

这些数据不是全部都给 AI 读的：

- **给程序的**：对象目录、绑定表、事件 dsc、rect、合成路径、每条绑定的实际回调。网页端用它们做命中、渲染、索引；工具/命令用它们做查询。
- **给 AI 的**：业务描述、效果、评论，加上对象 `path` / `event` 锚点。没有额外的一层意见数据；业务描述和评论就是用户意见。
- AI 拿到这些之后，**重新读 `user/app/**/*.c`（真源）**，按锚点定位回调，再按业务描述和评论修改。AI 不需要消费整张对象表。
- 因此会话证据 / 命令输出要**先突出业务描述和评论**，完整 `objects` 只作为程序索引放在后面；页面不再放 JSON 查看器。

### 1.2 设计依据

- Unity：Inspector 的 UnityEvent 槽位（target → method → 参数）、Event Debugger 的 Event Callbacks / Event Propagation Paths；Animator 状态机图。
- Unreal：Widget Tree + Details 的 Events 区域；Event Graph 的事件节点 → 执行线 → 函数节点。
- Godot：Signals dock 的 `signal → target → method` 连接表；Remote 对象树。
- SquareLine Studio / EEZ Studio：Events 面板的 trigger + action 行、生成的 `*_event_cb` 命名。

取舍：全屏节点图在 20–100 个对象时会变成蜘蛛网；检查器一次只能看一个对象。最终选择**画布点选 + 小卡片 + 局部触发链 + 业务描述 / 评论**，全局节点图暂不做。

---

## 2. 实际效果（单页原型）

打开 `console-inspect.prototype.html`：和现有检视台同一布局，顶部仍是会话 / 应用 / 录制；在**"应用管理"旁边**是 `普通标注 / 事件标注` 切换，紧挨着新增的"帮助"按钮。这里只有两种标注方式：`Tab` 切换，也可以点顶部按钮。

1. **普通标注**：画面直接进入画板，右侧只保留"标注"和"白板与证据"。
   - 对象悬停、选中框、对象侧栏、绑定计数、时间线整体不显示；HUD 只写"普通标注：画面标注不关联事件"。
   - 工具是画笔 / 矩形 / 椭圆 / 箭头 / 直线 / 高亮 / 文字，带颜色、笔粗、字号、撤销 / 重做 / 清空。
   - 保存标注只带帧号、图形和文字；**不绑定对象或事件**。已保存标注可点击跳帧。
   - 种子标注在 `follow_btn_3` 上：红框 + 箭头 + "应该变成已关注"，只用来说明渲染哪里不对。
2. **事件标注**：帧上的标注画布整体隐藏，右侧只显示"对象与事件"和"白板与证据"。
   - 鼠标悬停预览"点击会选中的对象"；点击取**层级最深、面积最小**的对象，父子重叠不会挡住子对象。
   - 小卡片：类图标、对象名、类、路径、实际事件、回调、状态徽章。
   - 可直接修改"业务描述（给 AI）"和"效果"；可加"评论说明"。只有业务描述、效果和评论，没有额外的分类按钮。
   - 详情抽屉按需打开；卡片和详情只处理事件、业务描述和评论，不混入普通标注。
3. **切换与帮助**：顶部"应用管理"旁边的分段按钮点击切换；`Tab` 切换。顶部"帮助"打开说明和快捷键；HUD 会写明当前模式及"会/不会显示什么"。
4. **白板**：按 `W` 或右侧"白板与证据"打开；作用域是"这一帧 / 这一段 / 全局"，工具与标注一致，白底黑字，保存后进入白板列表；文字是 AI 主要读的内容。
5. **事件侧栏**：只有"对象与事件"和"白板与证据"；没有额外的意见列表或计数。
6. **同一份证据**：普通标注、白板、业务描述、效果、评论、对象路径都在一个页面里；页面不提供 JSON 查看器，也没有复制按钮，AI 通过命令和会话证据读取。
7. **父子重叠与面包屑**：只在事件标注模式生效；HUD 面包屑可以点回父级；"显示全部对象轮廓"是可选开关，默认关闭。
8. **单页**：没有第二个网页，也没有 B/C 变体、全局矩阵或状态图例。两种标注方式共用帧、slider、关键画面、时间线和白板。

### 2.1 现有原型的限制

- 数据是 mock，实际回调名、文件行号、frame 都是示例。
- 标注、白板、业务描述、效果、评论只存在内存，刷新会丢；正式实现分别写入现有 annotations / whiteboards 证据和 `user/bindings/<app>.json`。
- 原型没有接 engine，也没有真实对象快照；点击命中用的是 mock 的 `rect`。
- "这一段"白板的作用域固定为帧 8–14，原型没有范围选择 UI。
- 普通标注 / 事件标注的显示切换、标注画布、白板都是前端交互；正式实现沿用 `page_render.py → MODEL_JSON` 和现有 annotations / whiteboards 路由，非录制态仍不可写。
- 普通标注只画画面，不带对象/事件锚点；事件标注只写业务描述/效果/评论，不显示画面标注。两边不互相串。
- 命名自动：对象有原生 `name` 就用原生，没有就用合成名；原型用 `search_btn` 演示 `lv_button#4` 和 `main_screen/header/lv_button#4`，不提供命名模式选择。
- 标注画布用自写 Canvas 简化；正式页面继续用 Fabric.js，不引入第二套绘制库。

---

## 3. 交互规则

### 3.1 坐标与命中（事件标注）

画面帧是 800×600（或会话 `display`），网页端按比例映射点击坐标：

```text
x = (clientX - stage.left) / stage.width  * display.width
y = (clientY - stage.top)  / stage.height * display.height
```

命中规则：

1. 收集所有 `visible != false` 且矩形包含 `(x, y)` 的对象；
2. 按**层级深度降序**排序；
3. 同深度按**面积升序**排序；
4. 取第一个；没有命中时回退到屏幕根对象。

这解决三件事：

- 父容器覆盖整个区域时，子对象仍然可点；
- 同级兄弟重叠时，优先选较小的那个；
- 点击屏幕空白（根对象之外的背景）时仍有明确的对象（根），不会"什么都没发生"。

### 3.2 面包屑与详情（事件标注）

- 标题下显示 `main_screen / feed_list / note_row_1 / follow_btn_1`，每一段可点击，用来选父级。
- 悬停框先提示"会选中谁"；点击后卡片跟着鼠标出现，并自动避开视口边缘。
- 右侧详情默认关闭；只有卡片"详情"或头部"详情"才打开。

### 3.3 卡片上的编辑（事件标注）

- 业务描述：自然语言，写"这个事件触发后 AI 应该实现什么"。
- 效果：用户能看到的结果，例如切页、改值、弹窗、刷新按钮。
- 评论说明：一条或多条，按轮次记录；没有评论时不显示任何占位文字。

---

## 4. 数据模型

### 4.1 对象

```json
{
  "id": "tab_discover",
  "name": "tab_discover",
  "alias": "发现页签",
  "path": "main_screen/header/tab_discover",
  "klass": "lv_button",
  "parent": "header",
  "rect": [388, 51, 40, 22],
  "visible": true,
  "text": "发现",
  "value": null,
  "checked": null,
  "key": true
}
```

- `name`：9.2+ 应用设置了 `lv_obj_set_name` 时为原生名字；否则为空。
- `path`：会话内稳定标识。**每一段优先用原生 name，缺失的段自动用 `类#序号`**，例如 `search_btn` -> `main_screen/header/lv_button#4`。
- **不提供"原生 / 合成"命名模式选择**：有原生 name 就用原生，没有就自动合成；应用代码不需要为了命名加调用。
- `alias`：可选的显示别名，只影响显示，不改锚点；不是命名模式开关。
- `rect`：屏幕绝对坐标 `[x, y, w, h]`。
- `key`：关键对象，用于星标和快速定位。

### 4.2 绑定

```json
{
  "event": "LV_EVENT_CLICKED",
  "actual": {
    "cb": "feed_tab_event_cb",
    "file": "user/app/xiaohongshu/feed.c:41",
    "userData": "tab=discover",
    "internal": false
  },
  "business": "保持当前发现流，并回到顶部",
  "effect": "滚动到顶 / 保持选中",
  "comments": [
    { "text": "这里的滚动位置要保留", "round": 7, "author": "user" }
  ]
}
```

- `actual` 是运行时证据：对象上实际注册的回调、文件位置、`user_data`。
- `business` 和 `effect` 是用户 / AI 写的业务描述，AI 直接读取。
- `comments` 是评论说明。

### 4.3 存放位置

应用级：`user/bindings/<app>.json`（用户已确认）。

```json
{
  "schema": "lvgl-verify-loop-bindings-v1",
  "app": "xiaohongshu",
  "business": "小红书发现流：顶部切换关注 / 发现 / 附近；...",
  "objects": {
    "main_screen/header/tab_discover": {
      "alias": "发现页签",
      "key": true,
      "bindings": [
        {
          "event": "LV_EVENT_CLICKED",
          "business": "保持当前发现流，并回到顶部",
          "effect": "滚动到顶 / 保持选中",
          "comments": []
        }
      ]
    }
  }
}
```

- 会话开始时把当前文件快照到会话证据；会话中新增的评论写入 session evidence，并在保存时合并回应用文件。
- 页面显示"当前文件 vs 会话快照"的差异，避免回看时被后续修改污染。
- 锚点用 `path`；`alias` 是显示名，不参与匹配。

### 4.4 命令与会话证据（建议）

页面不再提供 JSON 查看器或"查看 JSON"按钮；AI 直接调用命令或读会话证据。命令分工：

- `bindings descriptions`：给 AI 的输入（业务描述、效果、评论、对象 `path` / `event`）；
- `bindings list` / `bindings get`：给程序/网页端/工具的对象索引和绑定表；
- `bindings comment`：写评论说明。

```bash
python -I scripts/bindings.py descriptions --app xiaohongshu --json   # 给 AI：业务描述 + 效果 + 评论 + 锚点
python -I scripts/bindings.py list --app xiaohongshu --json           # 给程序：完整对象索引
python -I scripts/bindings.py get main_screen/header/tab_discover --json
python -I scripts/bindings.py comment main_screen/header/tab_discover LV_EVENT_CLICKED --text "这里要保留滚动位置"
```

命令 / 证据输出示例（`descriptions` 是给 AI 的；`objects` 是程序索引；不是页面视图）：

```json
{
  "session": "20261120-222307-6f48",
  "app": "xiaohongshu",
  "frame": 12,
  "ai_next": "按 path/event 回读 user/app/**/*.c，定位并修改回调",
  "descriptions": [
    {
      "path": "main_screen/feed_list/note_row_3/follow_btn_3",
      "event": "LV_EVENT_CLICKED",
      "business": "关注作者",
      "effect": "关注作者 / 刷新按钮",
      "comments": ["点击后闪了一下，又变回关注"]
    }
  ],
  "objects": [ { "id": "...", "bindings": [ "..." ] } ]
}
```

页面只展示人需要的内容：对象、事件、业务描述、效果、评论、标注和白板；完整对象表只给程序/工具，不进入页面。

---

## 5. LVGL 实现

这一节说明"实际对象和实际事件"从哪里来。宿主实现分为三层：engine 只读快照、Python 控制层整理证据、网页端只做视图。

### 5.1 对象目录（只读快照）

录制时，**每一张保留帧**都写一份**完整对象列表**到 `user/sessions/<id>/objects.ndjson`（一行一帧），不跨帧去重：

```json
{"frame_no":12,"t_ms":580,"objects":[{"id":"tab_discover","path":"main_screen/header/tab_discover","klass":"lv_button","parent":"header","rect":[388,51,40,22],"visible":true,"text":"发现"}, ...]}
```

- 遍历：9.x 用 `lv_obj_get_child_count()` + `lv_obj_get_child()`；8.x 用 `lv_obj_get_child_cnt()` + `lv_obj_get_child()`。
- 层级：`parent` + 子对象顺序；网页端自己建树。
- 属性：`class`、`name`（9.2+ `lv_obj_get_name`）、`rect`（屏幕绝对坐标）、`visible`、`text`（label/button）、`value`（slider/bar/arc）、`checked`（checkbox/switch）。
- 不读颜色和样式：跨版本差异大，对"绑定关系"没有帮助。
- 命名自动：每段优先原生 `name`，缺失的段用 `类#序号` 合成；不提供命名模式选择，也不要求应用加 `lv_obj_set_name`。`alias` 只影响显示。
- 合成段在布局变化后可能漂移；网页端对含合成段的对象显示"自动合成 / 可能漂移"，不能静默错位。
- 当前录制是 changed-only：只有写入 PNG 的保留帧才有对象行。如果要求连像素没变化的虚拟帧也保留完整对象，需要把对象记录从帧保留策略里拆出来（按虚拟帧写 `objects.ndjson`），体积更大；这是待确认项。
- 体积：600 帧 × 80 对象 × 约 150 B ≈ 7 MB 文本；用户明确要求"每一帧完整"，因此不做跨帧去重，靠 `LVGL_VERIFY_LOOP_MAX_FRAMES` 和会话保留策略控制。

这一步需要改写仓库现有硬约束：从"没有对象树、`inspect`、属性读取"改为"**只读、快照式、非查询通道**"——允许 engine 在证据里写对象快照，不提供实时查询、`set`、`param`、对象树远程访问；精确逻辑状态仍只能由用户 `printf` 到 `engine.log`。

### 5.2 对象上实际注册的事件

事件描述符（event dsc）挂在对象上，但各版本能读到的程度不同：

| 版本 | 能拿到 | 说明 |
| --- | --- | --- |
| 9.1 | `lv_obj_get_event_count`、`lv_obj_get_event_dsc`、`lv_event_dsc_get_cb`、`lv_event_dsc_get_user_data`；`lv_event_dsc_t` 在公开头里，含 `filter` | 可直接读事件码 |
| 9.4 / 9.5 / 9.6 | 四个公开 getter；`filter` 在 `lv_event_private.h` | adapter 已有 include 私有头的先例 |
| 8.3 / 8.4 | 没有公开枚举 API；`obj->spec_attr->event_dsc` 与 `event_dsc_cnt` 在公开头里，dsc 结构在 `lv_event.c` | 用版本内镜像结构读 `cb / user_data / filter`，属于私有布局耦合 |

要点：

- **事件码 `filter`**：9.1 公开；9.4–9.6 需要私有头；8.x 需要镜像结构。没有公开的 `lv_event_dsc_get_filter`。
- **回调名**：运行时只有函数指针。构建是 `RelWithDebInfo`，可以用 `nm` / `addr2line` 把地址解析成函数名和 `user/app/...` 文件行；预编译构建的 exe 也保留 COFF 符号。ASLR 开启（`DYNAMIC_BASE + HIGH_ENTROPY_VA`），engine 要在 `ready` 里报一个已知函数地址或模块基址，Python 侧做地址平移。
- **内部回调**：枚举结果包含 LVGL 内部注册的回调（例如 observer 的 `unsubscribe_on_delete_cb`），不等于用户写的绑定。用符号来源/文件路径过滤，或单独标成"LVGL 内部"，不计入用户绑定。
- **事件码名称**：9.4+ 有 `lv_event_code_get_name()`；9.1/8.x 用版本表。自定义事件用 `lv_event_register_id()` 注册，名称显示为未知。
- **多版本**：9.2+ 有对象名；9.1/8.x 没有。8.x 的事件枚举需要镜像结构，必须加版本边界测试。

### 5.3 为什么点名要用工具侧命中，而不是改 LVGL

点击选中的规则是"最深 + 最小面积"，只需要每个对象的 `rect` 和父子关系。网页端已经有对象快照，直接在 Python/JS 里算即可；不需要改 LVGL 的 hit test，也不需要给每个对象加回调。这样：

- 父容器不会挡住子对象；
- 同级重叠可以选较小的；
- 悬停预览和点击使用同一套规则；
- 不改变应用行为，符合"证据优先"。

### 5.4 证据与协议落点

- engine：`engine/adapter/adapter.h` 新增只读快照接口；`adapter_9x.c` / `adapter_8x.c` 实现遍历、名字、属性、事件 dsc；`engine/core/main.c` / `session.c` / `timeline.c` 写证据。
- 证据文件：`objects.ndjson` 一行一帧，`objects` 为该帧完整对象列表，不跨帧去重；`trees/<label>.json` 只作为 snapshot 的伴生快照。在 `console/control/session_schema.py` 登记 `ARTIFACT_FILES`，`recording.py` 读取，`evidence.py` 建索引，`session_report.py` 暴露。
- 绑定与评论：新增 `console/control/bindings.py`（validate/save/merge），存 `user/bindings/<app>.json`；网页端通过现有 `routes.py → webapp.py → replay_model.py → page_render.py` 链路读取，不新增协议客户端。
- 会话证据：`session_index` 增加 `bindings` 索引；AI 读取顺序与现有 annotations/whiteboards 一致：先读业务描述/评论，再按需打开对象帧。

### 5.5 页面形态

- **单页**：现有检视台页面直接加对象检查和绘制，不新增第二个页面、第二套协议客户端或第二套路由。
- **两种标注方式**：`普通标注` / `事件标注`。切换放在**顶部 masthead、`应用管理` 旁边**；`帮助` 紧挨着切换。两者用 `Tab` 切换。
- **普通标注**：`#draw-canvas` 可见并接管 pointer；对象悬停、选中框、对象侧栏、绑定计数、时间线整体隐藏；右侧只显示"标注"和"白板与证据"。
- **事件标注**：`#draw-canvas` 整体隐藏；对象命中、悬停、点击卡片、详情正常工作；右侧显示"对象与事件""白板与证据"，标注块隐藏；时间线显示。
- **互斥显示**：普通标注不显示任何事件/绑定 UI；事件标注不显示任何画面标注。不是用透明度或开关叠在一起，而是按模式隐藏 DOM 图层。
- **标注不关联事件**：普通标注只保存帧号、图形、文字；不写 `object_id` / `event` / 锚点。事件标注只保存绑定级业务描述、效果、评论。
- **右侧编号**：普通标注是 `01 标注 / 02 白板`；事件标注是 `01 对象与事件 / 02 白板`。
- **白板**：两种模式都可按 `W` 打开；沿用 `frame / range / global` 作用域，文字是 AI 主读内容。
- **状态徽章**只出现在事件标注模式的绑定行和会话证据里。
- **时间线**只在事件标注模式显示输入行；普通标注隐藏整个时间线，用 slider / 关键画面跳帧。
- **可用性规则**（唯一真源 `console/web/mode_policy.py:availability`，网页端同一份规则在 `inspect_logic.js:modeAvailability`）：
  - `普通标注` 仅在「有帧、处于回放、未在关键画面」时可用；
  - `事件标注` 另外要求该会话是录制会话（`recorded`）且已有对象快照；
  - live 测试 / 录制期间两种模式都不可用，模式按钮 `disabled` + 灰色，`Tab` 不切换（把 `Tab` 让给 LVGL 焦点键）；
  - 不可用模式不显示对象层、悬停框、选中框、对象卡片与详情抽屉；
  - 写入接口在 live 期间一律 409 `live_active`，`GET` 不受影响；停止后自动恢复。
- 标注和白板继续走现有 annotations / whiteboards 证据；对象和绑定走新的只读快照 + `user/bindings/<app>.json`。

### 5.6 与现有检视台网页的融合点

不新建页面，直接改现有 `console/web/templates/page.html` 和 `page_render.py`。两种标注方式的切换放在 masthead 的"应用管理"旁边，"帮助"紧挨着切换。

| 现有位置 | 融合方式 |
| --- | --- |
| `.masthead` | 在 `.manage-btn` 后加"普通标注 / 事件标注"两段式按钮和"帮助"按钮；不要放在 stage 工具条里 |
| `#replay` / `#stage` | `data-mode` 只有 `draw` / `event` 两个值；切换只改变指针归属和图层可见性 |
| `#draw-layer` / `#draw-canvas` | 普通标注才显示并接管 pointer；事件标注整体 `hidden`，不是调透明度 |
| `#annotation-form` | 保留工具和颜色；**不加锚点 chip**；保存只写帧号、图形、文字，不写对象 / 事件 |
| `.viewer-side` | 普通标注隐藏"对象与事件"；事件标注隐藏标注块；用 `display: none` 互斥，不靠 order |
| `#whiteboard` / `wbBoard` | 不换实现；两种模式都可按 `W` 打开，保存走现有 whiteboards 路由 |
| `#diff-layer` | 保留只读 diff 开关；事件标注的对象轮廓是独立图层，不混进 diff |
| `#timeline` | 事件标注显示输入行；普通标注整个时间线隐藏，用 slider / 关键画面跳帧 |
| `MODEL_JSON` / `page_render.py` | `MODEL` 增加 `objects`（按帧索引）、`bindings`；`page_render.py` 只渲染首帧骨架，切帧时由页面 JS 取对应帧对象 |
| `replay_model.py` / `evidence.py` | 读取 `objects.ndjson`、`bindings` 快照和 `annotations` / `whiteboards`；不新增协议客户端 |
| `routes.py` / `webapp.py` | 增加 `bindings` 读 / 写接口；标注、白板沿用现有 `/annotations`、`/whiteboards` |
| 命名 | 不提供"原生 / 合成"选择：每段有 `name` 用 `name`，没有用 `类#序号`；页面只显示自动结果 |
| 键盘 | `Tab` 切换两种标注方式，`W` 白板，`[ ]` / 左右切帧，`Esc` 关浮层；输入框内不拦截 |

关键点：**模式只做两件事**——谁接收 pointer、哪些 DOM 可见。普通标注不渲染事件 / 绑定；事件标注不渲染 draw canvas。帧、timeline、annotations、whiteboards 的数据路径不变。

live / test / 单张 snapshot 没有会话对象快照时，事件标注不可用；普通标注按现有 annotations 的锁定规则处理。不要用 live 帧做对象命中。

---

## 6. 边界、风险与未决

1. **私有结构耦合**：9.4–9.6 的 `filter` 和 8.x 的 dsc 镜像都依赖 LVGL 私有布局；必须有版本边界测试，跨版本只比较语义，不比较像素。
2. **符号解析**：`nm` / `addr2line` 依赖构建产物符号；被 strip 时降级为"回调 0x…（无法解析）"，不要让会话失败。ASLR 基址要处理。
3. **内部回调**：observer/清理逻辑会挂 dsc；必须和用户绑定分开，否则"绑定清单"会误导。
4. **锚点漂移**：8.x/9.1 没有名字，布局一改合成段就变；页面要显式标"自动合成 / 可能漂移"，提示布局改动后锚点可能变；不提供命名模式或人工重挂，必要时重新录制。
5. **性能**：用户要求每张保留帧完整对象，因此不做跨帧去重；600 帧 × 80 对象 × 约 150 B ≈ 7 MB 文本，靠 `MAX_FRAMES` 和保留策略控制。若连未变化虚拟帧也要对象行，体积更大，需要单独开关。
6. **业务描述与 AI**：AI 主要读业务描述、效果、评论和 `path`/`event`，然后回读 `user/app/**/*.c`；完整 `objects`/`bindings` 是程序索引，不是 AI 的逐条阅读对象。命令要分清 `bindings descriptions`（AI）和 `bindings list/get`（程序）。
7. **工具中立性**：工具只提供环境、输入和证据，不输出 pass/fail；AI 读业务描述和评论后自己决定怎么改。
8. **是否还需要全局信号图**：当前触发链是"对象 → 事件 → 实际回调 → 业务描述 → 效果"的局部链；全局图暂不做。
9. **未变化帧的对象行**：当前只对保留帧写完整对象；如果"每一帧"包含像素未变化的虚拟帧，需要拆分对象记录和 PNG 保留策略；这会显著增加证据体积，待确认。

---

## 7. 原型使用

```text
docs/feature/console-inspect.prototype.html
```

直接双击打开，或：

```bash
start "" "docs/feature/console-inspect.prototype.html"
```

可以试：

1. **普通标注**：默认就在普通标注。顶部"应用管理"旁边能看到 `普通标注 / 事件标注`；直接在画面上画框、箭头或写字；右侧只有"标注"和"白板与证据"，看不到对象、事件或时间线。
2. **切换**：按 `Tab` 或点"事件标注"；画面标注整体消失，右侧出现"对象与事件"和"白板与证据"。再按 `Tab` 回普通标注，事件侧栏消失、画面标注回来。
3. **事件标注**：点"发现"、笔记里的"关注"、底部"首页"——小卡片显示实际事件和回调；改业务描述 / 效果、加评论；点 `⧉` 打开详情。卡片和详情只处理事件、业务描述和评论。
4. **帮助**：点最上面"帮助"（"应用管理"右边）看两种标注方式的说明和全部快捷键。
5. **白板**：按 `W` 或右侧"白板与证据"打开；选"这一帧 / 这一段 / 全局"，画两笔并写一句话，保存。
6. **时间线**：只在事件标注模式显示；点 pointer / key 行跳帧并选中对象。普通标注隐藏时间线，用 slider / 关键画面跳帧。
7. **自动命名**：点右上角搜索按钮（没有原生 `name`）——显示名自动变成 `lv_button#4`，路径是 `main_screen/header/lv_button#4`；页面没有"原生 / 合成"下拉。

---

## 8. 已定决策（本轮讨论）

| 决策 | 结论 |
| --- | --- |
| 读者 | 人优先；AI 读业务描述/评论 + 回读 C 代码；程序读对象索引 |
| 对象/事件来源 | 运行时只读快照 + 事件 dsc 枚举；不改应用写法 |
| 对象快照粒度 | 录制时每一张保留帧写完整对象到 `user/sessions/<id>/objects.ndjson`；不跨帧去重 |
| 对象名 | 自动：有原生 `name` 用原生，没有用合成段；不提供命名模式选择；别名只影响显示 |
| 事件码/回调名 | 事件 dsc + 私有/镜像结构读 filter；`nm`/`addr2line` 解析回调名 |
| 命中规则 | 工具侧几何命中：最深 + 最小面积；面包屑回父级 |
| 默认形态 | 默认普通标注；只有事件标注才显示点击小卡片和详情 |
| 全屏列表 | 不做；B/C 变体和图例已删 |
| 存放 | `user/bindings/<app>.json`；会话快照；会话证据 |
| AI 输入 | 业务描述/效果/评论 + 对象 `path`/`event`；完整对象表给程序；AI 回读 `user/app/**/*.c` |
| 页面 JSON | 不做"查看 JSON"按钮和查看器；AI 走命令 / 会话证据，页面只展示对象、业务和标注 |
| 改名 | "后果" → "效果"；"期望行为" → "业务描述（给 AI）" |
| 网页融合 | 单页：现有检视台里加对象检查、标注和白板；不新增第二个网页 |
| 标注方式 | 普通标注 / 事件标注；默认普通标注；`Tab` 切换；切换在 masthead 的"应用管理"旁边 |
| 标注与事件分离 | 普通标注不显示对象 / 事件，也不存对象锚点；事件标注不显示画面标注，只写业务描述 / 效果 / 评论 |
| 白板 | 两种标注方式都可 `W` 打开；保留 `frame / range / global` 三种作用域；文字优先给 AI |
| 帮助 | 顶部 masthead、`应用管理` 旁新增"帮助"；内容含两种标注方式和快捷键 |
| 原型 | 单页原型在 `docs/feature/console-inspect.prototype.html`；旧的对象单页原型不再作为入口 |

---

## 9. 待定

1. `bindings` 命令的具体路径/参数/返回 schema。
2. 普通标注是否需要在文字里引用对象路径（当前不做，完全靠用户写的文字；事件信息只走事件标注）。
3. 8.x 镜像结构和 9.4+ 私有头是否作为正式支持路径，还是只在开发树启用。
4. 预编译模式是否统一加 `-g` 以便 `addr2line`。
5. 对象快照是否要覆盖像素未变化的虚拟帧（当前只覆盖保留帧）；如果覆盖，证据体积和保留策略怎么控制。
6. 标注方式是否写进 URL（例如 `?mode=event`）或会话状态；刷新后是否保持上次模式。
7. "这一段"白板的范围选择 UI：沿用现有起点 / 终点 chip，还是用 slider 区间。
