# 高性能写法：避免离屏层

只关心一件事：别让普通控件走 `transform` / `opa_layered` 一类会开离屏层的路径。
离屏层按对象区域分配，跟随对象生命周期；对象越大、刷新越频繁、带子对象越多，代价越高。
写缩放、旋转、斜切、整体透明、混合/遮罩、动画的代码前读本文；写完后跑一次扫描器，
报告不判失败。

## 1. 三档内存分配

**第一档：离屏层（要避开）。** 命中即为对象申请一层缓冲，直到样式被重置或对象删除：

- `transform_scale_x/y`（非 256）、`transform_rotation`（非 0）、`transform_skew_x/y`（非 0）；V8 是 `transform_zoom`（非 256）/ `transform_angle`（非 0）。
- `opa_layered` 非 255：为对象单独分配一层，替代通常是普通 `opa`。
- `blend_mode` 非 `LV_BLEND_MODE_NORMAL`：混合模式需要独立缓冲。
- `bitmap_mask_src` 非 `NULL`：位图遮罩需要独立缓冲。
- `clip_corner` 为 `true`：圆角裁剪按条带切出缓冲。

**第二档：绘制期临时缓冲（不是禁令）。** `arc`、`border`、`shadow`、`mask_rect`、无硬件加速时的图片变换，在绘制瞬间用临时缓冲，有上限、随绘制结束释放。该用就用，只要不在同一帧堆很多大面积对象反复重绘。

**第三档：缓存（正常开销）。** 渐变描述符、图片解码结果、字体位图。

三档的差别是生命周期与规模：第一档跟着对象活，后两档跟着一次绘制或一次资源使用。

## 2. 触发项

| 样式属性 | 中性值（不报） | 开层原因 |
|---|---|---|
| `transform_scale_x` / `transform_scale_y` | `256` | TRANSFORM 整块层 |
| `transform_scale`（合并 setter，一次设 x/y） | `256` | TRANSFORM 整块层 |
| `transform_rotation` | `0` | TRANSFORM 整块层 |
| `transform_skew_x` / `transform_skew_y` | `0` | TRANSFORM 整块层 |
| `transform_zoom`（V8） | `256` | TRANSFORM 整块层 |
| `transform_angle`（V8） | `0` | TRANSFORM 整块层 |
| `opa_layered` | `255` / `LV_OPA_COVER` | SIMPLE 分块层 |
| `blend_mode` | `LV_BLEND_MODE_NORMAL` | SIMPLE 层 |
| `bitmap_mask_src` | `NULL` | SIMPLE 层 |
| `clip_corner` | `false` / `0` | 顶/底条带层 |

V8 没有 `transform_skew_*`；V9 的 `transform_zoom` / `transform_angle` 只是 `lv_api_map_v8.h` 里到 `transform_scale` / `transform_rotation` 的兼容宏，不是独立样式属性。V9 另有合并 setter `lv_obj_set_style_transform_scale()`，一次设 x/y 两轴，非 `256` 同样开层。字面中性值不报，变量与三元表达式一律报（值可能不是中性）。

`clip_corner` 严格来说要圆角大于 0 且带子对象才开层；扫描器不做这个推断（子对象可能跨函数创建），报告里包含三条件未全满足的情况，需自行判断。

## 3. 按对象的替代写法

### 图片

- 缩放/旋转用图片自己的 API：V9 `lv_image_set_scale` / `lv_image_set_rotation`，V8 `lv_img_set_zoom` / `lv_img_set_angle`。改的是图片绘制参数，不开对象层。
- 与对象 `transform` 是近似等价，不是逐像素等价：V9 图片缩放在插值路径上与 V8 不完全一致，边缘像素会有差异；V9 旋转只有 AA 边缘差异。像素级验收前先说明这是近似等价。
- 轴点用图片的 pivot（V9 `lv_image_set_pivot` / V8 `lv_img_set_pivot`），不是对象 `transform_pivot_*`。
- 透明度优先 `img_opa`；整对象淡出用 `opa`。
- 小图放大到很大时，换更大的源图或预缩放资源，不靠运行时缩放撑分辨率。

### 容器 / 面板 / 卡片

- 用 `set_size` / `align` / `pos` 达成变大变小；`opa` 做淡入淡出；`bg_color` / `border` / `radius` 做外观。
- 不要缩放带子对象的容器：子对象跟着重采样，文字最先糊，离屏层面积按整块容器分配。需要整体放大的效果，改成逐项改尺寸或改布局。
- 容器旋转/斜切没有等价替代，属于保留并说明代价。

### 文本 / 标签

- 放大缩小用字号（`text_font_size`）与 `pos` 重排；淡出用 `opa`。
- 文本旋转、斜切没有替代；斜体用字体本身，不要用 `transform_skew_*` 伪造。
- 字号动画每帧重排文本，比缩放动画重，但不开层；帧率敏感处优先静态字号加位移。

### 按钮 / 交互控件

- 按压反馈用 `translate_x/y`（几个像素）+ `opa` + `bg_color` / `border` 变化，不要缩放按钮。
- 需要弹一下的手感时，位移加阴影/边框变化已足够。
- 按钮内文字跟着缩放会先糊。

### arc / bar / slider / chart

- 进度、指针、刻度用 value / range / width 的动画表达，不要用旋转或缩放伪造。
- 环形进度用 arc 的 `value` 与 `arc_width`；柱状用 bar 的 `value`；slider 用 `value` 与 knob 样式。
- 这类控件整体旋转没有替代，属于保留项。

### 动画与样式路径

- 动画回调（`lv_anim_set_exec_cb`）里不写 `transform_*`；换成本文对应的 setter（图片缩放、`lv_obj_set_x/y`、`opa`）。
- `lv_style_set_*` 里不写 transform 系列：一处样式被多个对象复用，命中面被放大，排查时看不到调用点。
- 动画结束把非中性值复位（缩放回 256、旋转/斜切回 0），否则对象一直持有离屏层。

## 4. 判断纪律

- 视觉等价：直接换写法，不打扰用户（图片缩放属近似等价，边界见第 3 节）。
- 视觉有差异：先说明差异、征得同意再换。
- 确实没有替代：保留并说明代价——对象大小、是否每帧动画、是否带子对象，以及为什么没有等价替代。
- 例外写法必须留痕：写进交付说明或该应用的 `README.md`，不要只留在对话里。
- 一次只换一处，换完看真图或运行帧；像素差异用 `session_report.py compare` 确认，不靠肉眼断言差不多。

## 5. 扫描

```bash
python -I scripts/scan_lvgl_layers.py user/app/
python -I scripts/scan_lvgl_layers.py user/app/<app>/ --brief
```

- 默认扫描 `user/app/`，可传任意文件或目录；只匹配 `.c` / `.h`，跳过 `build/`、`dist/`、`engine/`、`assets/` 等支撑目录。
- 输出 `file:line api value= trigger=`，末行是统计；退出码恒为 0（扫描完成），仅路径或参数错误为 2。
- 命中数可以不为 0，它不是失败信号，也不是门限。
