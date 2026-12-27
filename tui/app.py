"""Responsive, stage-agnostic Textual TUI for fvLab (sidebar, bottom panel, CLI, and fullscreen)."""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from rich.cells import cell_len
from rich.syntax import Syntax
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import (
    Horizontal,
    HorizontalGroup,
    ScrollableContainer,
    Vertical,
    VerticalScroll,
)
from textual.css.query import NoMatches
from textual.events import Click, Key, Resize
from textual.screen import Screen
from textual.widgets import (
    Button,
    Input,
    Label,
    ListItem,
    ListView,
    Markdown,
    ProgressBar,
    RichLog,
    Select,
    Static,
    TabbedContent,
    TabPane,
    Tabs,
)
from textual.widgets._markdown import MarkdownTable, MarkdownTableContent

import fvlab
from .settings import HelpModal, SettingsModal
from .state import (
    STATE_META,
    LabState,
    StateStore,
    compute_lab_fingerprint,
    invalidate_fp_cache,
    kill_process_tree,
)

ALL_STATE_CLASSES = (
    "state-locked",
    "state-todo",
    "state-fail",
    "state-passed",
    "state-archived",
    "state-running",
)

SPINNER_FRAMES: tuple[str, ...] = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")

OVERVIEW_DOCS: list[tuple[str, str, str]] = [
    ("doc-intro", "总览", "docs/intro.md"),
    ("doc-landscape", "工具全景", "docs/landscape.md"),
    ("doc-roadmap", "路线图", "docs/roadmap.md"),
]

TAB_PRIMARY_SCROLL: dict[str, str] = {
    "tab-primer": "#primer-scroll",
    "tab-task": "#task-scroll",
    "tab-example": "#example-scroll",
    "tab-hint": "#hint-scroll",
    "tab-check": "#check-log",
    "tab-docs": "#docs-scroll",
}

NARROW_WIDTH = 100
SHORT_HEIGHT = 22
ULTRAWIDE_WIDTH = 160

_RE_TASK_VERDICT = re.compile(r"^\[(PASS|FAIL|TODO)\]\s+([A-Za-z][A-Za-z0-9_-]*)\b")
_RE_SUMMARY = re.compile(r"Summary:\s*(\d+)/(\d+)\s+passed")
_RE_RUST_TEST_LINE = re.compile(r"^test\s+([A-Za-z0-9_:]+)\s+\.\.\.\s+(ok|FAILED|error:)")
_RE_FRAG_LINE = re.compile(r"^L?(\d+)(?:C(\d+)|-L?\d+)?$", re.IGNORECASE)
_RE_COLON_LINE = re.compile(r"^(.+?):(\d+)(?::(\d+))?$")


def _format_md_for_tui(text: str) -> str:
    """Clean base64 images, custom 10-stage fence languages, and TeX formulas for Textual."""
    return fvlab.format_md_for_terminal(text, rewrite_fences=True)


def _find_vscode_cmd() -> str | None:
    """Locate VS Code CLI across PATH and standard Windows / macOS / Linux / Remote-WSL paths."""
    has_remote_ipc = bool(os.environ.get("VSCODE_IPC_HOOK_CLI"))
    for bin_name in ("code", "code-insiders", "codium"):
        found = shutil.which(bin_name)
        if found:
            norm = found.replace("\\", "/")
            if "/remote-cli/" in norm and not has_remote_ipc:
                continue
            return found

    candidates: list[Path] = []
    home = Path.home()
    if sys.platform == "win32":
        local_app = Path(os.environ.get("LOCALAPPDATA", ""))
        prog_files = Path(os.environ.get("ProgramFiles", ""))
        prog_x86 = Path(os.environ.get("ProgramFiles(x86)", ""))
        candidates.extend(
            [
                local_app / "Programs" / "Microsoft VS Code" / "bin" / "code.cmd",
                prog_files / "Microsoft VS Code" / "bin" / "code.cmd",
                prog_x86 / "Microsoft VS Code" / "bin" / "code.cmd",
                local_app / "Programs" / "Microsoft VS Code Insiders" / "bin" / "code-insiders.cmd",
                local_app / "Programs" / "VSCodium" / "bin" / "codium.cmd",
            ]
        )
    elif sys.platform == "darwin":
        candidates.extend(
            [
                Path("/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"),
                home / "Applications/Visual Studio Code.app/Contents/Resources/app/bin/code",
                Path("/Applications/Visual Studio Code - Insiders.app/Contents/Resources/app/bin/code"),
                Path("/Applications/VSCodium.app/Contents/Resources/app/bin/codium"),
                Path("/opt/homebrew/bin/code"),
                Path("/usr/local/bin/code"),
            ]
        )
    else:
        if has_remote_ipc:
            for server_dir, cli_name in (
                (".vscode-server", "code"),
                (".vscode-server-insiders", "code-insiders"),
            ):
                srv_root = home / server_dir / "bin"
                if srv_root.is_dir():
                    remote_clis = sorted(
                        srv_root.glob(f"*/bin/remote-cli/{cli_name}"),
                        key=lambda p: p.stat().st_mtime if p.exists() else 0.0,
                        reverse=True,
                    )
                    candidates.extend(remote_clis)
        candidates.extend(
            [
                Path("/usr/bin/code"),
                Path("/usr/local/bin/code"),
                Path("/snap/bin/code"),
            ]
        )

    for cand in candidates:
        try:
            if cand.is_file():
                return str(cand)
        except OSError:
            continue
    return None


def _read_md_for_tui(path: Path, fallback: str) -> str:
    if path.is_file():
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            raw = fallback
    else:
        raw = fallback
    return _format_md_for_tui(raw)


def _compute_table_metrics(tc: MarkdownTableContent) -> tuple[int, list[int]]:
    num_cols = len(tc.headers)
    if num_cols == 0:
        return 0, []
    col_widths = [max(1, cell_len(h.plain.replace("\n", " "))) for h in tc.headers]
    for row in tc.rows:
        for idx in range(min(num_cols, len(row))):
            w = cell_len(row[idx].plain.replace("\n", " "))
            if w > col_widths[idx]:
                col_widths[idx] = w
    total_w = sum(w + 3 for w in col_widths) + 1
    return total_w, [w + 2 for w in col_widths]


def _locked_preview_md(meta: dict[str, Any]) -> str:
    note = meta.get("note") or meta.get("mbt_note") or ""
    note_line = f"- **说明**：{note}\n" if note else ""
    return (
        f"# 阶段 {meta['num']} - {meta['title']}\n\n"
        f"- **编号**：`{meta['id']}`\n"
        f"- **工具**：`{meta['tools']}`\n"
        f"- **主题**：{meta['dimension']}\n"
        f"- **衔接**：{meta['prev']}\n"
        f"{note_line}\n"
        f"## 目标\n\n"
        f"{meta['goal']}\n"
    )


class StageStrip(Static):
    """Bottom-right progress strip: single-click jumps, double-click toggles stage/subtask view."""

    _SINGLE_CLICK_DELAY = 0.28
    _DBL_CLICK_WINDOW = 0.45

    def __init__(self, content: str = "", *, id: str | None = None) -> None:
        super().__init__(content, id=id)
        self._pending_timer: Any = None
        self._last_click_ts: float = 0.0
        self._last_sx: int = -999
        self._just_toggled_ts: float = 0.0

    def on_unmount(self) -> None:
        self._cancel_pending()

    def _cancel_pending(self) -> None:
        if self._pending_timer is not None:
            self._pending_timer.stop()
            self._pending_timer = None

    async def _fire_single_click(self, rel_x: int) -> None:
        self._pending_timer = None
        if not self.is_mounted:
            return
        app = self.app
        if isinstance(app, FvLabApp) and not app._shutting_down:
            await app.activate_strip_cell(rel_x // 2)

    def on_click(self, event: Click) -> None:
        if event.button != 1:
            return
        event.stop()
        now = time.monotonic()
        sx = event.screen_x if event.screen_x is not None else event.x
        is_double = (
            event.chain >= 2
            or (
                (now - self._last_click_ts) <= self._DBL_CLICK_WINDOW
                and abs(sx - self._last_sx) <= 2
            )
        ) and (now - self._just_toggled_ts) > 0.20

        if is_double:
            self._cancel_pending()
            self._last_click_ts = 0.0
            self._just_toggled_ts = now
            app = self.app
            if isinstance(app, FvLabApp):
                app.toggle_strip_mode()
            return

        self._cancel_pending()
        self._last_click_ts = now
        self._last_sx = sx
        rel_x = event.x

        async def _delayed() -> None:
            await self._fire_single_click(rel_x)

        self._pending_timer = self.set_timer(self._SINGLE_CLICK_DELAY, _delayed)


class JumpItem(Static):
    """Single-line target row: click leading square for single-task check, click text to jump."""

    can_focus = True

    def __init__(self, label: str, *, item_id: str, target_tag: str, classes: str) -> None:
        super().__init__(label, id=item_id, classes=classes, markup=False)
        self.label_text = label
        self.target_tag = target_tag

    def set_text(self, text: str) -> None:
        self.label_text = text
        self.update(text)

    def _activate_jump(self) -> None:
        app = self.app
        if isinstance(app, FvLabApp) and self.id:
            app.activate_jump_item(self.id)

    def _activate_single_check(self) -> None:
        app = self.app
        if isinstance(app, FvLabApp) and self.target_tag:
            app.run_target_check(self.target_tag)

    def on_click(self, event: Click) -> None:
        if event.button != 1:
            return
        event.stop()
        pad_l = self.styles.padding.left
        if 0 <= event.x < pad_l + 2:
            self._activate_single_check()
        else:
            self._activate_jump()

    def on_key(self, event: Key) -> None:
        if event.key == "enter":
            event.stop()
            self._activate_jump()
            return
        if event.key == "space":
            event.stop()
            self._activate_single_check()
            return
        if event.key in ("up", "down", "k", "j") and self.parent is not None:
            siblings = [w for w in self.parent.children if isinstance(w, JumpItem) and w.display]
            if self in siblings:
                event.stop()
                idx = siblings.index(self)
                step = -1 if event.key in ("up", "k") else 1
                nxt = siblings[(idx + step) % len(siblings)]
                nxt.focus()
                nxt.scroll_visible(animate=False)


class LabListItem(ListItem):
    def __init__(self, lab: dict[str, Any]) -> None:
        self.lab_id = lab["id"]
        self.lab_num = int(lab["num"])
        self.lab_title = str(lab["title"])
        self._label = Label(f"⬛ {self.lab_num:02d}  {self.lab_title}")
        super().__init__(self._label, id=f"lab-{lab['id']}")

    def refresh_state(self, state: str) -> None:
        info = STATE_META[state]  # type: ignore[index]
        self._label.update(f"{info['dot']} {self.lab_num:02d}  {self.lab_title}")


class FvLabApp(App[int]):
    """Clean, balanced lab reader and runner across narrow sidebars, panels, and fullscreen."""

    CSS_PATH = Path(__file__).resolve().parent / "styles.tcss"
    TITLE = "fvLab"

    BINDINGS = [
        Binding("1", "goto_tab('tab-primer')", "导读", show=False),
        Binding("2", "goto_tab('tab-task')", "题目", show=False),
        Binding("3", "goto_tab('tab-example')", "示例", show=False),
        Binding("4", "goto_tab('tab-hint')", "提示", show=False),
        Binding("5", "goto_tab('tab-check')", "验收", show=False),
        Binding("6", "goto_tab('tab-docs')", "总览", show=False),
        Binding("[", "prev_lab", "上关", show=False),
        Binding("]", "next_lab", "下关", show=False),
        Binding("r", "run_check", "验收", show=False),
        Binding("x", "stop_check", "停止", show=False),
        Binding("w", "toggle_watch", "监听", show=False),
        Binding("z", "toggle_wrap", "换行", show=False),
        Binding("o", "open_primary", "打开", show=False),
        Binding("c", "copy_context", "复制", show=False),
        Binding("m", "toggle_sidebar", "侧栏", show=False),
        Binding("j", "scroll_line(1)", "下滚", show=False),
        Binding("k", "scroll_line(-1)", "上滚", show=False),
        Binding("space", "scroll_page(1)", "下页", show=False),
        Binding("b", "scroll_page(-1)", "上页", show=False),
        Binding("g", "scroll_edge('top')", "回顶", show=False),
        Binding("G", "scroll_edge('bottom')", "到底", show=False),
        Binding("backspace", "subdoc_back", "返回", show=False),
        Binding("minus", "cycle_hint(-1)", "上题提示", show=False),
        Binding("equals", "cycle_hint(1)", "下题提示", show=False),
        Binding("h", "cycle_hint(-1)", "上题提示", show=False),
        Binding("l", "cycle_hint(1)", "下题提示", show=False),
        Binding("v", "toggle_hint_level", "切换提示深度", show=False),
        Binding("comma", "open_settings", "设置", show=False),
        Binding("question_mark", "open_help", "帮助", show=False),
        Binding("f1", "open_help", "帮助", show=False),
        Binding("q", "quit", "退出", show=False),
    ]

    def __init__(self, initial_lab: str | None = None) -> None:
        super().__init__()
        valid_ids = [item["id"] for item in fvlab.LABS]
        self.current_lab = initial_lab if initial_lab in valid_ids else valid_ids[0]
        self.sidebar_hidden = False
        self.current_hint_task: str | None = None
        self.current_hint_level: int = 1
        self.current_doc_rel: str = OVERVIEW_DOCS[0][2]
        self._md_sources: dict[str, Path] = {}
        self._task_subdoc: Path | None = None
        self._primer_subdoc: Path | None = None
        self._docs_subdoc: Path | None = None
        self._check_running = False
        self._checking_lab: str | None = None
        self._checking_targets: tuple[str, ...] | None = None
        self._logs_by_lab: dict[str, list[str]] = {}
        self._active_run_logs: list[str] = []
        self.store = StateStore(fvlab.ROOT)
        cfg = self.store.get_settings()
        self._watch_enabled = bool(cfg["watch_enabled"])
        self._watch_interval = float(cfg["watch_interval_sec"])
        self._log_wrap = bool(cfg["log_wrap"])
        self._syntax_theme = str(cfg["syntax_theme"])
        self._code_open_target = str(cfg["code_open_target"])
        self._watch_fp: str = ""
        self._watch_timer = None
        self._strip_mode: str = "stages"
        self._jump_map: dict[str, tuple[Path, int, str]] = {}
        self._jump_specs: list[tuple[str, str, str, str]] = []
        self._jump_tag_w: int = 2
        self._jump_loc_w: int = 13
        self._target_by_tag: dict[str, tuple[Path, int]] = {}
        self._hint_task_ids: dict[str, str] = {}
        self._example_items: list[tuple[str, Path, str]] = []
        self._current_example_idx: int = 0
        self._example_btn_ids: dict[str, int] = {}
        self._run_tasks: dict[str, str] = {}
        self._summary_override: tuple[int, int] | None = None
        self._spin_idx = 0
        self._check_started_at = 0.0
        self._spin_timer = None
        self._vp_width: int = 120
        self._vp_height: int = 34
        self._proc_lock = threading.Lock()
        self._active_proc: subprocess.Popen[str] | None = None
        self._cancel_event = threading.Event()
        self._shutting_down = False
        self._run_gen = 0
        self._load_lock = asyncio.Lock()

    def compose(self) -> ComposeResult:
        total_stages = len(fvlab.LABS)
        with Horizontal(id="compact-bar"):
            yield Button("<", id="btn-prev-lab")
            yield Static("", id="compact-title")
            yield Button(">", id="btn-next-lab")
            yield Button("设置", id="btn-settings")
            yield Button("🟨 待检", id="btn-quick-check")

        with Horizontal(id="body"):
            with Vertical(id="sidebar"):
                yield Static(f"fvLab  0/{total_stages}", id="sidebar-title")
                yield ListView(
                    *(LabListItem(item) for item in fvlab.LABS),
                    id="lab-list",
                )

            with Vertical(id="main-pane"):
                with Horizontal(id="wide-bar"):
                    yield Static("", id="wide-title")
                    yield Button("设置", id="btn-wide-settings")
                    yield Button("🟨 待检", id="state-pill")

                with TabbedContent(initial="tab-task", id="tabs"):
                    with TabPane("1 导读", id="tab-primer"):
                        with Horizontal(id="primer-subdoc-bar", classes="subdoc-bar"):
                            yield Button("< 返回", id="btn-primer-back")
                            yield Static("", id="primer-subdoc-path")
                        with VerticalScroll(classes="doc-scroll", id="primer-scroll"):
                            yield Markdown("", id="primer-md", open_links=False)

                    with TabPane("2 题目", id="tab-task"):
                        with Vertical(id="jump-panel"):
                            with VerticalScroll(id="jump-buttons"):
                                pass
                        with Horizontal(id="task-subdoc-bar", classes="subdoc-bar"):
                            yield Button("< 返回", id="btn-task-back")
                            yield Static("", id="task-subdoc-path")
                        with VerticalScroll(classes="doc-scroll", id="task-scroll"):
                            yield Markdown("", id="task-md", open_links=False)

                    with TabPane("3 示例", id="tab-example"):
                        with HorizontalGroup(id="example-files-group", classes="action-bar"):
                            pass
                        with HorizontalGroup(id="example-action-bar", classes="action-bar"):
                            yield Button("打开源码", id="btn-open-example", classes="-primary")
                            yield Button("复制路径", id="btn-copy-example-path")
                        with ScrollableContainer(classes="code-scroll", id="example-scroll"):
                            yield Static("", id="example-code")

                    with TabPane("4 提示", id="tab-hint"):
                        with HorizontalGroup(classes="action-bar", id="hint-task-bar"):
                            pass
                        with HorizontalGroup(classes="action-bar", id="hint-level-bar"):
                            yield Button("L1 思路", id="btn-hint-l1", classes="-primary")
                            yield Button("L2 写法", id="btn-hint-l2")
                            yield Button("打开源码", id="btn-hint-open")
                        with VerticalScroll(classes="doc-scroll", id="hint-scroll"):
                            yield Markdown("", id="hint-md", open_links=False)

                    with TabPane("5 验收", id="tab-check"):
                        with HorizontalGroup(id="check-action-bar", classes="action-bar"):
                            yield Button("运行", id="btn-run-check", classes="-success")
                            yield Button("监听", id="btn-toggle-watch")
                            yield Button("换行", id="btn-toggle-wrap")
                            yield Button("复制", id="btn-copy-log")
                            yield Button("下一关 ->", id="btn-graduate", classes="-primary")
                        with Vertical(id="check-log-host"):
                            yield RichLog(
                                id="check-log",
                                highlight=True,
                                markup=False,
                                wrap=True,
                                min_width=1,
                            )
                        with Horizontal(id="check-progress-row"):
                            yield ProgressBar(
                                total=100,
                                show_eta=False,
                                show_percentage=False,
                                id="check-progress-bar",
                            )
                            yield Static("待检", id="check-score")

                    with TabPane("6 总览", id="tab-docs"):
                        with HorizontalGroup(classes="action-bar", id="docs-action-bar"):
                            for btn_id, label, _rel in OVERVIEW_DOCS:
                                yield Button(label, id=btn_id)
                        with Horizontal(id="docs-subdoc-bar", classes="subdoc-bar"):
                            yield Button("< 返回", id="btn-docs-back")
                            yield Static("", id="docs-subdoc-path")
                        with VerticalScroll(classes="doc-scroll", id="docs-scroll"):
                            yield Markdown("", id="docs-md", open_links=False)

        with Horizontal(id="bottom-bar"):
            yield Button("? 帮助", id="btn-help")
            yield Static("", id="bottom-hint", markup=False)
            yield Static("", id="bottom-spacer")
            yield StageStrip("", id="stage-segments")

    async def on_mount(self) -> None:
        self.query_one("#jump-buttons", VerticalScroll).can_focus = False
        self._vp_width = self.size.width or 120
        self._vp_height = self.size.height or 34
        self._apply_layout(self._vp_width, self._vp_height)
        self._sync_sidebar_selection()
        await self._load_lab(self.current_lab)
        await self._load_overview_doc(self.current_doc_rel)
        init_state = self.store.effective_state(self._lab_meta())
        init_tab = "tab-primer" if init_state in ("todo", "locked") else "tab-task"
        self.action_goto_tab(init_tab)
        self._sync_watch_controls()
        self._sync_wrap_controls()
        self._rerender_check_log()
        if self._watch_enabled:
            self._reschedule_watch_timer()

        cur_meta = self._lab_meta()
        if (
            self.store.root == fvlab.ROOT
            and cur_meta["status"] == "OPEN"
            and self.store.effective_state(cur_meta) == "fail"
            and self.store.needs_legacy_task_migration(self.current_lab)
        ):
            self._start_check(self.current_lab, switch_tab=False)

    def on_unmount(self) -> None:
        self._shutting_down = True
        self._stop_spinner()
        if self._watch_timer is not None:
            self._watch_timer.stop()
            self._watch_timer = None
        self.abort_active_check(user_stopped=False)

    async def action_quit(self) -> None:  # type: ignore[override]
        self._shutting_down = True
        self.abort_active_check(user_stopped=False)
        self.exit(0)

    def _safe_call_from_thread(self, fn: Any, *args: Any) -> None:
        if self._shutting_down:
            return
        try:
            self.call_from_thread(fn, *args)
        except RuntimeError:
            pass

    def _current_display_logs(self) -> list[str]:
        if self._check_running:
            active_tab = self.query_one("#tabs", TabbedContent).active
            if self._checking_lab == self.current_lab or active_tab == "tab-check":
                return self._active_run_logs
        return self._logs_by_lab.get(self.current_lab, [])

    def _write_empty_log_cue(self) -> None:
        log = self.query_one("#check-log", RichLog)
        log.clear()
        if self._lab_meta()["status"] != "OPEN":
            log.write("本阶段尚未解锁，可在「1 导读」预览阶段目标与衔接脉络。")
        else:
            log.write("按 r 或点「运行」执行当前阶段验收。")

    def _rerender_check_log(self) -> None:
        log = self.query_one("#check-log", RichLog)
        log.wrap = self._log_wrap
        log.clear()
        lines = self._current_display_logs()
        if lines:
            for line in lines:
                log.write(line)
        else:
            self._write_empty_log_cue()

    def _snap_tabs_underline(self) -> None:
        try:
            self.query_one(Tabs)._highlight_active(animate=False)
        except Exception:
            pass

    def on_resize(self, event: Resize) -> None:
        width_changed = event.size.width != self._vp_width
        self._vp_width = event.size.width
        self._vp_height = event.size.height
        self._apply_layout(self._vp_width, self._vp_height)
        self._refresh_status_indicators()
        if width_changed:
            self.call_after_refresh(self._snap_tabs_underline)
        if width_changed and self._log_wrap and self._current_display_logs():
            self.call_after_refresh(self._rerender_check_log)
        for md_id in ("primer-md", "task-md", "hint-md", "docs-md"):
            self.call_after_refresh(self._fit_markdown_tables, md_id)

    def _sync_screen_classes(self, scr: Screen[Any]) -> None:
        w, h = self._vp_width, self._vp_height
        scr.set_class(w < NARROW_WIDTH, "narrow")
        scr.set_class(h < SHORT_HEIGHT, "short")
        scr.set_class(w >= ULTRAWIDE_WIDTH, "ultrawide")
        scr.set_class(self.sidebar_hidden and w >= NARROW_WIDTH, "sidebar-hidden")

    def _apply_layout(self, width: int, height: int) -> None:
        self._vp_width = width
        self._vp_height = height
        for scr in self.screen_stack:
            self._sync_screen_classes(scr)

    def _focus_tab_primary_scroll(self, tab_id: str) -> None:
        if len(self.screen_stack) > 1:
            return
        tabs = self.query_one("#tabs", TabbedContent)
        if tabs.active != tab_id:
            return
        sel = TAB_PRIMARY_SCROLL.get(tab_id)
        if not sel:
            return
        try:
            target = self.query_one(sel)
            if self.focused is not target:
                self.set_focus(target)
        except Exception:
            pass

    def _active_scroll_widget(self) -> Any | None:
        active = self.query_one("#tabs", TabbedContent).active
        sel = TAB_PRIMARY_SCROLL.get(active)
        if not sel:
            return None
        try:
            return self.query_one(sel)
        except Exception:
            return None

    def action_scroll_line(self, delta: int) -> None:
        if len(self.screen_stack) > 1 or isinstance(self.focused, (Input, Select, JumpItem)):
            return
        scroll = self._active_scroll_widget()
        if scroll is None:
            return
        if delta > 0:
            scroll.scroll_down(animate=False)
        else:
            scroll.scroll_up(animate=False)

    def action_scroll_page(self, delta: int) -> None:
        if len(self.screen_stack) > 1 or isinstance(
            self.focused, (Input, Select, Button, JumpItem, ListView)
        ):
            return
        scroll = self._active_scroll_widget()
        if scroll is None:
            return
        if delta > 0:
            scroll.scroll_page_down(animate=False)
        else:
            scroll.scroll_page_up(animate=False)

    def action_scroll_edge(self, where: str) -> None:
        if len(self.screen_stack) > 1 or isinstance(self.focused, (Input, Select)):
            return
        scroll = self._active_scroll_widget()
        if scroll is None:
            return
        if where == "top":
            scroll.scroll_home(animate=False)
        else:
            scroll.scroll_end(animate=False)

    async def action_subdoc_back(self) -> None:
        if len(self.screen_stack) > 1 or isinstance(self.focused, Input):
            return
        active_tab = self.query_one("#tabs", TabbedContent).active
        if active_tab == "tab-primer" and self._primer_subdoc is not None:
            await self._restore_subdoc("primer")
        elif active_tab == "tab-task" and self._task_subdoc is not None:
            await self._restore_subdoc("task")
        elif active_tab == "tab-docs" and self._docs_subdoc is not None:
            await self._restore_subdoc("docs")

    async def action_cycle_hint(self, step: int) -> None:
        if len(self.screen_stack) > 1 or isinstance(self.focused, (Input, Select)):
            return
        if self.query_one("#tabs", TabbedContent).active != "tab-hint":
            return
        lab_hints = fvlab.HINTS.get(self.current_lab, {})
        keys = list(lab_hints.keys())
        if keys and self.current_hint_task in lab_hints:
            idx = keys.index(self.current_hint_task)
            self.current_hint_task = keys[(idx + step) % len(keys)]
            self.current_hint_level = 1
            await self._render_hint()

    async def action_toggle_hint_level(self) -> None:
        if len(self.screen_stack) > 1 or isinstance(self.focused, (Input, Select)):
            return
        if self.query_one("#tabs", TabbedContent).active != "tab-hint":
            return
        if self.current_hint_task:
            self.current_hint_level = 2 if self.current_hint_level == 1 else 1
            await self._render_hint()

    def _lab_meta(self, lab_id: str | None = None) -> dict[str, Any]:
        return fvlab.LAB_BY_ID[lab_id or self.current_lab]

    def toggle_strip_mode(self) -> None:
        self._strip_mode = "tasks" if self._strip_mode == "stages" else "stages"
        self._refresh_bottom_bar()

    async def activate_strip_cell(self, idx: int) -> None:
        if idx < 0:
            return
        if self._strip_mode == "tasks":
            targets = self._lab_meta().get("targets", [])
            if idx < len(targets):
                self.activate_jump_item(f"jump-{idx}")
            return
        if idx < len(fvlab.LABS):
            await self.select_lab_by_index(idx)

    async def select_lab_by_index(self, idx: int) -> None:
        if 0 <= idx < len(fvlab.LABS):
            target_id = fvlab.LABS[idx]["id"]
            if target_id != self.current_lab:
                await self._load_lab(target_id)
                self._sync_sidebar_selection()

    def activate_jump_item(self, item_id: str) -> None:
        if item_id in self._jump_map:
            path, fallback_lineno, func_name = self._jump_map[item_id]
            lineno = (fvlab.find_def_line(path, func_name) if func_name else None) or fallback_lineno
            self._open_in_vscode(path, lineno)

    def run_target_check(self, tag: str) -> None:
        meta = self._lab_meta()
        if meta["status"] != "OPEN":
            self.notify("本阶段尚未解锁", severity="warning")
            return
        expanded = fvlab.expand_only_targets(meta, tag)
        if not expanded:
            return
        self._start_check(
            self.current_lab,
            switch_tab=False,
            only_targets=tuple(expanded),
        )

    def _pending_running_targets(self, lab_id: str) -> set[str]:
        if (
            self._check_running
            and self._checking_lab == lab_id
            and self._checking_targets is not None
        ):
            return {
                t.upper()
                for t in self._checking_targets
                if t.upper() not in self._run_tasks
            }
        return set()

    def _sync_sidebar_selection(self) -> None:
        list_view = self.query_one("#lab-list", ListView)
        for idx, item in enumerate(fvlab.LABS):
            if item["id"] == self.current_lab:
                list_view.index = idx
                break

    def _update_header_titles(self) -> None:
        meta = self._lab_meta()
        watch = " · 监听" if self._watch_enabled else ""
        if self._vp_width < 56:
            compact_txt = f"{meta['num']:02d} · {meta['title']}"
        else:
            compact_txt = f"{meta['num']:02d} · {meta['title']}{watch}"
        self.query_one("#compact-title", Static).update(compact_txt)
        self.query_one("#wide-title", Static).update(
            f"{meta['num']:02d} · {meta['title']}  [#7e889c]{meta['tools']}{watch}[/]"
        )

    def _refresh_bottom_bar(self) -> None:
        self.query_one("#bottom-hint", Static).update(
            "  r 验收 · , 设置" if self._vp_width >= 60 else ""
        )
        cur = self._lab_meta()
        if self._strip_mode == "tasks":
            targets = cur.get("targets", [])
            if not targets:
                dot = STATE_META[self.store.effective_state(cur)]["dot"]
                self.query_one("#stage-segments", StageStrip).update(
                    f"{dot} [#7e889c]00/00[/]"
                )
                return
            t_states = self._effective_live_task_states(cur)
            pending_run = self._pending_running_targets(cur["id"])
            frame = SPINNER_FRAMES[self._spin_idx % len(SPINNER_FRAMES)]
            parts: list[str] = []
            passed_cnt = 0
            for tag, _rel, _fn in targets:
                key = str(tag).upper()
                st: LabState = t_states.get(key, "todo")
                if st in ("passed", "archived"):
                    passed_cnt += 1
                if key in pending_run:
                    parts.append(f"[bold #7dcfff]{frame} [/]")
                else:
                    parts.append(STATE_META[st]["dot"])
            total_tasks = len(targets)
            self.query_one("#stage-segments", StageStrip).update(
                f"{''.join(parts)} [#7e889c]{passed_cnt:02d}/{total_tasks:02d}[/]"
            )
            return

        total_stages = len(fvlab.LABS)
        parts = []
        for item in fvlab.LABS:
            st = self.store.effective_state(item)
            dot = STATE_META[st]["dot"]
            if item["id"] == self.current_lab:
                parts.append(f"[bold underline]{dot}[/]")
            else:
                parts.append(dot)
        self.query_one("#stage-segments", StageStrip).update(
            f"{''.join(parts)} [#7e889c]{cur['num']:02d}/{total_stages:02d}[/]"
        )

    def _effective_live_task_states(self, meta: dict[str, Any]) -> dict[str, LabState]:
        if self._check_running and self._checking_lab == meta["id"]:
            tags = [str(tag).upper() for tag, _rel, _fn in meta.get("targets", [])]
            if self._checking_targets is not None:
                live = self.store.task_states(meta)
                for t in self._checking_targets:
                    live[t.upper()] = "todo"
            else:
                live = {t: "todo" for t in tags}
            for k, v in self._run_tasks.items():
                if v == "passed":
                    live[k] = "passed"
                elif v == "fail":
                    live[k] = "fail"
                else:
                    live[k] = "todo"
            return live
        return self.store.task_states(meta)

    def _refresh_task_button_styles(self) -> None:
        meta = self._lab_meta()
        t_states = self._effective_live_task_states(meta)
        pending_run = self._pending_running_targets(meta["id"])
        frame = SPINNER_FRAMES[self._spin_idx % len(SPINNER_FRAMES)]

        for btn_id, tag, loc, func_name in self._jump_specs:
            try:
                row = self.query_one(f"#{btn_id}", JumpItem)
            except Exception:
                continue
            tag_up = tag.upper()
            st: LabState = t_states.get(tag_up, "todo")
            is_spinning = tag_up in pending_run
            dot = f"{frame} " if is_spinning else STATE_META[st]["dot"]
            row.set_text(
                f"{dot} {tag:<{self._jump_tag_w}}  {loc:<{self._jump_loc_w}}  {func_name}"
            )
            for cls in ALL_STATE_CLASSES:
                row.remove_class(cls)
            row.add_class("state-running" if is_spinning else f"state-{st}")

        for btn_id, key in self._hint_task_ids.items():
            try:
                btn = self.query_one(f"#{btn_id}", Button)
            except Exception:
                continue
            is_selected = key == self.current_hint_task
            btn.set_class(is_selected, "-primary")
            for cls in ALL_STATE_CLASSES:
                btn.remove_class(cls)
            tag_up = key.upper()
            if not is_selected:
                if tag_up in pending_run:
                    btn.add_class("state-running")
                elif tag_up in t_states:
                    btn.add_class(f"state-{t_states[tag_up]}")

    def _sync_cached_progress_bar(self, cur_state: LabState) -> None:
        if self._check_running:
            return
        bar = self.query_one("#check-progress-bar", ProgressBar)
        score_widget = self.query_one("#check-score", Static)
        entry = self.store.data.get(self.current_lab)
        if (
            cur_state in ("todo", "fail", "passed", "archived")
            and isinstance(entry, dict)
            and isinstance(entry.get("passed"), int)
            and not isinstance(entry.get("passed"), bool)
            and isinstance(entry.get("total"), int)
            and not isinstance(entry.get("total"), bool)
            and entry["total"] > 0
            and (cur_state != "todo" or entry["passed"] > 0)
        ):
            p, t = int(entry["passed"]), int(entry["total"])
            bar.update(total=t, progress=p)
            if entry.get("timed_out"):
                score_widget.update("超时")
            elif cur_state == "fail" and p >= t:
                score_widget.update("未过")
            else:
                score_widget.update(f"{p}/{t}")
        elif cur_state == "locked":
            bar.update(total=100, progress=0)
            score_widget.update("未锁")
        else:
            bar.update(total=100, progress=0)
            score_widget.update("待检")

    def _live_target_counts(self) -> tuple[int, int, int]:
        """Return (seen_targets, passed_targets, total_targets) for the running stage."""
        meta = fvlab.LAB_BY_ID.get(self._checking_lab or self.current_lab, {})
        target_tags = [str(t).upper() for t, _r, _f in meta.get("targets", [])]
        if self._checking_targets is not None:
            active_tags = [t.upper() for t in self._checking_targets]
        else:
            active_tags = target_tags
        if active_tags:
            seen = sum(1 for t in active_tags if t in self._run_tasks)
            passed = sum(1 for t in active_tags if self._run_tasks.get(t) == "passed")
            return seen, passed, len(active_tags)
        if self._summary_override is not None:
            p, tot = self._summary_override
            return tot, p, max(1, tot)
        return 0, 0, 1

    def _running_pill_text(self, frame: str, elapsed: int) -> str:
        if self._checking_targets:
            joined = ",".join(self._checking_targets)
            tag_lbl = joined if len(joined) <= 5 else f"{self._checking_targets[0]}+"
            return f"{frame} {tag_lbl}"
        return f"{frame} {elapsed}s"

    def _running_spinner_text(self) -> tuple[str, str]:
        frame = SPINNER_FRAMES[self._spin_idx % len(SPINNER_FRAMES)]
        elapsed = int(max(0.0, time.monotonic() - self._check_started_at))
        seen, passed, total = self._live_target_counts()
        if seen > 0:
            score_txt = f"{frame} {passed}/{total} · {elapsed}s"
        elif self._checking_targets:
            score_txt = f"{frame} {','.join(self._checking_targets)} · {elapsed}s"
        else:
            score_txt = f"{frame} {elapsed}s"
        return frame, score_txt

    def _tick_spinner(self) -> None:
        if not self._check_running:
            self._stop_spinner()
            return
        self._spin_idx = (self._spin_idx + 1) % len(SPINNER_FRAMES)
        frame, score_txt = self._running_spinner_text()
        elapsed = int(max(0.0, time.monotonic() - self._check_started_at))
        pill_txt = self._running_pill_text(frame, elapsed)
        if self._checking_lab == self.current_lab:
            self.query_one("#state-pill", Button).label = pill_txt
            self.query_one("#btn-quick-check", Button).label = pill_txt
            self.query_one("#btn-run-check", Button).label = f"{frame} 停止"
            if self._checking_targets is not None:
                self._refresh_task_button_styles()
                if self._strip_mode == "tasks":
                    self._refresh_bottom_bar()
        else:
            short_id = (self._checking_lab or "")[:2]
            self.query_one("#btn-run-check", Button).label = f"{frame} 停 {short_id}"
        self.query_one("#check-score", Static).update(score_txt)

    def _stop_spinner(self) -> None:
        if self._spin_timer is not None:
            self._spin_timer.stop()
            self._spin_timer = None

    def _refresh_status_indicators(self) -> None:
        total_stages = len(fvlab.LABS)
        done_count = sum(
            1
            for item in fvlab.LABS
            if self.store.effective_state(item) in ("passed", "archived")
        )
        self._refresh_bottom_bar()
        self.query_one("#sidebar-title", Static).update(f"fvLab  {done_count}/{total_stages}")

        cur_meta = self._lab_meta()
        cur_state = self.store.effective_state(cur_meta)
        wide_pill = self.query_one("#state-pill", Button)
        narrow_pill = self.query_one("#btn-quick-check", Button)
        run_btn = self.query_one("#btn-run-check", Button)
        for widget in (wide_pill, narrow_pill):
            for cls in ALL_STATE_CLASSES:
                widget.remove_class(cls)

        is_cur_running = self._check_running and self._checking_lab == self.current_lab
        if self._check_running:
            frame, score_txt = self._running_spinner_text()
            elapsed = int(max(0.0, time.monotonic() - self._check_started_at))
            run_btn.set_class(False, "-success")
            run_btn.set_class(True, "state-running")
            self.query_one("#check-score", Static).update(score_txt)
            if is_cur_running:
                pill_txt = self._running_pill_text(frame, elapsed)
                wide_pill.add_class("state-running")
                narrow_pill.add_class("state-running")
                wide_pill.label = pill_txt
                narrow_pill.label = pill_txt
                run_btn.label = f"{frame} 停止"
            else:
                short_id = (self._checking_lab or "")[:2]
                run_btn.label = f"{frame} 停 {short_id}"
        if not is_cur_running:
            if not self._check_running:
                run_btn.label = "运行"
                run_btn.set_class(False, "state-running")
                run_btn.set_class(True, "-success")
            info = STATE_META[cur_state]
            score = self.store.score_text(self.current_lab)
            badge = (
                f"{info['dot']} {score}"
                if (score and cur_state in ("todo", "fail", "passed", "archived"))
                else f"{info['dot']} {info['short']}"
            )
            wide_pill.add_class(f"state-{cur_state}")
            narrow_pill.add_class(f"state-{cur_state}")
            wide_pill.label = badge
            narrow_pill.label = badge

        is_open = cur_meta["status"] == "OPEN"
        self.query_one("#jump-panel").display = is_open
        self.query_one("#example-files-group").display = is_open and len(self._example_items) > 1
        self.query_one("#example-action-bar").display = is_open and bool(self._example_items)
        self.query_one("#hint-task-bar").display = is_open
        self.query_one("#hint-level-bar").display = is_open
        self.query_one("#check-action-bar").display = is_open or self._check_running
        self.query_one("#btn-graduate").display = (
            cur_state == "passed" and not self._check_running
        )

        bar = self.query_one("#check-progress-bar", ProgressBar)
        for cls in ("state-todo", "state-fail", "state-passed", "state-archived", "state-running"):
            bar.remove_class(cls)
        if self._check_running:
            bar.add_class("state-running")
        elif cur_state in ("todo", "fail", "passed", "archived"):
            bar.add_class(f"state-{cur_state}")
        self._sync_cached_progress_bar(cur_state)

        for item in self.query_one("#lab-list", ListView).query(LabListItem):
            item.refresh_state(self.store.effective_state(fvlab.LAB_BY_ID[item.lab_id]))
        self._refresh_task_button_styles()
        self._update_header_titles()

    def _set_subdoc_bar(self, tab: str, path: Path | None) -> None:
        bar = self.query_one(f"#{tab}-subdoc-bar", Horizontal)
        label = self.query_one(f"#{tab}-subdoc-path", Static)
        if path is None:
            bar.remove_class("visible")
            label.update("")
        else:
            bar.add_class("visible")
            try:
                rel = path.relative_to(fvlab.ROOT).as_posix()
            except ValueError:
                rel = str(path)
            label.update(rel)

    async def _restore_subdoc(self, tab: str) -> None:
        if tab == "task":
            guide_path = fvlab.ROOT / self._lab_meta()["dir"] / "guide.md"
            self._task_subdoc = None
            self._set_subdoc_bar("task", None)
            await self._render_md_file("task-md", guide_path, "")
            self.query_one("#task-scroll", VerticalScroll).scroll_home(animate=False)
        elif tab == "primer":
            primer_path = fvlab.ROOT / self._lab_meta()["dir"] / "primer.md"
            self._primer_subdoc = None
            self._set_subdoc_bar("primer", None)
            await self._render_md_file("primer-md", primer_path, "")
            self.query_one("#primer-scroll", VerticalScroll).scroll_home(animate=False)
        elif tab == "docs":
            self._docs_subdoc = None
            self._set_subdoc_bar("docs", None)
            await self._load_overview_doc(self.current_doc_rel)
            self.query_one("#docs-scroll", VerticalScroll).scroll_home(animate=False)

    def _fit_markdown_tables(self, widget_id: str) -> None:
        try:
            md = self.query_one(f"#{widget_id}", Markdown)
        except Exception:
            return
        for table in md.query(MarkdownTable):
            for tc in table.query(MarkdownTableContent):
                nat_w, col_cells = _compute_table_metrics(tc)
                if nat_w > 0:
                    tc.shrink = False
                    tc.styles.grid_columns = " ".join(str(c) for c in col_cells)
                    tc.styles.width = nat_w
                    tc.styles.min_width = nat_w
                    table.styles.overflow_x = "auto"

    async def _rebuild_examples(self, meta: dict[str, Any]) -> None:
        group = self.query_one("#example-files-group", HorizontalGroup)
        await group.remove_children()
        self._example_btn_ids.clear()
        self._example_items = fvlab.resolve_examples(meta)
        self._current_example_idx = 0
        if len(self._example_items) > 1:
            group.display = self._lab_meta()["status"] == "OPEN"
            btns = []
            for idx, (label, _path, _lexer) in enumerate(self._example_items):
                bid = f"exfile-{idx}"
                self._example_btn_ids[bid] = idx
                btns.append(
                    Button(label, id=bid, classes="-primary" if idx == 0 else "")
                )
            await group.mount(*btns)
        else:
            group.display = False
        self._render_example()

    def _current_example(self) -> tuple[str, Path, str] | None:
        if not self._example_items:
            return None
        idx = min(max(0, self._current_example_idx), len(self._example_items) - 1)
        return self._example_items[idx]

    def _render_example(self) -> None:
        code_widget = self.query_one("#example-code", Static)
        cur = self._current_example()
        for bid, idx in self._example_btn_ids.items():
            try:
                self.query_one(f"#{bid}", Button).set_class(
                    idx == self._current_example_idx, "-primary"
                )
            except Exception:
                pass
        if cur is not None and cur[1].is_file():
            _lbl, path, lexer = cur
            try:
                code = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                code = ""
            syntax = Syntax(
                code,
                lexer,
                theme=self._syntax_theme,
                line_numbers=True,
                word_wrap=False,
                background_color="#161a22",
            )
            code_widget.update(syntax)
        else:
            code_widget.update("本阶段尚未解锁，可在「1 导读」预览阶段目标与衔接脉络。")

    def _sync_watch_controls(self) -> None:
        btn = self.query_one("#btn-toggle-watch", Button)
        btn.label = "监听*" if self._watch_enabled else "监听"
        btn.set_class(self._watch_enabled, "-warning")
        self._update_header_titles()

    def _sync_wrap_controls(self) -> None:
        btn = self.query_one("#btn-toggle-wrap", Button)
        btn.label = "换行" if self._log_wrap else "横滚"
        btn.set_class(not self._log_wrap, "-primary")

    def _reschedule_watch_timer(self) -> None:
        if self._watch_timer is not None:
            self._watch_timer.stop()
            self._watch_timer = None
        if self._watch_enabled:
            self._watch_timer = self.set_interval(self._watch_interval, self._poll_watch)

    async def _render_md_file(
        self,
        widget_id: str,
        path: Path,
        fallback: str,
        *,
        anchor: str = "",
    ) -> None:
        self._md_sources[widget_id] = path
        md = self.query_one(f"#{widget_id}", Markdown)
        await md.update(_read_md_for_tui(path, fallback))
        self._fit_markdown_tables(widget_id)
        self.call_after_refresh(self._fit_markdown_tables, widget_id)
        if anchor:
            self.call_after_refresh(md.goto_anchor, anchor)

    def on_tabbed_content_tab_activated(
        self, event: TabbedContent.TabActivated
    ) -> None:
        tab_id = event.pane.id or ""
        tab_to_md = {
            "tab-primer": "primer-md",
            "tab-task": "task-md",
            "tab-hint": "hint-md",
            "tab-docs": "docs-md",
        }
        md_id = tab_to_md.get(tab_id)
        if md_id:
            self.call_after_refresh(self._fit_markdown_tables, md_id)
        if tab_id == "tab-check":
            self._rerender_check_log()
        if self.focused is None or event.pane not in self.focused.ancestors_with_self:
            self._focus_tab_primary_scroll(tab_id)

    async def _load_lab(self, lab_id: str) -> None:
        async with self._load_lock:
            if self._shutting_down or not self.is_running:
                return
            try:
                await self._load_lab_locked(lab_id)
            except NoMatches:
                if not self._shutting_down and self.is_running:
                    raise

    async def _load_lab_locked(self, lab_id: str) -> None:
        prev_id = self.current_lab
        if prev_id != lab_id:
            prev_meta = fvlab.LAB_BY_ID.get(prev_id)
            if prev_meta:
                self.store.graduate_if_passed(prev_meta)
        self.current_lab = lab_id
        self._task_subdoc = None
        self._primer_subdoc = None
        self._set_subdoc_bar("task", None)
        self._set_subdoc_bar("primer", None)
        meta = self._lab_meta(lab_id)
        self._watch_fp = compute_lab_fingerprint(fvlab.ROOT, meta)
        self._update_header_titles()
        self._refresh_bottom_bar()

        preview = _locked_preview_md(meta)
        await self._render_md_file("primer-md", fvlab.ROOT / meta["dir"] / "primer.md", preview)
        await self._render_md_file("task-md", fvlab.ROOT / meta["dir"] / "guide.md", preview)
        await self._rebuild_jump_buttons(meta)
        await self._rebuild_examples(meta)
        await self._rebuild_hint_buttons(lab_id)
        for scroll_id in ("#primer-scroll", "#task-scroll", "#example-scroll", "#hint-scroll"):
            try:
                self.query_one(scroll_id).scroll_home(animate=False)
            except Exception:
                pass
        if prev_id != lab_id:
            active_tab = self.query_one("#tabs", TabbedContent).active
            new_state = self.store.effective_state(meta)
            if (
                not self._check_running
                and active_tab == "tab-check"
                and new_state in ("todo", "locked")
            ):
                self.action_goto_tab("tab-primer")
            else:
                self._rerender_check_log()
        self._refresh_status_indicators()

    async def _rebuild_jump_buttons(self, meta: dict[str, Any]) -> None:
        container = self.query_one("#jump-buttons", VerticalScroll)
        await container.remove_children()
        self._jump_map.clear()
        self._jump_specs.clear()
        self._target_by_tag.clear()
        targets = meta.get("targets", [])
        if not targets:
            return
        t_states = self._effective_live_task_states(meta)
        rows_data: list[tuple[str, str, str, str]] = []
        for idx, (tag, rel, func_name) in enumerate(targets):
            abs_path = fvlab.ROOT / rel
            lineno = fvlab.find_def_line(abs_path, func_name) or 1
            btn_id = f"jump-{idx}"
            self._jump_map[btn_id] = (abs_path, lineno, str(func_name))
            self._target_by_tag[str(tag).lower()] = (abs_path, lineno)
            loc = f"{Path(rel).name}:{lineno}"
            rows_data.append((btn_id, str(tag), loc, str(func_name)))

        self._jump_tag_w = max(2, *(len(r[1]) for r in rows_data))
        self._jump_loc_w = max(12, *(len(r[2]) for r in rows_data))
        self._jump_specs = rows_data
        widgets = []
        pending_run = self._pending_running_targets(meta["id"])
        frame = SPINNER_FRAMES[self._spin_idx % len(SPINNER_FRAMES)]
        for btn_id, tag, loc, func_name in rows_data:
            tag_up = tag.upper()
            st: LabState = t_states.get(tag_up, "todo")
            is_spinning = tag_up in pending_run
            dot = f"{frame} " if is_spinning else STATE_META[st]["dot"]
            cls_state = "state-running" if is_spinning else f"state-{st}"
            widgets.append(
                JumpItem(
                    f"{dot} {tag:<{self._jump_tag_w}}  {loc:<{self._jump_loc_w}}  {func_name}",
                    item_id=btn_id,
                    target_tag=tag_up,
                    classes=f"jump-btn {cls_state}",
                )
            )
        await container.mount(*widgets)

    async def _rebuild_hint_buttons(self, lab_id: str) -> None:
        bar = self.query_one("#hint-task-bar", HorizontalGroup)
        await bar.remove_children()
        self._hint_task_ids.clear()
        lab_hints = fvlab.HINTS.get(lab_id, {})
        if not lab_hints:
            self.current_hint_task = None
            await self.query_one("#hint-md", Markdown).update(
                "本阶段尚未解锁，可在「1 导读」预览阶段目标与衔接脉络。"
            )
            return
        keys = list(lab_hints.keys())
        if self.current_hint_task not in lab_hints:
            self.current_hint_task = keys[0]
            self.current_hint_level = 1
        widgets = []
        for key in keys:
            btn_id = f"hinttask-{key}"
            self._hint_task_ids[btn_id] = key
            widgets.append(
                Button(
                    key.upper(),
                    id=btn_id,
                    classes="-primary" if key == self.current_hint_task else "",
                )
            )
        await bar.mount(*widgets)
        await self._render_hint()

    async def _render_hint(self) -> None:
        lab_hints = fvlab.HINTS.get(self.current_lab, {})
        if not self.current_hint_task or self.current_hint_task not in lab_hints:
            return
        level = self.current_hint_level
        text = _format_md_for_tui(lab_hints[self.current_hint_task][0 if level == 1 else 1])
        self._md_sources["hint-md"] = fvlab.ROOT / self._lab_meta()["dir"] / "guide.md"
        await self.query_one("#hint-md", Markdown).update(text)
        self._fit_markdown_tables("hint-md")
        self.call_after_refresh(self._fit_markdown_tables, "hint-md")
        self.query_one("#btn-hint-l1", Button).set_class(level == 1, "-primary")
        self.query_one("#btn-hint-l2", Button).set_class(level == 2, "-primary")
        try:
            self.query_one("#hint-scroll", VerticalScroll).scroll_home(animate=False)
        except Exception:
            pass
        self._refresh_task_button_styles()

    def _resolve_hint_target_file(self) -> tuple[Path, int] | None:
        if not self.current_hint_task:
            return None
        key = self.current_hint_task.lower()
        hint_targets = self._lab_meta().get("hint_targets", {})
        if key in hint_targets:
            spec = hint_targets[key]
            if isinstance(spec, (tuple, list)) and len(spec) >= 2:
                p = fvlab.ROOT / str(spec[0])
                line = fvlab.find_def_line(p, spec[1]) or 1
                return (p, line)
            p = fvlab.ROOT / str(spec)
            return (p, 1)
        if key in self._target_by_tag:
            return self._target_by_tag[key]
        return None

    def _open_current_hint_target(self) -> None:
        resolved = self._resolve_hint_target_file()
        if resolved is not None and resolved[0].exists():
            self._open_in_vscode(resolved[0], resolved[1])
            return
        self.action_open_primary()

    async def _load_overview_doc(self, rel_path: str) -> None:
        self.current_doc_rel = rel_path
        self._docs_subdoc = None
        self._set_subdoc_bar("docs", None)
        path = fvlab.ROOT / rel_path
        await self._render_md_file("docs-md", path, f"未找到文档：`{rel_path}`")
        for btn_id, _label, rel in OVERVIEW_DOCS:
            try:
                self.query_one(f"#{btn_id}", Button).set_class(rel == rel_path, "-primary")
            except Exception:
                pass

    # --- Internal Markdown Link Interception ---

    async def on_markdown_link_clicked(self, event: Markdown.LinkClicked) -> None:
        event.prevent_default()
        event.stop()
        href = event.href.strip()
        if not href:
            return
        if href.startswith(("http://", "https://")):
            webbrowser.open(href)
            return

        raw_path, _has_hash, raw_frag = href.partition("#")
        clean_href = unquote(raw_path).strip()
        anchor = unquote(raw_frag).strip()

        if not clean_href:
            if anchor:
                event.markdown.goto_anchor(anchor)
            return

        line_num = 1
        col_num: int | None = None
        m_fline = _RE_FRAG_LINE.match(anchor)
        if m_fline:
            line_num = max(1, int(m_fline.group(1)))
            if m_fline.group(2):
                col_num = max(1, int(m_fline.group(2)))
            anchor = ""
        else:
            m_cline = _RE_COLON_LINE.match(clean_href)
            if m_cline and not (len(m_cline.group(1)) == 1 and m_cline.group(1).isalpha()):
                clean_href = m_cline.group(1)
                line_num = max(1, int(m_cline.group(2)))
                if m_cline.group(3):
                    col_num = max(1, int(m_cline.group(3)))

        widget_id = event.markdown.id or "task-md"
        base_file = self._md_sources.get(widget_id)
        if base_file is None:
            base_file = fvlab.ROOT / self._lab_meta()["dir"] / "guide.md"
        target = (base_file.parent / clean_href).resolve()

        if target.is_dir():
            for cand_name in ("guide.md", "primer.md", "README.md"):
                cand = (target / cand_name).resolve()
                if cand.is_file():
                    target = cand
                    break

        if not target.is_file():
            self.notify(f"未找到：{clean_href}", severity="warning")
            return

        meta = self._lab_meta()
        lab_dir = (fvlab.ROOT / meta["dir"]).resolve()
        primer_file = (lab_dir / "primer.md").resolve()
        guide_file = (lab_dir / "guide.md").resolve()

        if target == primer_file:
            self._primer_subdoc = None
            self._set_subdoc_bar("primer", None)
            await self._render_md_file("primer-md", primer_file, "", anchor=anchor)
            self.action_goto_tab("tab-primer")
            return
        if target == guide_file:
            self._task_subdoc = None
            self._set_subdoc_bar("task", None)
            await self._render_md_file("task-md", guide_file, "", anchor=anchor)
            self.action_goto_tab("tab-task")
            return

        for lid, lmeta in fvlab.LAB_BY_ID.items():
            other_dir = (fvlab.ROOT / lmeta["dir"]).resolve()
            if target == (other_dir / "primer.md").resolve():
                await self._load_lab(lid)
                self._sync_sidebar_selection()
                if anchor:
                    self.query_one("#primer-md", Markdown).goto_anchor(anchor)
                self.action_goto_tab("tab-primer")
                return
            if target == (other_dir / "guide.md").resolve():
                await self._load_lab(lid)
                self._sync_sidebar_selection()
                if anchor:
                    self.query_one("#task-md", Markdown).goto_anchor(anchor)
                self.action_goto_tab("tab-task")
                return

        for _btn_id, _label, rel in OVERVIEW_DOCS:
            if target == (fvlab.ROOT / rel).resolve():
                await self._load_overview_doc(rel)
                if anchor:
                    self.query_one("#docs-md", Markdown).goto_anchor(anchor)
                self.action_goto_tab("tab-docs")
                return

        if target.suffix.lower() == ".md":
            if widget_id == "primer-md":
                self._primer_subdoc = target
                self._set_subdoc_bar("primer", target)
                await self._render_md_file("primer-md", target, "", anchor=anchor)
                if not anchor:
                    self.query_one("#primer-scroll", VerticalScroll).scroll_home(animate=False)
            elif widget_id == "docs-md":
                self._docs_subdoc = target
                self._set_subdoc_bar("docs", target)
                await self._render_md_file("docs-md", target, "", anchor=anchor)
                if not anchor:
                    self.query_one("#docs-scroll", VerticalScroll).scroll_home(animate=False)
            else:
                self._task_subdoc = target
                self._set_subdoc_bar("task", target)
                await self._render_md_file("task-md", target, "", anchor=anchor)
                if not anchor:
                    self.query_one("#task-scroll", VerticalScroll).scroll_home(animate=False)
                self.action_goto_tab("tab-task")
            return

        # Declaratively check if target matches an example file of any stage
        ex_match: tuple[str, int] | None = None
        for lid, lmeta in fvlab.LAB_BY_ID.items():
            for e_idx, (_lbl, e_path, _lex) in enumerate(fvlab.resolve_examples(lmeta)):
                if target == e_path:
                    ex_match = (lid, e_idx)
                    break
            if ex_match is not None:
                break

        if ex_match is not None and (
            self._code_open_target == "tui" or _find_vscode_cmd() is None
        ):
            ex_lid, ex_idx = ex_match
            if ex_lid != self.current_lab:
                await self._load_lab(ex_lid)
                self._sync_sidebar_selection()
            self._current_example_idx = ex_idx
            self._render_example()
            self.action_goto_tab("tab-example")
            return

        self._open_in_vscode(target, line_num, col_num)

    # --- VS Code / Clipboard / Watch / Check ---

    def _open_in_vscode(self, path: Path, line: int = 1, col: int | None = None) -> None:
        code_cmd = _find_vscode_cmd()
        loc_str = f"{path}:{line}:{col}" if col else f"{path}:{line}"
        if not code_cmd:
            self._copy_text(loc_str, "路径与行号（未检测到 VS Code）")
            return
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.Popen(
                [code_cmd, "-g", loc_str],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=no_win,
            )
        except OSError:
            self._copy_text(loc_str, "路径与行号")
            return

        def _reap() -> None:
            try:
                rc = proc.wait(timeout=10)
                if rc != 0:
                    self._safe_call_from_thread(
                        self._copy_text,
                        loc_str,
                        "路径与行号（VS Code 启动失败）",
                    )
            except Exception:
                pass

        threading.Thread(target=_reap, daemon=True).start()

    def _copy_text(self, text: str, label: str = "内容") -> None:
        osc_ok = False
        try:
            self.copy_to_clipboard(text)
            osc_ok = True
        except Exception:
            pass

        native_ok = False
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if sys.platform == "win32":
            clip = shutil.which("clip")
            if clip:
                try:
                    payload = b"\xff\xfe" + text.encode("utf-16-le")
                    proc = subprocess.run(
                        [clip],
                        input=payload,
                        stdin=subprocess.PIPE,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=2,
                        creationflags=no_win,
                    )
                    native_ok = proc.returncode == 0
                except Exception:
                    pass
        elif sys.platform == "darwin":
            pb = shutil.which("pbcopy")
            if pb:
                try:
                    proc = subprocess.run(
                        [pb],
                        input=text.encode("utf-8"),
                        stdin=subprocess.PIPE,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=2,
                    )
                    native_ok = proc.returncode == 0
                except Exception:
                    pass
        else:
            if os.environ.get("WSL_DISTRO_NAME") and shutil.which("clip.exe"):
                try:
                    payload = b"\xff\xfe" + text.encode("utf-16-le")
                    proc = subprocess.run(
                        ["clip.exe"],
                        input=payload,
                        stdin=subprocess.PIPE,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=2,
                    )
                    native_ok = proc.returncode == 0
                except Exception:
                    pass
            if not native_ok:
                cmds: list[list[str]] = []
                if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
                    cmds.append(["wl-copy"])
                if os.environ.get("DISPLAY"):
                    if shutil.which("xclip"):
                        cmds.append(["xclip", "-selection", "clipboard"])
                    elif shutil.which("xsel"):
                        cmds.append(["xsel", "--clipboard", "--input"])
                for cmd in cmds:
                    try:
                        proc = subprocess.run(
                            cmd,
                            input=text.encode("utf-8"),
                            stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            timeout=2,
                        )
                        if proc.returncode == 0:
                            native_ok = True
                            break
                    except Exception:
                        continue

        if native_ok or osc_ok:
            self.notify(f"已复制{label}")

    def _poll_watch(self) -> None:
        if not self._watch_enabled or self._check_running:
            return
        meta = self._lab_meta()
        if meta["status"] != "OPEN":
            return
        current_fp = compute_lab_fingerprint(fvlab.ROOT, meta, force=True)
        if current_fp == self._watch_fp and self.store.is_lazy_green(meta):
            return
        if current_fp != self._watch_fp:
            self._watch_fp = current_fp
            self.store.mark_dirty_if_changed(meta)
            self._refresh_status_indicators()
            self._start_check(self.current_lab, switch_tab=False)

    def _record_run_task(self, tag: str, status: str) -> None:
        key = tag.upper()
        prev = self._run_tasks.get(key)
        if status == "fail":
            self._run_tasks[key] = "fail"
        elif status == "passed" and prev != "fail":
            self._run_tasks[key] = "passed"
        elif status == "todo" and prev not in ("fail", "passed"):
            self._run_tasks[key] = "todo"
        if self._run_tasks.get(key) != prev and self._checking_lab == self.current_lab:
            self._refresh_task_button_styles()
            if self._strip_mode == "tasks":
                self._refresh_bottom_bar()

    def _refresh_live_score(self, fallback: str = "") -> None:
        score = self.query_one("#check-score", Static)
        if self._check_running:
            _, score_txt = self._running_spinner_text()
            score.update(score_txt)
        elif fallback:
            score.update(fallback)

    def _sync_live_bar(self) -> None:
        bar = self.query_one("#check-progress-bar", ProgressBar)
        seen, passed, total = self._live_target_counts()
        if seen > 0:
            bar.update(total=total, progress=passed)
        self._refresh_live_score(f"{passed}/{total}" if seen > 0 else "")

    def _update_progress_from_line(self, line: str) -> None:
        bar = self.query_one("#check-progress-bar", ProgressBar)
        meta = fvlab.LAB_BY_ID.get(self._checking_lab or self.current_lab, {})
        test_map: dict[str, str] = meta.get("test_map", {})

        if line.startswith("=== [") and self._check_running:
            bar.update(total=None)
            self._refresh_live_score()
            return

        m_task = _RE_TASK_VERDICT.match(line)
        if m_task:
            verdict, tag = m_task.group(1), m_task.group(2)
            mapped_status = (
                "passed"
                if verdict == "PASS"
                else ("todo" if verdict == "TODO" else "fail")
            )
            self._record_run_task(tag, mapped_status)
            self._sync_live_bar()
            return

        m_rline = _RE_RUST_TEST_LINE.match(line)
        if m_rline and test_map:
            full_name, verdict = m_rline.group(1), m_rline.group(2)
            short_name = full_name.rsplit("::", 1)[-1]
            mapped = test_map.get(short_name)
            if mapped:
                pre_only = mapped.startswith("!")
                tag = mapped[1:] if pre_only else mapped
                if verdict == "ok":
                    if not pre_only:
                        self._record_run_task(tag, "passed")
                        self._sync_live_bar()
                else:
                    self._record_run_task(tag, "fail")
                    self._sync_live_bar()
            return

        m_sum = _RE_SUMMARY.search(line)
        if m_sum:
            passed, total = int(m_sum.group(1)), int(m_sum.group(2))
            self._summary_override = (passed, total)
            bar.update(total=max(1, total), progress=passed)
            self._refresh_live_score(f"{passed}/{total}")

    def _append_log(self, run_gen: int, lab_id: str, raw_line: str) -> None:
        if run_gen != self._run_gen:
            return
        line = fvlab.strip_ansi(raw_line)
        self._active_run_logs.append(line)
        self._logs_by_lab[lab_id] = list(self._active_run_logs)
        active_tab = self.query_one("#tabs", TabbedContent).active
        if self._checking_lab == self.current_lab or active_tab == "tab-check":
            self.query_one("#check-log", RichLog).write(line)
        self._update_progress_from_line(line)

    def abort_active_check(self, *, user_stopped: bool = False) -> None:
        with self._proc_lock:
            proc = self._active_proc
            self._active_proc = None
        was_running = self._check_running
        stopped_lab = self._checking_lab
        self._run_gen += 1
        self._cancel_event.set()
        if proc is not None:
            kill_process_tree(proc)
        self._check_running = False
        self._checking_lab = None
        self._checking_targets = None
        self._stop_spinner()
        if user_stopped and was_running and not self._shutting_down:
            msg = "[已停止] 已手动终止当前验收。"
            self._active_run_logs.append(msg)
            if stopped_lab:
                self._logs_by_lab[stopped_lab] = list(self._active_run_logs)
            if stopped_lab == self.current_lab or self.query_one("#tabs", TabbedContent).active == "tab-check":
                self.query_one("#check-log", RichLog).write(msg)
            self._refresh_status_indicators()

    def _finish_check(
        self,
        lab_id: str,
        run_gen: int,
        start_fp: str,
        rc: int,
        timed_out: bool = False,
        only_targets: tuple[str, ...] | None = None,
    ) -> None:
        if run_gen != self._run_gen or self._shutting_down:
            return
        self._check_running = False
        self._checking_lab = None
        self._checking_targets = None
        self._stop_spinner()
        bar = self.query_one("#check-progress-bar", ProgressBar)
        score = self.query_one("#check-score", Static)
        meta = fvlab.LAB_BY_ID[lab_id]

        invalidate_fp_cache(fvlab.ROOT / meta["dir"])
        end_fp = compute_lab_fingerprint(fvlab.ROOT, meta, force=True)
        if end_fp != start_fp:
            self.store.mark_dirty_if_changed(meta)
            note = "[提示] 运行期间源码已更新，状态保持待检。"
            self._active_run_logs.append(note)
            self._logs_by_lab[lab_id] = list(self._active_run_logs)
            if self.current_lab == lab_id:
                self._watch_fp = end_fp
                self.query_one("#check-log", RichLog).write(note)
            self._refresh_status_indicators()
            if self._watch_enabled and self.current_lab == lab_id:
                self._start_check(lab_id, switch_tab=False, only_targets=only_targets)
            return

        target_tags = [str(t).upper() for t, _r, _f in meta.get("targets", [])]
        active_tags = (
            [t.upper() for t in only_targets]
            if only_targets is not None
            else target_tags
        )
        if active_tags:
            total_cnt = len(target_tags)
            if (
                only_targets is None
                and rc == 0
                and not timed_out
                and not any(t in self._run_tasks for t in target_tags)
            ):
                passed_cnt = total_cnt
            else:
                passed_cnt = sum(1 for t in active_tags if self._run_tasks.get(t) == "passed")
        elif self._summary_override is not None:
            passed_cnt, total_cnt = self._summary_override
        else:
            total_cnt = 1
            passed_cnt = 1 if (rc == 0 and not timed_out) else 0

        only_set = {t.upper() for t in only_targets} if only_targets is not None else None
        self.store.record_check_result(
            meta,
            rc=rc,
            passed=passed_cnt,
            total=max(1, total_cnt),
            timed_out=timed_out,
            tasks=dict(self._run_tasks),
            fingerprint=end_fp,
            only_targets=only_set,
        )
        if self.current_lab == lab_id:
            self._watch_fp = end_fp
        saved_entry = self.store.data.get(lab_id, {})
        disp_passed = int(saved_entry.get("passed", passed_cnt))
        disp_total = max(1, int(saved_entry.get("total", total_cnt)))
        bar.update(total=disp_total, progress=disp_passed)
        if timed_out:
            score.update("超时")
        elif saved_entry.get("state") == "fail" and disp_passed >= disp_total:
            score.update("未过")
        else:
            score.update(f"{disp_passed}/{disp_total}")
        if self.current_lab != lab_id and self.query_one("#tabs", TabbedContent).active != "tab-check":
            self._rerender_check_log()
        self._refresh_status_indicators()

    def _check_worker(
        self,
        lab_id: str,
        run_gen: int,
        start_fp: str,
        only_targets: tuple[str, ...] | None = None,
    ) -> None:
        cmd = [sys.executable, str(fvlab.ROOT / "fvlab.py"), "check", lab_id]
        if only_targets:
            cmd.extend(["--only", ",".join(only_targets)])
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["FVLAB_TUI_WORKER"] = "1"
        env["NO_COLOR"] = "1"
        env["CARGO_TERM_COLOR"] = "never"
        env.pop("FORCE_COLOR", None)
        env.pop("CLICOLOR_FORCE", None)
        meta = fvlab.LAB_BY_ID[lab_id]
        wdt_sec = self.store.wdt_for(meta)
        timed_out_flag = threading.Event()
        timer: threading.Timer | None = None
        proc: subprocess.Popen[str] | None = None
        rc = 1
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=fvlab.ROOT,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                start_new_session=(os.name != "nt"),
                creationflags=no_win,
            )
            with self._proc_lock:
                if run_gen != self._run_gen or self._shutting_down:
                    kill_process_tree(proc)
                    return
                self._active_proc = proc

            def _on_wdt_timeout() -> None:
                timed_out_flag.set()
                if proc is not None:
                    kill_process_tree(proc)

            timer = threading.Timer(wdt_sec, _on_wdt_timeout)
            timer.daemon = True
            timer.start()

            assert proc.stdout is not None
            for raw_line in proc.stdout:
                if run_gen != self._run_gen or self._shutting_down:
                    break
                self._safe_call_from_thread(
                    self._append_log,
                    run_gen,
                    lab_id,
                    raw_line.rstrip("\r\n"),
                )
            rc = proc.wait()
            if timed_out_flag.is_set() and run_gen == self._run_gen:
                self._safe_call_from_thread(
                    self._append_log,
                    run_gen,
                    lab_id,
                    f"[WDT] 超时 {wdt_sec}s，已终止进程树。",
                )
        except Exception as exc:
            self._safe_call_from_thread(
                self._append_log,
                run_gen,
                lab_id,
                f"[ERROR] {type(exc).__name__}: {exc}",
            )
            rc = 2
        finally:
            if timer is not None:
                timer.cancel()
            with self._proc_lock:
                if self._active_proc is proc:
                    self._active_proc = None
        if run_gen == self._run_gen and not self._shutting_down:
            self._safe_call_from_thread(
                self._finish_check,
                lab_id,
                run_gen,
                start_fp,
                rc,
                timed_out_flag.is_set(),
                only_targets,
            )

    # --- Actions ---

    def action_goto_tab(self, tab_id: str) -> None:
        if len(self.screen_stack) > 1:
            return
        tabs = self.query_one("#tabs", TabbedContent)
        if self.focused is not None and tabs in self.focused.ancestors:
            self.set_focus(None)
        tabs.active = tab_id
        self._focus_tab_primary_scroll(tab_id)

    async def action_prev_lab(self) -> None:
        ids = [item["id"] for item in fvlab.LABS]
        idx = ids.index(self.current_lab)
        await self._load_lab(ids[(idx - 1) % len(ids)])
        self._sync_sidebar_selection()

    async def action_next_lab(self) -> None:
        ids = [item["id"] for item in fvlab.LABS]
        idx = ids.index(self.current_lab)
        await self._load_lab(ids[(idx + 1) % len(ids)])
        self._sync_sidebar_selection()

    def action_toggle_sidebar(self) -> None:
        if self._vp_width < NARROW_WIDTH:
            return
        self.sidebar_hidden = not self.sidebar_hidden
        self._apply_layout(self._vp_width, self._vp_height)

    def action_open_primary(self) -> None:
        active = self.query_one("#tabs", TabbedContent).active
        if active == "tab-hint" and self.current_hint_task:
            self._open_current_hint_target()
            return
        if active == "tab-example":
            cur_ex = self._current_example()
            if cur_ex is not None:
                self._open_in_vscode(cur_ex[1], 1)
                return
        if active == "tab-docs":
            doc_p = self._docs_subdoc or (fvlab.ROOT / self.current_doc_rel)
            if doc_p.is_file():
                self._open_in_vscode(doc_p, 1)
            return
        edit_files = self._lab_meta().get("edit_files", [])
        if not edit_files:
            return
        rel = edit_files[0]
        p = fvlab.ROOT / rel
        line = 1
        for _tag, t_rel, func_name in self._lab_meta().get("targets", []):
            if t_rel == rel:
                line = fvlab.find_def_line(p, func_name) or 1
                break
        self._open_in_vscode(p, line)

    def action_copy_context(self) -> None:
        active = self.query_one("#tabs", TabbedContent).active
        if active == "tab-check":
            lines = self._current_display_logs()
            if lines:
                self._copy_text("\n".join(lines), "日志")
            else:
                self.notify("当前暂无验收日志", severity="warning")
            return
        if active == "tab-example":
            cur_ex = self._current_example()
            if cur_ex is not None:
                self._copy_text(str(cur_ex[1]), "路径")
            return
        if active == "tab-hint":
            resolved = self._resolve_hint_target_file()
            if resolved is not None:
                self._copy_text(f"{resolved[0]}:{resolved[1]}", "路径与行号")
                return
        if active == "tab-docs":
            doc_p = self._docs_subdoc or (fvlab.ROOT / self.current_doc_rel)
            self._copy_text(str(doc_p), "文档路径")
            return
        edit_files = self._lab_meta().get("edit_files", [])
        if edit_files:
            joined = "\n".join(str(fvlab.ROOT / rel) for rel in edit_files)
            self._copy_text(joined, "路径")

    def action_toggle_watch(self) -> None:
        self._watch_enabled = not self._watch_enabled
        self.store.save_settings({"watch_enabled": self._watch_enabled})
        self._sync_watch_controls()
        if self._watch_enabled:
            self._watch_fp = compute_lab_fingerprint(fvlab.ROOT, self._lab_meta(), force=True)
        self._reschedule_watch_timer()

    def action_toggle_wrap(self) -> None:
        self._log_wrap = not self._log_wrap
        self.store.save_settings({"log_wrap": self._log_wrap})
        self._sync_wrap_controls()
        self._rerender_check_log()

    def action_stop_check(self) -> None:
        if self._check_running:
            self.abort_active_check(user_stopped=True)

    def action_open_help(self) -> None:
        self.push_screen(HelpModal())

    def action_open_settings(self) -> None:
        current = self.store.get_settings()
        self.push_screen(
            SettingsModal(current=current, lab_id=self.current_lab),
            callback=self._on_settings_closed,
        )

    async def _on_settings_closed(self, result: dict[str, Any] | None) -> None:
        if not result:
            return
        action = result.get("action")
        if action == "reset_current":
            if self._check_running and self._checking_lab == self.current_lab:
                self.abort_active_check(user_stopped=False)
            self.store.reset_lab(self.current_lab)
            self._logs_by_lab.pop(self.current_lab, None)
            self._rerender_check_log()
            self._refresh_status_indicators()
            return
        if action == "reset_all":
            if self._check_running:
                self.abort_active_check(user_stopped=False)
            self.store.reset_all_labs()
            self._logs_by_lab.clear()
            self._rerender_check_log()
            self._refresh_status_indicators()
            return
        if action == "save":
            new_cfg = self.store.save_settings(result["settings"])
            self._watch_enabled = bool(new_cfg["watch_enabled"])
            self._watch_interval = float(new_cfg["watch_interval_sec"])
            wrap_changed = self._log_wrap != bool(new_cfg["log_wrap"])
            self._log_wrap = bool(new_cfg["log_wrap"])
            theme_changed = self._syntax_theme != str(new_cfg["syntax_theme"])
            self._syntax_theme = str(new_cfg["syntax_theme"])
            self._code_open_target = str(new_cfg["code_open_target"])
            self._sync_watch_controls()
            self._sync_wrap_controls()
            self._reschedule_watch_timer()
            if wrap_changed:
                self._rerender_check_log()
            if theme_changed:
                self._render_example()
            self._refresh_status_indicators()

    def _start_check(
        self,
        lab_id: str,
        switch_tab: bool = True,
        only_targets: tuple[str, ...] | None = None,
    ) -> None:
        meta = fvlab.LAB_BY_ID[lab_id]
        if meta["status"] != "OPEN":
            self.notify("本阶段尚未解锁", severity="warning")
            return
        if switch_tab:
            self.action_goto_tab("tab-check")
        if self._check_running:
            if self._checking_lab == lab_id and self._checking_targets == only_targets:
                return
            self.abort_active_check(user_stopped=False)

        invalidate_fp_cache(fvlab.ROOT / meta["dir"])
        start_fp = compute_lab_fingerprint(fvlab.ROOT, meta, force=True)
        self._run_gen += 1
        run_gen = self._run_gen
        self._cancel_event.clear()
        self._check_running = True
        self._checking_lab = lab_id
        self._checking_targets = only_targets
        self._check_started_at = time.monotonic()
        self._spin_idx = 0
        self._stop_spinner()
        self._spin_timer = self.set_interval(0.12, self._tick_spinner)
        self._active_run_logs = []
        self._logs_by_lab[lab_id] = []
        self._run_tasks.clear()
        self._summary_override = None
        self.query_one("#check-progress-bar", ProgressBar).update(total=None)
        init_score = (
            f"{SPINNER_FRAMES[0]} {','.join(only_targets)} · 0s"
            if only_targets
            else f"{SPINNER_FRAMES[0]} 0s"
        )
        self.query_one("#check-score", Static).update(init_score)
        self.query_one("#check-log", RichLog).clear()
        wdt_sec = self.store.wdt_for(meta)
        only_arg = f" --only {','.join(only_targets)}" if only_targets else ""
        self._append_log(
            run_gen,
            lab_id,
            f"$ python fvlab.py check {lab_id}{only_arg}  (WDT={wdt_sec}s)",
        )
        self._refresh_status_indicators()
        threading.Thread(
            target=self._check_worker,
            args=(lab_id, run_gen, start_fp, only_targets),
            daemon=True,
        ).start()

    def action_run_check(self) -> None:
        self._start_check(self.current_lab, switch_tab=True)

    # --- Widget Events ---

    async def on_list_view_selected(self, event: ListView.Selected) -> None:
        item = event.item
        if isinstance(item, LabListItem):
            await self._load_lab(item.lab_id)

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id == "btn-prev-lab":
            await self.action_prev_lab()
        elif btn_id == "btn-next-lab":
            await self.action_next_lab()
        elif btn_id == "btn-run-check":
            if self._check_running:
                self.abort_active_check(user_stopped=True)
            else:
                self.action_run_check()
        elif btn_id in ("btn-quick-check", "state-pill"):
            self._start_check(self.current_lab, switch_tab=False)
        elif btn_id in ("btn-settings", "btn-wide-settings"):
            self.action_open_settings()
        elif btn_id == "btn-help":
            self.action_open_help()
        elif btn_id == "btn-hint-open":
            self._open_current_hint_target()
        elif btn_id == "btn-toggle-watch":
            self.action_toggle_watch()
        elif btn_id == "btn-toggle-wrap":
            self.action_toggle_wrap()
        elif btn_id == "btn-graduate":
            await self.action_next_lab()
        elif btn_id == "btn-copy-log":
            self.action_copy_context()
        elif btn_id == "btn-task-back":
            await self._restore_subdoc("task")
        elif btn_id == "btn-primer-back":
            await self._restore_subdoc("primer")
        elif btn_id == "btn-docs-back":
            await self._restore_subdoc("docs")
        elif btn_id == "btn-open-example":
            cur_ex = self._current_example()
            if cur_ex is not None:
                self._open_in_vscode(cur_ex[1], 1)
        elif btn_id == "btn-copy-example-path":
            cur_ex = self._current_example()
            if cur_ex is not None:
                self._copy_text(str(cur_ex[1]), "路径")
        elif btn_id in self._example_btn_ids:
            self._current_example_idx = self._example_btn_ids[btn_id]
            self._render_example()
        elif btn_id == "btn-hint-l1":
            self.current_hint_level = 1
            await self._render_hint()
        elif btn_id == "btn-hint-l2":
            self.current_hint_level = 2
            await self._render_hint()
        elif btn_id in self._hint_task_ids:
            self.current_hint_task = self._hint_task_ids[btn_id]
            self.current_hint_level = 1
            await self._render_hint()
        else:
            for doc_btn_id, _label, rel in OVERVIEW_DOCS:
                if btn_id == doc_btn_id:
                    await self._load_overview_doc(rel)
                    break


def run_tui(initial_lab: str | None = None) -> int:
    app = FvLabApp(initial_lab=initial_lab)
    try:
        result = app.run()
    finally:
        app._shutting_down = True
        app.abort_active_check(user_stopped=False)
    return 0 if result is None else int(result)
