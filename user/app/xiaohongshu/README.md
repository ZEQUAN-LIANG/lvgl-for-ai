# xiaohongshu：小红书风格信息流 demo

800×600 的手机风格 UI，只针对 LVGL 9.6。全部代码在 `user/app/xiaohongshu/`。

## 运行

```bash
python -I console/entrypoints/cli.py --lvgl 9.6 --scenario user/scenarios/xiaohongshu.json
```

## 模块

- `xhs_ui.c/.h`：公共控件（盒子、文本、图片、封面缩略图、头像）。
- `xhs_page.c`：手机外壳与页面容器。
- `xhs_home.c`：首页 feed。
- `xhs_market.c`：市集页。
- `xhs_messages.c` / `xhs_profile.c` / `xhs_publish.c`：消息、个人主页与发布页。

## 离屏层保留项

`python -I scripts/scan_lvgl_layers.py user/app/` 在本应用命中四处 `clip_corner`，均为圆角裁剪的视觉必需，保留：

- `xhs_home.c:154`：feed 卡片封面容器按 8 px 圆角把封面缩略图裁进卡片内。
- `xhs_market.c:251`：市集页横幅按 14 px 圆角裁剪渐变背景与内部内容。
- `xhs_page.c:238`：手机屏幕面板按 38 px 大圆角裁剪整个页面内容。
- `xhs_ui.c:226`：`xhs_cover_thumb()` 通用封面缩略图按调用方给的半径裁剪图片。

圆角裁剪是复刻手机卡片与整机外形圆角的必需视觉；去掉会露出直角溢出。
