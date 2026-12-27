"""In-TUI settings and help modal dialogs for fvLab."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.events import Click, Key
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Markdown, Select, Static, Switch

from .state import CODE_OPEN_TARGETS, SYNTAX_THEMES

HELP_MD = """\
## 学习流程

- **1 导读**：阅读当前阶段工具的演进背景、核心模型、常用语法与踩坑点。
- **2 题目**：点击子题**文字**直接跳到 VS Code 对应函数行号；点击子题前的**方形色块**在后台单独验收该题（有依赖时自动连带前置子题）。
- **右上角状态块**：在任意页签点击右上角状态块（如 `6/6` / `待检`），均保留在当前页签并于后台触发整关验收。
- **3 示例**：对照只读可运行示例与逐行中文注释熟悉写法（多文件阶段支持顶部切换）。
- **4 提示**：按子题查看 `L1 思路` 与 `L2 写法`，支持一键跳到对应源码。
- **5 验收**：流式运行验收，运行期显示旋转秒表与脉冲进度条，整关通过后切关自动归档。
- **6 总览**：查阅形式化验证总览、17 个工具五维全景矩阵与 10 阶段递进路线图。

## 5 态方形色块

右上角状态块、右下角进度条、侧栏与子题共用同一套 5 态配色（右下角默认 `阶段/10` 单击跳关，**双击**切换为本关 `已过/子题` 且单击直达对应函数行号）：

- `⬛` **未解锁**：后续待开放阶段（点击可预览阶段目标与衔接脉络）
- `🟨` **待验收**：已开放待检测，或改动该目录源码后待复验
- `🟥` **未通过**：最近一次验收未通过（未过子题同步加粗标红）
- `🟦` **已通过**：该子题或整关本次验收通过，切关后归档
- `🟩` **已通关**：已归档历史成绩，目录内容未变时自动跳过重复检测

## 快捷键与鼠标操作

- `1` - `6`：切换 6 个功能页签；`[` / `]`：切换上 / 下一阶段
- `r`：运行当前阶段验收（内置超时看门狗 WDT）；`x`：手动停止运行中的验收
- `j` / `k`：上下逐行滚动；`Space` / `b`：上下翻页；`g` / `G`：回顶 / 到底
- `-` / `=`：在 `4 提示` 切换子题；`v`：切换 `L1 思路` / `L2 写法`；`Backspace`：子文档返回
- `w`：开关自动懒监听（默认关闭，按设定间隔检测目录内容哈希变化）
- `z`：验收日志切换自动换行 / 横向滚动
- `o`：在 VS Code 打开当前阶段或当前提示对应的源码
- `c`：复制当前页签对应的源码路径或验收日志
- `,`：打开或关闭设置；`?` / `F1`：打开或关闭本帮助；`m`：宽屏收起侧栏；`q`：退出
- **选字复制**：按住 `Shift` + 鼠标拖拽即可原生框选复制；宽表支持底部横向滚动条。
"""


class HelpModal(ModalScreen[None]):
    """Responsive help & legend dialog fitting narrow sidebars, bottom panels, and fullscreen."""

    BINDINGS = [
        Binding("escape", "close", "关闭"),
        Binding("question_mark", "close", "关闭"),
        Binding("f1", "close", "关闭"),
        Binding("q", "close", "关闭"),
    ]

    def compose(self) -> ComposeResult:
        with Vertical(id="help-card"):
            yield Static("快捷键与状态图例", id="help-title")
            with VerticalScroll(id="help-body"):
                yield Markdown(HELP_MD, id="help-md", open_links=False)
            with Horizontal(id="help-footer"):
                yield Button("关闭 (Esc)", id="btn-help-close", classes="-primary")

    def on_mount(self) -> None:
        sync = getattr(self.app, "_sync_screen_classes", None)
        if callable(sync):
            sync(self)
        self.set_focus(self.query_one("#help-body", VerticalScroll))

    def on_click(self, event: Click) -> None:
        if event.widget is self:
            self.dismiss(None)

    def on_key(self, event: Key) -> None:
        body = self.query_one("#help-body", VerticalScroll)
        if event.key == "j":
            event.stop()
            body.scroll_down(animate=False)
        elif event.key == "k":
            event.stop()
            body.scroll_up(animate=False)
        elif event.key == "space" and not isinstance(self.focused, Button):
            event.stop()
            body.scroll_page_down(animate=False)
        elif event.key == "b":
            event.stop()
            body.scroll_page_up(animate=False)
        elif event.key == "g":
            event.stop()
            body.scroll_home(animate=False)
        elif event.key == "G":
            event.stop()
            body.scroll_end(animate=False)

    def action_close(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-help-close":
            self.dismiss(None)


class SettingsModal(ModalScreen[dict[str, Any] | None]):
    """Compact responsive settings dialog fitting narrow sidebars, bottom panels, and fullscreen."""

    BINDINGS = [Binding("escape", "cancel", "关闭")]

    def __init__(self, current: dict[str, Any], lab_id: str) -> None:
        super().__init__()
        self._current = dict(current)
        self._lab_id = lab_id
        self._confirm_reset_all = False

    def compose(self) -> ComposeResult:
        theme_options = [(name, name) for name in SYNTAX_THEMES]
        open_options = [
            ("VS Code 跳转（默认，无则回退 TUI）", "vscode"),
            ("示例优先在 TUI 页签预览", "tui"),
        ]
        with Vertical(id="settings-card"):
            yield Static("界面与检测设置", id="settings-title")
            with VerticalScroll(id="settings-body"):
                with Horizontal(classes="setting-row"):
                    yield Label("启动时开启自动监听", classes="setting-label")
                    yield Switch(
                        value=bool(self._current.get("watch_enabled", False)),
                        id="set-watch-enabled",
                    )
                with Horizontal(classes="setting-row"):
                    yield Label("验收日志默认自动换行", classes="setting-label")
                    yield Switch(
                        value=bool(self._current.get("log_wrap", True)),
                        id="set-log-wrap",
                    )
                with Horizontal(id="settings-num-grid"):
                    with Vertical(classes="setting-num-col"):
                        yield Label("轮询 (秒)", classes="setting-sub-label")
                        yield Input(
                            value=str(self._current.get("watch_interval_sec", 5)),
                            id="set-watch-interval",
                        )
                    with Vertical(classes="setting-num-col"):
                        yield Label("常规 WDT", classes="setting-sub-label")
                        yield Input(
                            value=str(self._current.get("default_wdt_sec", 60)),
                            id="set-default-wdt",
                        )
                    with Vertical(classes="setting-num-col -last"):
                        yield Label("重编 WDT", classes="setting-sub-label")
                        yield Input(
                            value=str(self._current.get("heavy_wdt_sec", 300)),
                            id="set-heavy-wdt",
                        )
                with Vertical(classes="setting-field"):
                    yield Label("源码链接打开方式", classes="setting-sub-label")
                    yield Select(
                        open_options,
                        value=str(self._current.get("code_open_target", "vscode")),
                        allow_blank=False,
                        id="set-code-open-target",
                    )
                with Vertical(classes="setting-field"):
                    yield Label("代码高亮主题", classes="setting-sub-label")
                    yield Select(
                        theme_options,
                        value=str(self._current.get("syntax_theme", "monokai")),
                        allow_blank=False,
                        id="set-syntax-theme",
                    )
                with Horizontal(id="settings-reset-row"):
                    yield Button(f"重置 {self._lab_id}", id="btn-reset-current")
                    yield Button("清空全部缓存", id="btn-reset-all")
            with Horizontal(id="settings-footer"):
                yield Static("", id="settings-error")
                yield Button("取消", id="btn-settings-cancel")
                yield Button("保存", id="btn-settings-save", classes="-primary")

    def on_mount(self) -> None:
        sync = getattr(self.app, "_sync_screen_classes", None)
        if callable(sync):
            sync(self)
        self.set_focus(self.query_one("#set-watch-enabled", Switch))

    def on_click(self, event: Click) -> None:
        if event.widget is self:
            self.dismiss(None)

    def on_key(self, event: Key) -> None:
        if event.key == "comma" and not isinstance(self.focused, Input):
            event.stop()
            self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)

    def _parse_int(self, widget_id: str, lo: int, hi: int, label: str) -> int | None:
        raw = self.query_one(widget_id, Input).value.strip()
        try:
            val = int(raw)
        except ValueError:
            self.query_one("#settings-error", Static).update(f"{label}须为整数")
            return None
        if not (lo <= val <= hi):
            self.query_one("#settings-error", Static).update(f"{label}：{lo}-{hi}")
            return None
        return val

    def _try_save(self) -> None:
        interval = self._parse_int("#set-watch-interval", 1, 300, "轮询间隔")
        if interval is None:
            return
        default_wdt = self._parse_int("#set-default-wdt", 5, 600, "常规 WDT")
        if default_wdt is None:
            return
        heavy_wdt = self._parse_int("#set-heavy-wdt", 30, 1800, "重编 WDT")
        if heavy_wdt is None:
            return
        theme_val = self.query_one("#set-syntax-theme", Select).value
        theme = str(theme_val) if theme_val in SYNTAX_THEMES else "monokai"
        open_val = self.query_one("#set-code-open-target", Select).value
        code_target = str(open_val) if open_val in CODE_OPEN_TARGETS else "vscode"
        self.dismiss(
            {
                "action": "save",
                "settings": {
                    "watch_enabled": self.query_one("#set-watch-enabled", Switch).value,
                    "watch_interval_sec": interval,
                    "default_wdt_sec": default_wdt,
                    "heavy_wdt_sec": heavy_wdt,
                    "log_wrap": self.query_one("#set-log-wrap", Switch).value,
                    "syntax_theme": theme,
                    "code_open_target": code_target,
                },
            }
        )

    def on_input_submitted(self, _event: Input.Submitted) -> None:
        self._try_save()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id != "btn-reset-all" and self._confirm_reset_all:
            self._confirm_reset_all = False
            self.query_one("#btn-reset-all", Button).label = "清空全部缓存"
            self.query_one("#settings-error", Static).update("")

        if btn_id == "btn-settings-cancel":
            self.dismiss(None)
            return
        if btn_id == "btn-reset-current":
            self.dismiss({"action": "reset_current"})
            return
        if btn_id == "btn-reset-all":
            if not self._confirm_reset_all:
                self._confirm_reset_all = True
                self.query_one("#btn-reset-all", Button).label = "确认清空?"
                self.query_one("#settings-error", Static).update("再次点击确认清空")
                return
            self.dismiss({"action": "reset_all"})
            return
        if btn_id == "btn-settings-save":
            self._try_save()
