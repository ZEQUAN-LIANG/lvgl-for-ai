from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from . import urls
from .mode_policy import live_state_attr
from .replay_model import ReplayModel
from .wire import page_config

_TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
_TEMPLATE_PATH = _TEMPLATE_DIR / "page.html"

_APP_MANAGER_PARTIALS = {
    "{{APP_MANAGER_STYLE}}": "app_manager.css",
    "{{APP_MANAGER_HTML}}": "app_manager.html",
    "{{APP_MANAGER_STATE_JS}}": "app_manager_state.js",
    "{{APP_MANAGER_ACTIONS_JS}}": "app_manager_actions.js",
    "{{APP_MANAGER_BINDINGS_JS}}": "app_manager_bindings.js",
    "{{INSPECT_STYLE}}": "inspect.css",
    "{{INSPECT_HTML}}": "inspect.html",
    "{{INSPECT_LOGIC_JS}}": "inspect_logic.js",
    "{{INSPECT_JS}}": "inspect.js",
}


def _partial(name: str) -> str:
    return (_TEMPLATE_DIR / name).read_text(encoding="utf-8").rstrip("\n")


def _template() -> str:
    markup = _TEMPLATE_PATH.read_text(encoding="utf-8")
    for placeholder, name in _APP_MANAGER_PARTIALS.items():
        markup = markup.replace(placeholder, _partial(name))
    return markup


def _text(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=False)


def _attr(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def render_page(
    *,
    sessions: list[dict[str, Any]],
    selected_id: str | None,
    replay: ReplayModel | None,
    apps: list[dict[str, Any]] | None = None,
    selected_app: str | None = None,
    page_error: dict[str, str] | None = None,
    live_state: str | None = None,
) -> str:
    options = _render_options(sessions, selected_id)
    app_picker = _render_app_picker(apps or [], selected_app)
    error_html = ""
    if page_error is not None:
        error_html = (
            '<div class="notice" role="alert">'
            f"<strong>{_text(page_error.get('code', 'error'))}</strong> "
            f"{_text(page_error.get('message', ''))}</div>"
        )
    replay_html = _render_replay(
        replay if replay is not None else ReplayModel.empty(),
        live_state,
    )
    model_json = _model_json(replay)
    replay_html = replay_html.replace(
        "@@INSPECT_HTML@@", _partial("inspect.html")
    )
    return (
        _template()
        .replace("{{SESSION_OPTIONS}}", options)
        .replace("{{APP_PICKER}}", app_picker)
        .replace("{{PAGE_ERROR}}", error_html)
        .replace("{{REPLAY}}", replay_html)
        .replace("{{MODEL_JSON}}", model_json)
        .replace(
            "{{LIVE_WIRE_JSON}}",
            json.dumps(page_config(), separators=(",", ":")),
        )
    )


def _render_options(
    sessions: list[dict[str, Any]], selected_id: str | None
) -> str:
    if not sessions:
        return '<option value="">（无会话）</option>'
    options = []
    for session in sessions:
        session_id = session["id"]
        label = (
            session_id
            if session.get("valid", False)
            else f"{session_id}（不可读）"
        )
        app = session.get("app")
        if isinstance(app, str) and app:
            label = f"{label} · {app}"
        selected = " selected" if session_id == selected_id else ""
        options.append(
            f'<option value="{_attr(session_id)}"{selected}>{_text(label)}</option>'
        )
    return "".join(options)


def _render_app_picker(
    apps: list[dict[str, Any]], selected_app: str | None
) -> str:
    if not apps:
        return ""
    known = {entry["app"] for entry in apps}
    current = selected_app or apps[0]["app"]
    extra = current if current not in known else None
    options = []
    for entry in apps:
        app = entry["app"]
        name = entry.get("name") or app
        label = name if name == app else f"{name}（{app}）"
        selected = " selected" if app == current else ""
        options.append(
            f'<option value="{_attr(app)}"{selected}>{_text(label)}</option>'
        )
    if extra is not None:
        options.append(
            f'<option value="{_attr(extra)}" selected>'
            f"{_text(extra)}（当前）</option>"
        )
    return (
        '<div class="app-picker">'
        '<label for="live-app">应用</label>'
        '<select id="live-app" aria-label="应用">'
        + "".join(options)
        + "</select>"
        "</div>"
    )


def _render_replay(model: ReplayModel, live_state: str | None = None) -> str:
    session_id = model.session_id
    manifest = model.manifest or {}
    frames = model.frames
    snapshots = model.snapshots
    timeline = model.timeline
    note_count = model.note_count
    frame_count = manifest.get("frame_count", 0)
    has_frames = bool(frames)

    first_frame = frames[0] if frames else None
    image_html = (
        f'<img id="frame-image" alt="第 {_attr(first_frame["frame_no"])} 帧" '
        f'src="{_attr(first_frame["url"])}">'
        if first_frame
        else ""
    )
    stage_class = "stage" if first_frame else "stage is-empty"
    empty_hidden = " hidden" if first_frame else ""
    empty_text = "当前会话没有可显示的帧" if session_id else "没有可回放的会话"
    empty_sub = (
        "启动测试或录制，或从顶部选择其他会话"
        if session_id
        else "点击上方「测试」进入测试，或用「录制」采集帧"
    )
    slider_max = max(1, len(frames))
    first_t_ms = first_frame["t_ms"] if first_frame else 0
    first_frame_no = first_frame["frame_no"] if first_frame else 0
    hud_frame = f"{first_frame_no:04d}" if first_frame else "----"
    position = f"1 / {frame_count}" if frames else f"0 / {frame_count}"
    ticks = "".join('<i aria-hidden="true"></i>' for _ in range(11))
    slider_disabled = "" if has_frames else " disabled"
    step_disabled = "" if has_frames else " disabled"

    can_event_mode = "1" if (model.recorded and model.object_frames) else "0"
    recorded_attr = "1" if model.recorded else "0"
    live_attr = live_state_attr(live_state)
    expand_display = manifest.get("display") or {"width": 800, "height": 600}
    return f"""
<section class="panel replay-panel" id="replay" data-session-id="{_attr(session_id)}" data-frame-count="{_attr(frame_count)}" data-has-frames="{1 if has_frames else 0}" data-live-state="{_attr(live_attr)}" data-mode="draw" data-can-event="{can_event_mode}" data-recorded="{recorded_attr}" data-display-width="{_attr(expand_display.get("width"))}" data-display-height="{_attr(expand_display.get("height"))}">
  <div class="panel-head">
    <div class="panel-title">
      <span class="eyebrow">RECORD / REPLAY · 录制与回放</span>
      <h2>检视台</h2>
      <span class="session-tag">{_text(session_id or "未选择会话")}</span>
    </div>
    <div class="readout" aria-label="会话统计">
      <div class="readout-item"><span class="readout-label">帧数</span><span class="readout-value" id="frame-total">{_text(frame_count)}</span></div>
      <div class="readout-item"><span class="readout-label">关键画面</span><span class="readout-value" id="snapshot-total">{_text(len(snapshots))}</span></div>
      <div class="readout-item"><span class="readout-label">标注</span><span class="readout-value" id="annotation-total">{_text(note_count)}</span></div>
    </div>
  </div>
  <div class="viewer">
    <div class="viewer-main">
      <div class="stage-shell">
        <div class="stage-bezel">
          <div class="{stage_class}" id="stage" tabindex="0">
            {image_html}
            <canvas id="live-canvas" aria-label="live 实时预览" hidden></canvas>
            <div class="stage-empty" id="stage-empty"{empty_hidden}>
              <span class="stage-empty-mark" aria-hidden="true">▣</span>
              <span id="stage-empty-text">{_text(empty_text)}</span>
              <span class="stage-empty-sub" id="stage-empty-sub">{_text(empty_sub)}</span>
            </div>
            <div id="draw-layer" hidden><canvas id="draw-canvas" aria-label="标注画板"></canvas></div>
            <div class="overlay-layer" id="diff-layer" hidden></div>
            @@INSPECT_HTML@@
          </div>
        </div>
        <div class="stage-hud">
          <div class="hud-frame">
            <span class="hud-label" id="hud-label">FRAME</span>
            <span class="hud-number" id="hud-frame-no">{_text(hud_frame)}</span>
            <span class="hud-sep">/</span>
            <span class="hud-total" id="hud-frame-total">{_text(frame_count)}</span>
          </div>
          <div class="hud-time" id="hud-time">t = {_text(first_t_ms)} ms</div>
        </div>
      </div>
      <div class="transport replay-only">
        <button id="frame-prev" type="button" class="transport-btn" title="上一帧" aria-label="上一帧"{step_disabled}>◂</button>
        <div class="transport-range">
          <input id="frame-slider" type="range" min="1" max="{slider_max}" value="1" aria-label="帧位置"{slider_disabled}>
          <div class="ticks" aria-hidden="true">{ticks}</div>
        </div>
        <button id="frame-next" type="button" class="transport-btn" title="下一帧" aria-label="下一帧"{step_disabled}>▸</button>
        <span id="frame-position" class="transport-readout">{_text(position)}</span>
        <span id="frame-time" class="transport-time muted">t={_text(first_t_ms)} ms</span>
      </div>
      <section class="snapshots-strip replay-only">
        <div class="side-head"><span class="index">02</span><h3>关键画面</h3><span class="side-note">点击跳转</span>
          <button id="snapshot-back" type="button" class="ghost-btn snapshot-back" hidden>← 回到帧序列</button>
        </div>
        <div id="snapshots" class="snapshots">
          {_render_snapshots(snapshots)}
        </div>
      </section>
    </div>
    <aside class="viewer-side">
      <section class="side-block replay-only">
        <div class="side-head"><span class="index">01</span><h3>诊断覆盖</h3></div>
        <label class="toggle"><input type="checkbox" id="diff-toggle"> 显示只读像素 diff（仅证据，不判定）</label>
        <p id="diff-note" class="hint">diff 默认关闭。</p>
      </section>
      <section class="side-block annotation-block">
        <div class="side-head"><span class="index">03</span><h3>标注</h3></div>
        <p class="hint annotation-locked">测试/录制中不能标注。要标注请用上方「录制」；停止录制后会自动打开回放并定位到最后一帧。</p>
        <div id="annotation-form">
          <div class="draw-tools" id="draw-tools" role="toolbar" aria-label="标注工具">
            <button type="button" data-draw-tool="paint" class="on" title="画笔">画笔</button>
            <button type="button" data-draw-tool="rect" title="矩形">矩形</button>
            <button type="button" data-draw-tool="ellipse" title="椭圆">椭圆</button>
            <button type="button" data-draw-tool="arrow" title="箭头">箭头</button>
            <button type="button" data-draw-tool="line" title="直线">直线</button>
            <button type="button" data-draw-tool="highlight" title="高亮">高亮</button>
            <button type="button" data-draw-tool="text" title="文字">文字</button>
          </div>
          <div class="draw-options">
            <span class="small">颜色</span>
            <div class="color-palette" id="draw-colors" role="group" aria-label="标注颜色">
              <button type="button" data-draw-color="#00c8ff" class="on" style="--swatch: #00c8ff" title="青色" aria-label="青色"></button>
              <button type="button" data-draw-color="#3ddc84" style="--swatch: #3ddc84" title="绿色" aria-label="绿色"></button>
              <button type="button" data-draw-color="#ffd400" style="--swatch: #ffd400" title="黄色" aria-label="黄色"></button>
              <button type="button" data-draw-color="#ff8a3d" style="--swatch: #ff8a3d" title="橙色" aria-label="橙色"></button>
              <button type="button" data-draw-color="#e5484d" style="--swatch: #e5484d" title="红色" aria-label="红色"></button>
              <button type="button" data-draw-color="#ff5ccf" style="--swatch: #ff5ccf" title="品红" aria-label="品红"></button>
              <button type="button" data-draw-color="#ffffff" style="--swatch: #ffffff" title="白色" aria-label="白色"></button>
              <button type="button" data-draw-color="#111111" style="--swatch: #111111" title="黑色" aria-label="黑色"></button>
            </div>
          </div>
          <div class="draw-options">
            <label class="small">笔粗 <input id="draw-size" type="range" min="2" max="16" value="6"></label>
            <label class="small">字号 <input id="draw-font-size" type="number" min="10" max="72" value="18"></label>
            <button id="draw-undo" type="button" class="mini-btn" title="撤销（Ctrl+Z）">撤销</button>
            <button id="draw-redo" type="button" class="mini-btn" title="重做（Ctrl+Y）">重做</button>
            <button id="draw-clear" type="button" class="mini-btn">清空</button>
          </div>
          <div class="range-row">
            <span class="range-chip" id="range-current">当前帧 —</span>
            <span class="range-chip" id="range-start-chip">起点：未设</span>
            <span class="range-chip" id="range-end-chip">终点：未设</span>
            <button id="range-start" type="button" class="mini-btn">设为起点</button>
            <button id="range-end" type="button" class="mini-btn">设为终点</button>
            <button id="range-clear" type="button" class="mini-btn" hidden>清除范围</button>
          </div>
          <p class="hint" id="annotation-hint">圈出问题、写一句话即可。切到其他帧继续画，保存成一条跨帧标注；只写文字也可以。</p>
          <div id="pending-summary" class="pending" hidden></div>
          <label class="field">说明 <textarea id="annotation-text" rows="3" placeholder="哪里不对 / 应该是什么样"></textarea></label>
          <div class="row">
            <button id="annotation-save" type="button" class="primary-btn" disabled>保存标注</button>
            <button id="annotation-clear" type="button" class="ghost-btn">清空画板</button>
          </div>
          <p id="annotation-status" role="status" class="hint"></p>
        </div>
        <ul id="annotation-list" class="notes">{_render_notes(model.note_views(), model.annotations_error)}</ul>
      </section>
      <section class="side-block" id="wb-ref-block">
        <div class="side-head"><span class="index">04</span><h3>白板参考</h3>
          <span class="side-actions">
            <button id="wb-open-frame" type="button" class="mini-btn">当前帧白板</button>
            <button id="wb-open-global" type="button" class="mini-btn">全局白板</button>
          </span>
        </div>
        <div id="wb-ref-list" class="wb-refs"><p class="hint">当前帧没有白板说明。</p></div>
      </section>
      <section class="side-block live-note">
        <p class="hint">测试预览不保存会话；「录制」会保存。要标注就在录制里操作，停止录制后会自动打开回放并定位到最后一帧。</p>
      </section>
      <section class="side-block empty-note">
        <p class="hint">当前没有可回放的帧。点击上方「测试」或「录制」开始，或从顶部选择其他会话。</p>
      </section>
    </aside>
  </div>
  <div class="wb-overlay" id="whiteboard" hidden>
    <div class="wb-panel">
      <div class="wb-head">
        <h3>白板说明</h3>
        <div class="wb-scope" id="wb-scope-btns" role="group" aria-label="白板作用域">
          <button type="button" data-wb-scope="frame" class="on">这一帧</button>
          <button type="button" data-wb-scope="range">这一段</button>
          <button type="button" data-wb-scope="global">全局</button>
        </div>
        <span class="hint" id="wb-scope-label"></span>
        <button id="wb-close" type="button" class="ghost-btn">关闭</button>
      </div>
      <div class="wb-tools" id="wb-tools">
        <button type="button" data-wb-tool="paint" class="on" title="画笔">画笔</button>
        <button type="button" data-wb-tool="rect" title="矩形">矩形</button>
        <button type="button" data-wb-tool="ellipse" title="椭圆">椭圆</button>
        <button type="button" data-wb-tool="arrow" title="箭头">箭头</button>
        <button type="button" data-wb-tool="line" title="直线">直线</button>
        <button type="button" data-wb-tool="highlight" title="高亮">高亮</button>
        <button type="button" data-wb-tool="text" title="文字">文字</button>
        <span class="small">颜色</span>
        <div class="color-palette" id="wb-colors" role="group" aria-label="白板颜色">
          <button type="button" data-wb-color="#00c8ff" style="--swatch: #00c8ff" title="青色" aria-label="青色"></button>
          <button type="button" data-wb-color="#3ddc84" style="--swatch: #3ddc84" title="绿色" aria-label="绿色"></button>
          <button type="button" data-wb-color="#ffd400" style="--swatch: #ffd400" title="黄色" aria-label="黄色"></button>
          <button type="button" data-wb-color="#ff8a3d" style="--swatch: #ff8a3d" title="橙色" aria-label="橙色"></button>
          <button type="button" data-wb-color="#e5484d" style="--swatch: #e5484d" title="红色" aria-label="红色"></button>
          <button type="button" data-wb-color="#ff5ccf" style="--swatch: #ff5ccf" title="品红" aria-label="品红"></button>
          <button type="button" data-wb-color="#ffffff" style="--swatch: #ffffff" title="白色" aria-label="白色"></button>
          <button type="button" data-wb-color="#111111" class="on" style="--swatch: #111111" title="黑色" aria-label="黑色"></button>
        </div>
        <label class="small">笔粗 <input id="wb-size" type="range" min="2" max="16" value="4"></label>
        <label class="small">字号 <input id="wb-font-size" type="number" min="10" max="72" value="20"></label>
        <button id="wb-undo" type="button" class="mini-btn">撤销</button>
        <button id="wb-redo" type="button" class="mini-btn">重做</button>
        <button id="wb-clear" type="button" class="mini-btn">清空</button>
      </div>
      <div class="wb-stage"><canvas id="wb-canvas" width="800" height="480"></canvas></div>
      <label class="field">一句话说明
        <textarea id="wb-text" rows="2" placeholder="AI 主要读这段文字和画布上的文字，图形只是辅助"></textarea>
      </label>
      <div class="wb-foot">
        <span id="wb-status" class="hint" role="status"></span>
        <button id="wb-save" type="button" class="primary-btn">保存</button>
      </div>
    </div>
  </div>
  <section class="timeline-block replay-only">
    <div class="side-head"><span class="index">05</span><h3>时间线</h3><span class="side-note">点击帧行跳转</span></div>
    <div class="table-wrap">
      <table id="timeline">
        <thead><tr><th>类型</th><th>帧</th><th>时间</th><th>详情</th></tr></thead>
        <tbody>{_render_timeline(timeline)}</tbody>
      </table>
    </div>
  </section>
</section>
"""


def _render_snapshots(snapshots: list[dict[str, Any]]) -> str:
    if not snapshots:
        return '<p class="hint">本次会话没有关键画面。</p>'
    buttons = []
    for number, snapshot in enumerate(snapshots, start=1):
        buttons.append(
            '<button class="snapshot" type="button" '
            f'data-snapshot-url="{_attr(snapshot["url"])}" '
            f'data-snapshot-label="{_attr(snapshot["label"])}">'
            '<span class="snapshot-thumb">'
            f'<img src="{_attr(snapshot["url"])}" alt="" loading="lazy">'
            "</span>"
            f'<span class="snapshot-num">{number:02d}</span>'
            f'<span class="snapshot-label">{_text(snapshot["label"])}</span>'
            "</button>"
        )
    return "".join(buttons)


def _render_notes(
    views: list[dict[str, Any]],
    error: Exception | None,
) -> str:
    parts = []
    if error:
        parts.append(f'<li class="empty">标注文件不可读：{_text(error)}</li>')
    if not views:
        parts.append('<li class="empty">暂无标注。</li>')
        return "".join(parts)
    for view in views:
        tags = (
            f'<span class="tags">{_text(view["tags"])}</span>'
            if view["tags"]
            else ""
        )
        regions = (
            f'<code class="note-regions">{_text(view["region_text"])}</code>'
            if view["region_text"]
            else ""
        )
        frame_links = ""
        if view.get("frames"):
            links = []
            for frame in view["frames"]:
                frame_no = _text(frame["frame_no"])
                url = _attr(frame["url"])
                annotated = frame.get("annotated")
                preview = _attr(annotated or frame["url"])
                primary = _attr(annotated or frame["url"])
                title = (
                    f"打开带标注的完整帧 {frame_no}"
                    if annotated
                    else f"打开完整帧 {frame_no}"
                )
                links.append(
                    f'<a class="note-frame-link" href="{primary}" '
                    f'target="_blank" rel="noopener" title="{title}">'
                    f'<img class="note-frame" src="{preview}" '
                    f'alt="帧 {frame_no}" loading="lazy">'
                    f'<span class="note-frame-no">帧 {frame_no}</span></a>'
                )
                if annotated:
                    links.append(
                        f'<a class="note-original-link" href="{url}" '
                        f'target="_blank" rel="noopener" '
                        f'title="打开原始帧 {frame_no}">原图</a>'
                    )
            frame_links = (
                '<div class="note-frames">' + "".join(links) + "</div>"
            )
        crops_html = ""
        if view.get("crops"):
            links = [
                f'<a href="{_attr(crop["url"])}" target="_blank" rel="noopener">'
                f'<img class="note-crop" src="{_attr(crop["url"])}" '
                f'alt="{_attr(crop["alt"])}" loading="lazy"></a>'
                for crop in view["crops"]
            ]
            crops_html = '<div class="note-crops">' + "".join(links) + "</div>"
        delete = ""
        if view.get("id"):
            delete = (
                f'<button type="button" class="note-delete" '
                f'data-delete-note="{_attr(view["id"])}" '
                f'title="删除这条标注">删除</button>'
            )
        text = f"<p>{_text(view['text'])}</p>" if view["text"] else ""
        frame_attr = (
            f' data-note-frame="{_text(view["frame_no"])}"'
            if view["has_frame"]
            else ""
        )
        parts.append(
            f'<li data-note-id="{_attr(view["id"])}"{frame_attr}>'
            f'<span class="note-meta">{_text(view["meta"])}</span>'
            f'<span class="note-tools">{delete}</span>'
            f"{tags}{text}{regions}{frame_links}{crops_html}</li>"
        )
    return "".join(parts)


def _render_timeline(timeline: list[dict[str, Any]]) -> str:
    if not timeline:
        return '<tr><td colspan="4" class="hint">时间轴为空。</td></tr>'
    rows = []
    for row in timeline:
        t_ms = row.get("t_ms", row.get("t_ms_start", ""))
        kind = str(row.get("type") or "")
        frame_attr = ""
        if _is_int(row.get("frame_no")):
            frame_attr = (
                f' data-frame-no="{_text(row.get("frame_no"))}"'
                ' class="timeline-row is-jump"'
            )
        elif kind:
            frame_attr = ' class="timeline-row"'
        rows.append(
            f"<tr{frame_attr}>"
            f'<td><span class="kind kind-{_attr(kind)}">{_text(kind)}</span></td>'
            f"<td>{_text(row.get('frame_no', ''))}</td>"
            f"<td>{_text(t_ms)}</td>"
            f"<td>{_text(_timeline_detail(row))}</td>"
            "</tr>"
        )
    return "".join(rows)


def _timeline_detail(row: dict[str, Any]) -> str:
    kind = row.get("type")
    if kind == "frame":
        return str(row.get("file", ""))
    if kind == "input":
        parts = [str(row.get("device", "")), str(row.get("action", ""))]
        if "x" in row and "y" in row:
            parts.append(f"x={row.get('x')} y={row.get('y')}")
        if row.get("key"):
            parts.append(f"key={row.get('key')}")
        if "diff" in row:
            parts.append(f"diff={row.get('diff')}")
        if "hit" in row:
            parts.append(f"hit={row.get('hit') or ''}")
        if row.get("hit_class"):
            parts.append(f"hit_class={row.get('hit_class')}")
        if row.get("source"):
            parts.append(f"source={row.get('source')}")
        return " ".join(part for part in parts if part)
    if kind == "wait":
        return (
            f"{row.get('t_ms_start')} → {row.get('t_ms_end')} ms，"
            f"帧 {row.get('frame_start')} → {row.get('frame_end')}"
        )
    if kind == "mark":
        return f"id={row.get('id')}"
    if kind == "snapshot":
        return f"label={row.get('label')} file={row.get('file')}"
    if kind == "end":
        return (
            f"frame_count={row.get('frame_count')} "
            f"truncated={row.get('truncated')}"
        )
    return ""


def _model_json(replay: ReplayModel | None) -> str:
    frames = replay.frames if replay else []
    manifest = replay.manifest if replay else {}
    frame_diffs = replay.frame_diffs if replay else []
    reference_diffs = (replay.reference_diffs or []) if replay else []
    note_count = replay.note_count if replay else 0

    def by_frame(rows: list[dict[str, Any]]) -> dict[str, Any]:
        table: dict[str, Any] = {}
        for row in rows:
            frame_no = row.get("frame_no")
            if _is_int(frame_no):
                table[str(frame_no)] = row
        return table

    object_frames = replay.object_frames if replay else []
    bindings = replay.bindings if replay else {}
    recorded = bool(replay.recorded) if replay else False
    model = {
        "sessionId": replay.session_id if replay else None,
        "frameCount": manifest.get("frame_count", 0) if replay else 0,
        "display": (manifest.get("display") or {"width": 800, "height": 600}),
        "frames": frames,
        "diffs": by_frame(frame_diffs),
        "refDiffs": by_frame(reference_diffs),
        "notesCount": note_count,
        "objectFrames": object_frames,
        "hasFrames": bool(frames),
        "recorded": recorded,
        "canEventMode": bool(recorded and object_frames),
        "bindings": {
            "app": bindings.get("app"),
            "business": bindings.get("business", ""),
            "descriptions": bindings.get("descriptions", []),
            "unbound": bindings.get("unbound", []),
            "diff": bindings.get("diff", {}),
            "canEdit": bindings.get("can_edit", False),
        },
        "objectsUrl": (
            urls.objects_url(replay.session_id)
            if replay and replay.session_id
            else None
        ),
        "bindingsUrl": (
            urls.bindings_url(replay.session_id)
            if replay and replay.session_id
            else None
        ),
        "annotationsUrl": (
            urls.annotations_url(replay.session_id)
            if replay and replay.session_id
            else None
        ),
        "whiteboardsUrl": (
            urls.whiteboards_url(replay.session_id)
            if replay and replay.session_id
            else None
        ),
    }
    return json.dumps(
        model, ensure_ascii=False, separators=(",", ":")
    ).replace("</", "<\\/")
