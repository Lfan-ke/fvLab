"""Zero-dependency progressive lab runner, declarative 10-stage registry, and CLI entry point."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent

LABS: list[dict[str, Any]] = [
    {
        "num": 1,
        "id": "01-smt",
        "title": "SMT 位向量",
        "dir": "labs/01-smt",
        "tools": "Z3",
        "dimension": "SMT 位向量反证与等价求解",
        "status": "OPEN",
        "wdt": "default",
        "prev": "总览篇（docs/intro.md 与 docs/landscape.md）",
        "goal": (
            "不启动内核虚拟机，直接用 Z3 位向量捕获 64 位无符号加法回绕、"
            "常见边界全绿但中间值出错的区间暗桩，以及 signalfd 写错误码优先序差异；"
            "并在 labs/01-smt/mbt/ 对照查看源码级契约生成的 Why3 .mlw 中间式。"
        ),
        "mbt_note": (
            "对照目录位于 labs/01-smt/mbt/，可运行 moon check 与 moon test，"
            "并查看生成的 .mlw 验证条件文件。"
        ),
        "examples": [
            ("example.py", "labs/01-smt/example.py"),
            ("mbt/lib.mbt", "labs/01-smt/mbt/lib.mbt"),
        ],
        "edit_files": [
            "labs/01-smt/task_a.py",
            "labs/01-smt/task_b.py",
            "labs/01-smt/task_c.py",
        ],
        "readonly_files": [
            "labs/01-smt/example.py",
            "labs/01-smt/verify.py",
            "labs/01-smt/mbt/lib.mbt",
        ],
        "targets": [
            ("A1", "labs/01-smt/task_a.py", "task_a1_find_overflow"),
            ("A2", "labs/01-smt/task_a.py", "task_a2_prove_safe_check"),
            ("B", "labs/01-smt/task_b.py", "task_b_catch_middle_hole"),
            ("C1", "labs/01-smt/task_c.py", "task_c1_find_signalfd_priority_diff"),
            ("C2", "labs/01-smt/task_c.py", "task_c2_fix_and_prove_signalfd"),
        ],
        "hint_targets": {
            "mbt": ("labs/01-smt/mbt/lib.mbt", "safe_bounds_check"),
        },
    },
    {
        "num": 2,
        "id": "02-pbt",
        "title": "属性测试与 UB",
        "dir": "labs/02-pbt",
        "tools": "Proptest + Bolero + Miri",
        "dimension": "随机属性缩减、统一测试入口与 MIR 未定义行为检测",
        "status": "OPEN",
        "wdt": "heavy",
        "prev": "01-smt（复杂解析器与 unsafe 指针难以靠手工逐行翻译成 Z3 公式）",
        "goal": (
            "用 Proptest 自动生成结构化输入并缩减最小反例，用 Bolero 编写可跨引擎复用的"
            "统一性质测试入口，并用 Miri 揪出原生测试静默放过的未对齐读取与借用栈违例。"
        ),
        "mbt_note": "本阶段聚焦纯 Rust 属性测试与 unsafe 内存模型。",
        "examples": [
            ("example.rs", "labs/02-pbt/src/example.rs"),
        ],
        "edit_files": [
            "labs/02-pbt/src/task_a.rs",
            "labs/02-pbt/src/task_b.rs",
            "labs/02-pbt/src/task_c.rs",
        ],
        "readonly_files": [
            "labs/02-pbt/src/example.rs",
            "labs/02-pbt/tests/verify.rs",
        ],
        "targets": [
            ("A1", "labs/02-pbt/src/task_a.rs", "decode_frame"),
            ("A2", "labs/02-pbt/src/task_a.rs", "prop_frame_roundtrip"),
            ("B1", "labs/02-pbt/src/task_b.rs", "align_range"),
            ("B2", "labs/02-pbt/src/task_b.rs", "bolero_align_range_invariants"),
            ("C1", "labs/02-pbt/src/task_c.rs", "read_u32_unaligned"),
            ("C2", "labs/02-pbt/src/task_c.rs", "swap_adjacent_in_slice"),
        ],
        "test_map": {
            "verify_a1_decode_frame": "A1",
            "prop_frame_roundtrip": "A2",
            "verify_b1_align_range": "B1",
            "bolero_align_range_invariants": "B2",
            "verify_c1_read_u32_unaligned": "!C1",
            "verify_c2_swap_adjacent_in_slice": "!C2",
        },
    },
    {
        "num": 3,
        "id": "03-bmc",
        "title": "有界模型检验",
        "dir": "labs/03-bmc",
        "tools": "Kani + CBMC",
        "dimension": "C 与 Rust 源码级位精确有界模型检验",
        "status": "LOCKED",
        "wdt": "heavy",
        "prev": "02-pbt（随机采样即便跑上万次，仍会漏掉特定步数或魔数触发的深层分支）",
        "goal": (
            "直接把 C 与 Rust 版 pipe 环形缓冲源码送入 CBMC 与 Kani 展开求解，"
            "观察自动反例生成，以及展开深度上界 k 过小时出现的漏检假绿边界。"
        ),
        "mbt_note": "对比有界循环展开与契约式无界归纳的适用边界。",
    },
    {
        "num": 4,
        "id": "04-conc",
        "title": "并发与历史检验",
        "dir": "labs/04-conc",
        "tools": "Loom + Elle",
        "dimension": "白盒原子内存序交错与黑盒并发历史违例检测",
        "status": "LOCKED",
        "wdt": "heavy",
        "prev": "03-bmc（单线程有界模型检验无法覆盖弱内存序重排与黑盒并发历史）",
        "goal": (
            "白盒侧用 Loom 穷举无锁原语在 C11 Acquire/Release/Relaxed 下的合法交错；"
            "黑盒侧用 Elle 仅凭外部记录的并发读写调用历史反推出隔离性依赖环。"
        ),
        "mbt_note": "聚焦并发可观测语义与内存序交错。",
    },
    {
        "num": 5,
        "id": "05-dst",
        "title": "确定性故障仿真",
        "dir": "labs/05-dst",
        "tools": "MadSim",
        "dimension": "确定性离散事件仿真与异步故障注入",
        "status": "LOCKED",
        "wdt": "heavy",
        "prev": "04-conc（真实异步网络、定时器与操作系统调度具有强非确定性）",
        "goal": (
            "用 MadSim 接管异步调度、虚拟时钟与网络通道，把丢包、乱序、分区与重启"
            "收束到单个整数种子之下，让偶发异步故障每次运行百分百原样重放。"
        ),
        "mbt_note": "以确定性系统仿真补齐形式化证明之外的工程复现手段。",
    },
    {
        "num": 6,
        "id": "06-model",
        "title": "协议状态机检验",
        "dir": "labs/06-model",
        "tools": "TLA+ + Apalache + Quint + Stateright",
        "dimension": "抽象并发协议与同构 Rust 状态机模型检验",
        "status": "LOCKED",
        "wdt": "heavy",
        "prev": "05-dst（有限仿真种子不能从协议层面排除死锁、活锁与唤醒丢失）",
        "goal": (
            "用 Quint 与 TLA+ 建模双线程阻塞唤醒和锁序协议，对比 TLC 显式枚举与 "
            "Apalache 符号模型检验，再用 Stateright 在 Rust 中直接验证状态机与线性化。"
        ),
        "mbt_note": "对比高层状态机不变量与源码级函数契约的表达粒度。",
    },
    {
        "num": 7,
        "id": "07-mbt",
        "title": "契约与中间式",
        "dir": "labs/07-mbt",
        "tools": "MoonBit",
        "dimension": "源码内嵌契约、Why3 .mlw 验证条件与证明擦除边界",
        "status": "LOCKED",
        "wdt": "heavy",
        "prev": "06-model（独立状态机模型容易与真实编译的业务代码发生漂移）",
        "goal": (
            "在 Linux（或 Windows WSL）环境中打通 Why3 + Z3 完整运行 moon prove，编写 where 契约"
            "与 .mbtp 逻辑规约，精读生成的 .mlw 验证条件并对照擦除契约后的编译产物。"
        ),
        "mbt_note": "本阶段深入拆解源码契约前端到 Why3 的完整降级路径。",
    },
    {
        "num": 8,
        "id": "08-verus",
        "title": "Verus 无界验证",
        "dir": "labs/08-verus",
        "tools": "Verus",
        "dimension": "无界霍尔逻辑、循环不变量、Ghost 状态与帧条件",
        "status": "LOCKED",
        "wdt": "heavy",
        "prev": "07-mbt（将演绎契约与幽灵状态体系带入系统主力语言 Rust）",
        "goal": (
            "不设展开深度上界，用 requires、ensures、invariant、decreases 与 Ghost 序列"
            "证明 Rust 无界二分查找与环形缓冲，并用帧条件锁死未修改状态防跨步污染。"
        ),
        "mbt_note": "与阶段 7 的契约擦除架构同构，聚焦所有权与 Ghost 状态协同。",
    },
    {
        "num": 9,
        "id": "09-lean",
        "title": "依赖类型编译器",
        "dir": "labs/09-lean",
        "tools": "Lean 4",
        "dimension": "Curry-Howard 同构、依赖类型与迷你语义保持编译器",
        "status": "LOCKED",
        "wdt": "heavy",
        "prev": "08-verus（源码级证明在编译期被擦除，尚未证明编译器优化自身不改语义）",
        "goal": (
            "脱离自动 SMT 黑盒，用依赖类型构造长度索引向量 Vec α n，并编写一个带常量折叠"
            "优化的迷你表达式编译器，手写结构归纳证明优化前后求值语义严格一致。"
        ),
        "mbt_note": "直接为阶段 10 阅读 Rattle 的依赖类型证明核铺平理论阶梯。",
    },
    {
        "num": 10,
        "id": "10-rattle",
        "title": "Rattle 源码审计",
        "dir": "labs/10-rattle",
        "tools": "anthropics/rattle",
        "dimension": "MIR 形式语义、AnTT 证明核、自验证 O3 后端与 x86-model",
        "status": "LOCKED",
        "wdt": "heavy",
        "prev": "09-lean（将语义保持编译从教学玩具推进到真实 x86-64 ELF 机器码工具链）",
        "goal": (
            "编译 Vec::at 与 #[total] 契约并反汇编核验边界检查消除；逐层审计表层前端、"
            "MIR 操作语义、AnTT 立方类型论内核、自验证 O3 后端与 zlib 手写 asm fn 的真实 TCB。"
        ),
        "mbt_note": "闭合从阶段 1 埋下的“图纸审核与按图施工”编译信任链主线。",
    },
]

LAB_BY_ID = {item["id"]: item for item in LABS}

HINTS: dict[str, dict[str, tuple[str, str]]] = {
    "01-smt": {
        "a1": (
            "声明 3 个 64 位位向量变量（`offset`、`length`、`buf_size`），对比 64 位模回绕加法 "
            "`offset + length` 与通过 `ZeroExt(1, ...)` 零扩展后的 65 位真实数学和。",
            "`BitVec` 默认的 `<=` 是**有符号**比较，这里必须全程使用无符号谓词：\n\n"
            "- 前提约束：`ULE(offset, buf_size)`、`ULE(length, buf_size)`\n"
            "- 错误检查误放行：`ULE(offset + length, buf_size)`\n"
            "- 65 位真实和越界：`UGT(ZeroExt(1, offset) + ZeroExt(1, length), ZeroExt(1, buf_size))`\n\n"
            "断言 `solver.check() == sat` 后，用 `model[var].as_long()` 取出 Python `int`。",
        ),
        "a2": (
            "把 `offset + length <= buf_size` 改写成完全不做加法、因而绝不会按 2⁶⁴ 回绕的减法比较式，"
            "再用反证法验证它与 65 位真实条件不等是否 `unsat`。",
            "在 `task_a2_prove_safe_check(offset, length, buf_size)` 中：\n\n"
            "- 构造 `safe_expr = And(ULE(length, buf_size), ULE(offset, buf_size - length))`\n"
            "- 构造 65 位真值 `math_spec = ULE(ZeroExt(1, offset) + ZeroExt(1, length), ZeroExt(1, buf_size))`\n"
            "- 向 `Solver()` 加入反证约束 `safe_expr != math_spec`，返回 `(safe_expr, str(solver.check()))`。",
        ),
        "b": (
            "只需声明 1 个 64 位位向量 `c = BitVec('count', 64)`，直接询问 `Z3` 什么时候 "
            "`ref_check(c)` 与 `buggy_check(c)` 的返回值不同。",
            "向 `Solver()` 添加 `ref_check(c) != buggy_check(c)`，确认 `solver.check() == sat`，"
            "然后直接返回 `solver.model()[c].as_long()`。",
        ),
        "c1": (
            "声明 `Bool('fd_ok')`、`Bool('ptr_ok')` 与 `BitVec('count', 64)`，直接求解 "
            "`linux_signalfd_write != target_signalfd_write` 的分叉输入。",
            "当 `solver.check() == sat` 得到 `m = solver.model()` 后：\n\n"
            "- 布尔变量不要写 `bool(fd_ok)`（会抛 `Z3Exception`），统一用 "
            "`is_true(m.evaluate(fd_ok, model_completion=True))`\n"
            "- 长度变量用 `m.evaluate(count, model_completion=True).as_long()`。",
        ),
        "c2": (
            "Linux 对 `signalfd` 执行 `write` 时，只要 `fd` 合法，在读取用户缓冲区指针之前就会因为该文件描述符"
            "不支持写操作而直接返回 `-EINVAL`。",
            "在 `task_c2_fix_and_prove_signalfd(fd_ok, ptr_ok, count)` 中：\n\n"
            "- 令 `fixed_expr = If(Not(fd_ok), BitVecVal(-EBADF, 64), BitVecVal(-EINVAL, 64))`\n"
            "- 向 `Solver()` 加入 `fixed_expr != linux_signalfd_write(fd_ok, ptr_ok, count)`\n"
            "- 确认 `check()` 为 `unsat`，返回 `(fixed_expr, str(verdict))`。",
        ),
        "mbt": (
            "打开 `labs/01-smt/mbt/lib.mbt`，把其中的 `where { proof_require, proof_ensure }` "
            "函数契约与你在 `task_a.py` 写的 `safe_expr` 逐行对照。",
            "在 `labs/01-smt/mbt/` 下运行 `moon check` 与 `moon test`；设置 `Z3PATH` 指向 "
            "`labs/01-smt/.venv/bin/z3`（Windows 为 `z3.exe`）后执行 `moon prove -v`，即可查看 `_build/verif/*.mlw`。",
        ),
    },
    "02-pbt": {
        "a1": (
            "`encode_frame` 把负载长度按小端 `u16` 存放在 `raw[1]` 与 `raw[2]` 两个字节里，"
            "同时解码器必须要求总字节数精确等于 `3 + len`（多出或缺少字节都不合法）。",
            "在 `decode_frame(raw)` 中：\n\n"
            "- 用 `let len = u16::from_le_bytes([raw[1], raw[2]]) as usize;` 读取完整 16 位长度\n"
            "- 当 `raw.len() != 3 + len` 时统一返回 `Err(FrameErr::LengthMismatch)`\n"
            "- 最后返回 `Ok((tag, raw[3..].to_vec()))`。",
        ),
        "a2": (
            "在 `prop_frame_roundtrip` 中先调用 `encode_frame(tag, &payload)`，依次验证正常往返一致、"
            "尾部追加 1 字节报错、以及非空负载截断 1 字节报错这 3 条性质。",
            "先把形参 `_tag`、`_payload` 改为 `tag`、`payload`：\n\n"
            "- 正常往返：`let enc = encode_frame(tag, &payload); prop_assert_eq!(decode_frame(&enc), Ok((tag, payload.clone())));`\n"
            "- 尾部多余字节：克隆 `enc` 后 `push(0xff)`，用 `prop_assert_eq!` 断言返回 `Err(FrameErr::LengthMismatch)`\n"
            "- 截断末尾字节：当 `!payload.is_empty()` 时克隆 `enc` 后 `pop()`，同样断言返回 `Err(FrameErr::LengthMismatch)`。",
        ),
        "b1": (
            "先拦截非 2 的幂（`!page_size.is_power_of_two()`）与空区间（`len == 0`），"
            "再把所有 `wrapping_add` 替换为 `checked_add` + `?`，防止 `u64::MAX` 附近回绕。",
            "在 `align_range(addr, len, page_size)` 中：\n\n"
            "- 若 `!page_size.is_power_of_two() || len == 0` 返回 `None`\n"
            "- `let mask = page_size - 1;`、`let start = addr & !mask;`\n"
            "- `let end = addr.checked_add(len)?.checked_add(mask)? & !mask;`\n"
            "- 返回 `Some((start, end))`。",
        ),
        "b2": (
            "调用 `bolero::check!().with_type::<AlignInput>().for_each(|inp| { ... })`，"
            "用 `let page_size = 1u64 << (inp.shift % 16);` 构造合法页大小并逐条断言对齐不变量。",
            "在闭包中匹配 `let res = align_range(inp.addr, inp.len, page_size);`：\n\n"
            "- 若 `inp.len == 0`，断言 `assert!(res.is_none());`\n"
            "- 若返回 `Some((start, end))`，依次断言 `start % page_size == 0`、`end % page_size == 0`、"
            "`start <= inp.addr`、`end > start` 以及 `end - inp.addr >= inp.len`。",
        ),
        "c1": (
            "建议先不改代码跑一次 `python fvlab.py check 02-pbt`，亲眼看看 `Miri` 报出的未对齐指针解引用诊断信息。",
            "保留 `offset.checked_add(4)?` 越界检查，将未对齐强转解引用改为：\n\n"
            "- 安全写法：`let arr: [u8; 4] = bytes[offset..end].try_into().ok()?; Some(u32::from_le_bytes(arr))`\n"
            "- 或显式未对齐原语：`Some(unsafe { bytes.as_ptr().add(offset).cast::<u32>().read_unaligned().to_le() })`。",
        ),
        "c2": (
            "在 Rust Stacked Borrows 规则下，绝不能从同一个 `&mut [u64]` 派生出两个存活期交叠的 `&mut` 引用。",
            "保留 `let Some(next) = idx.checked_add(1)` 与 `next < slice.len()` 边界检查后，"
            "删掉整段 `unsafe` 块，直接调用标准库安全方法 `slice.swap(idx, next);` 并返回 `true`。",
        ),
    },
}

# Verified 0-Token.Error Pygments lexer mapping across all 10 stages
LEXER_BY_EXT_OR_LANG: dict[str, str] = {
    ".py": "python",
    "python": "python",
    ".rs": "rust",
    "rust": "rust",
    "verus": "rust",
    ".mbt": "rust",
    ".mbtp": "rust",
    ".mbti": "rust",
    "mbt": "rust",
    "moonbit": "rust",
    ".rtl": "rust",
    "rtl": "rust",
    "rattle": "rust",
    ".mlw": "ocaml",
    "mlw": "ocaml",
    "why3": "ocaml",
    "whyml": "ocaml",
    ".tla": "isabelle",
    "tla": "isabelle",
    "tlaplus": "isabelle",
    ".qnt": "rust",
    "qnt": "rust",
    "quint": "rust",
    ".lean": "lean4",
    "lean": "lean4",
    "lean4": "lean4",
    ".c": "c",
    ".h": "c",
    "c": "c",
    ".clj": "clojure",
    ".edn": "clojure",
    "clj": "clojure",
    "edn": "clojure",
    "elle": "clojure",
}

_SUPERSCRIPTS = str.maketrans("0123456789+-n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ")
_SUBSCRIPTS = str.maketrans("0123456789+-ijkn", "₀₁₂₃₄₅₆₇₈₉₊₋ᵢⱼₖₙ")
_RE_B64_DEF = re.compile(r"^\[([^\]]+)\]:\s*data:image/[^\n]*$", re.MULTILINE)
_RE_INLINE_DATA_IMG = re.compile(r"!\[[^\]]*\]\(data:image/[^)]*\)")
_RE_FENCE_BLOCK = re.compile(r"(^```[^\n]*\n.*?\n```[ \t]*$)", re.MULTILINE | re.DOTALL)
_RE_FENCE_HEAD = re.compile(r"^```([A-Za-z0-9_+-]+)(.*)$")
_RE_INLINE_CODE = re.compile(r"(`+[^`]*?`+)")
_RE_POW_ONLY_TEX = re.compile(r"\$(\d+)\^\{?([0-9+-n]+)\}?\$")
_RE_DISPLAY_TEX = re.compile(r"\$\$([^$]+?)\$\$")
_RE_INLINE_TEX = re.compile(r"\$([^$\n]+?)\$")
_RE_ANSI_CSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_RE_TASK_VERDICT = re.compile(r"^\[(PASS|FAIL|TODO)\]\s+([A-Za-z][A-Za-z0-9_-]*)\b")
_RE_RUST_LINE = re.compile(r"^test\s+([A-Za-z0-9_:]+)\s+\.\.\.\s+(ok|FAILED|error:)")

_TEX_SYMBOL_MAP: tuple[tuple[str, str], ...] = (
    (r"\forall", "∀"),
    (r"\exists", "∃"),
    (r"\neg", "¬"),
    (r"\lnot", "¬"),
    (r"\land", "∧"),
    (r"\lor", "∨"),
    (r"\implies", "⇒"),
    (r"\iff", "⇔"),
    (r"\rightarrow", "→"),
    (r"\to", "→"),
    (r"\mapsto", "↦"),
    (r"\le", "≤"),
    (r"\leq", "≤"),
    (r"\ge", "≥"),
    (r"\geq", "≥"),
    (r"\ne", "≠"),
    (r"\neq", "≠"),
    (r"\in", "∈"),
    (r"\notin", "∉"),
    (r"\subseteq", "⊆"),
    (r"\subset", "⊂"),
    (r"\cup", "∪"),
    (r"\cap", "∩"),
    (r"\times", "×"),
    (r"\Delta", "Δ"),
    (r"\alpha", "α"),
    (r"\beta", "β"),
    (r"\Box", "□"),
    (r"\Diamond", "◇"),
    (r"\{", "{"),
    (r"\}", "}"),
    (r"\;", " "),
    (r"\,", " "),
    (r"\quad", "  "),
)


def strip_ansi(text: str) -> str:
    return _RE_ANSI_CSI.sub("", text)


def _convert_tex_expr(expr: str) -> str:
    s = expr.strip()
    for src, dst in _TEX_SYMBOL_MAP:
        s = s.replace(src, dst)
    s = re.sub(
        r"\^\{([0-9+-n]+)\}",
        lambda m: m.group(1).translate(_SUPERSCRIPTS),
        s,
    )
    s = re.sub(
        r"_\{([0-9+-ijkn]+)\}",
        lambda m: m.group(1).translate(_SUBSCRIPTS),
        s,
    )
    s = re.sub(r"\s+", " ", s).strip()
    return f"`{s}`"


def _clean_noncode_tex(chunk: str) -> str:
    out = _RE_POW_ONLY_TEX.sub(
        lambda m: f"{m.group(1)}{m.group(2).translate(_SUPERSCRIPTS)}",
        chunk,
    )
    out = _RE_DISPLAY_TEX.sub(lambda m: _convert_tex_expr(m.group(1)), out)
    out = _RE_INLINE_TEX.sub(lambda m: _convert_tex_expr(m.group(1)), out)
    return out


def format_md_for_terminal(text: str, *, rewrite_fences: bool = False) -> str:
    """Sanitize base64 images, custom code-fence tags, and TeX formulas without touching code."""
    stripped_refs = {m.group(1).strip().lower() for m in _RE_B64_DEF.finditer(text)}
    out = _RE_B64_DEF.sub("", text)
    if stripped_refs:
        out = re.sub(
            r"!\[[^\]]*\]\[([^\]]+)\]\s*",
            lambda m: "" if m.group(1).strip().lower() in stripped_refs else m.group(0),
            out,
        )
    out = _RE_INLINE_DATA_IMG.sub("", out)

    parts = _RE_FENCE_BLOCK.split(out)
    rebuilt: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            if rewrite_fences:
                lines = part.splitlines()
                if lines:
                    m_head = _RE_FENCE_HEAD.match(lines[0])
                    if m_head:
                        raw_lang = m_head.group(1).lower()
                        mapped = LEXER_BY_EXT_OR_LANG.get(raw_lang)
                        if mapped and mapped != raw_lang:
                            lines[0] = f"```{mapped}{m_head.group(2)}"
                            part = "\n".join(lines)
            rebuilt.append(part)
        else:
            inline_parts = _RE_INLINE_CODE.split(part)
            for jdx, seg in enumerate(inline_parts):
                if jdx % 2 == 0 and "$" in seg:
                    inline_parts[jdx] = _clean_noncode_tex(seg)
            rebuilt.append("".join(inline_parts))
    return "".join(rebuilt).rstrip() + "\n"


def resolve_syntax_lexer(path_or_lang: Path | str) -> str:
    """Resolve a 0-error Pygments lexer name across all 10 stage languages."""
    if isinstance(path_or_lang, Path):
        ext = path_or_lang.suffix.lower()
        if ext in LEXER_BY_EXT_OR_LANG:
            return LEXER_BY_EXT_OR_LANG[ext]
        return "text"
    key = path_or_lang.strip().lower()
    if key in LEXER_BY_EXT_OR_LANG:
        return LEXER_BY_EXT_OR_LANG[key]
    if f".{key}" in LEXER_BY_EXT_OR_LANG:
        return LEXER_BY_EXT_OR_LANG[f".{key}"]
    return key or "text"


def resolve_examples(meta: dict[str, Any]) -> list[tuple[str, Path, str]]:
    """Return [(label, abs_path, lexer), ...] declaratively or by auto-discovery."""
    results: list[tuple[str, Path, str]] = []
    seen: set[Path] = set()
    raw_list = meta.get("examples", [])
    for item in raw_list:
        if isinstance(item, (tuple, list)) and len(item) >= 2:
            label, rel = str(item[0]), str(item[1])
            explicit_lang = str(item[2]) if len(item) >= 3 else None
        else:
            rel = str(item)
            label = Path(rel).name
            explicit_lang = None
        p = (ROOT / rel).resolve()
        if p.is_file() and p not in seen:
            seen.add(p)
            lexer = resolve_syntax_lexer(explicit_lang) if explicit_lang else resolve_syntax_lexer(p)
            results.append((label, p, lexer))

    if not results:
        lab_dir = ROOT / meta["dir"]
        if lab_dir.is_dir():
            for cand in sorted(lab_dir.rglob("example.*")):
                if cand.is_file() and cand.resolve() not in seen:
                    p = cand.resolve()
                    seen.add(p)
                    rel_lbl = p.relative_to(lab_dir).as_posix()
                    results.append((rel_lbl, p, resolve_syntax_lexer(p)))
    return results


def find_def_line(path: Path, symbol: str | int) -> int | None:
    """Locate function/type/theorem/operator definition line across all 10 stage languages."""
    if isinstance(symbol, int) and not isinstance(symbol, bool):
        return max(1, symbol)
    if not path.is_file():
        return None
    sym = re.escape(str(symbol))
    patterns = (
        re.compile(rf"^\s*(?:async\s+)?def\s+{sym}\s*\("),
        re.compile(
            rf"^\s*(?:pub(?:\([^)]*\))?\s+)?"
            rf"(?:(?:open|closed|uninterp|broadcast|spec|proof|exec|const|async|unsafe|extern(?:\s+\"[^\"]*\")?|asm)\s+)*"
            rf"(?:fn|struct|enum|trait|type)\s+{sym}\b"
        ),
        re.compile(
            rf"^\s*(?:private\s+|noncomputable\s+|partial\s+|unsafe\s+)*"
            rf"(?:def|theorem|lemma|inductive|structure|abbrev|axiom|opaque)\s+{sym}\b"
        ),
        re.compile(
            rf"^\s*(?:let(?:\s+rec|\s+ghost)?|predicate|function|goal|lemma|axiom|val)\s+{sym}\b"
        ),
        re.compile(rf"^\s*(?:pure\s+|temporal\s+)?(?:def|action|val|var)\s+{sym}\b"),
        re.compile(rf"^\s*{sym}\s*(?:\([^)]*\))?\s*=="),
        re.compile(rf"^\s*(?:static\s+|inline\s+)*[A-Za-z_][A-Za-z0-9_\s\*]*\b{sym}\s*\("),
        re.compile(rf"^\s*\(def[A-Za-z-]*\s+{sym}\b"),
        re.compile(rf"^\s*test\s+\"{sym}\""),
    )
    fallback_word = re.compile(rf"\b{sym}\b")
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    fallback_line: int | None = None
    for lineno, line in enumerate(lines, start=1):
        if any(pat.match(line) for pat in patterns):
            return lineno
        if fallback_line is None and fallback_word.search(line):
            fallback_line = lineno
    return fallback_line


_find_def_line = find_def_line


def _find_uv() -> str | None:
    return shutil.which("uv")


def _find_moon() -> str | None:
    return shutil.which("moon")


def _cell_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("F", "W") else 1 for ch in text)


def _pad_cjk(text: str, width: int) -> str:
    pad = max(0, width - _cell_width(text))
    return text + (" " * pad)


def cmd_list(_args: argparse.Namespace) -> int:
    from tui.state import STATE_META, StateStore

    store = StateStore(ROOT)
    print("fvLab - 10 阶段形式化验证与高保证测试实验进度")
    print("=" * 92)
    for item in LABS:
        st = store.effective_state(item)
        label = STATE_META[st]["label"]
        score = store.score_text(item["id"])
        badge = f"{label} {score}".strip() if st in ("fail", "passed", "archived") else label
        b_col = _pad_cjk(badge, 12)
        id_col = _pad_cjk(item["id"], 10)
        t_col = _pad_cjk(item["title"], 15)
        tool_col = _pad_cjk(item["tools"], 36)
        print(f"[{b_col}] {id_col} | {t_col} | {tool_col} | {item['dimension']}")
    print("-" * 92)
    print(
        "交互界面: uv run fvlab  |  导读: python fvlab.py primer 01-smt  "
        "|  题目: python fvlab.py task 01-smt  |  验收: python fvlab.py check 01-smt"
    )
    return 0


def cmd_intro(args: argparse.Namespace) -> int:
    item = LAB_BY_ID.get(args.lab)
    if not item:
        print(f"未知阶段 '{args.lab}'，请运行 `python fvlab.py list` 查看有效编号。")
        return 2
    status_zh = "已开放" if item["status"] == "OPEN" else "未解锁"
    note = item.get("note") or item.get("mbt_note") or ""
    print(f"阶段 {item['num']} - {item['title']} ({item['id']}) [{status_zh}]")
    print(f"  核心工具 : {item['tools']}")
    print(f"  验证主题 : {item['dimension']}")
    print(f"  前序衔接 : {item['prev']}")
    print(f"  阶段目标 : {item['goal']}")
    if note:
        print(f"  补充说明 : {note}")
    primer = ROOT / item["dir"] / "primer.md"
    if primer.exists():
        print(f"  导读文件 : {primer}")
    guide = ROOT / item["dir"] / "guide.md"
    if guide.exists():
        print(f"  题目文件 : {guide}")
    for rel in item.get("edit_files", []):
        print(f"  作答源码 : {ROOT / rel}")
    print(f"  下一步   : python fvlab.py task {item['id']}")
    return 0


def cmd_primer(args: argparse.Namespace) -> int:
    lab_id = args.lab or "01-smt"
    item = LAB_BY_ID.get(lab_id)
    if not item:
        print(f"未知阶段 '{lab_id}'，请运行 `python fvlab.py list` 查看有效编号。")
        return 2
    primer = ROOT / item["dir"] / "primer.md"
    if not primer.exists():
        print(f"阶段 '{lab_id}' 尚未解锁生成导读（预期路径：{primer}）。")
        return 2
    text = primer.read_text(encoding="utf-8", errors="replace")
    if args.full:
        print(format_md_for_terminal(text), end="")
        print("-" * 78)
        for rel in item.get("edit_files", []):
            print(f"作答源码 : {ROOT / rel}")
        print(f"下一步   : python fvlab.py task {lab_id}")
        return 0
    print(f"导读大纲 ({lab_id}): {primer}")
    print("-" * 78)
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence and line.startswith("#"):
            print(line)
    print("-" * 78)
    for rel in item.get("edit_files", []):
        print(f"作答源码 : {ROOT / rel}")
    print(f"查看全文 : python fvlab.py primer {lab_id} --full")
    print(f"下一步   : python fvlab.py task {lab_id}")
    return 0


def cmd_task(args: argparse.Namespace) -> int:
    lab_id = args.lab or "01-smt"
    item = LAB_BY_ID.get(lab_id)
    if not item:
        print(f"未知阶段 '{lab_id}'，请运行 `python fvlab.py list` 查看有效编号。")
        return 2
    guide = ROOT / item["dir"] / "guide.md"
    if not guide.exists():
        print(f"阶段 '{lab_id}' 尚未解锁生成题目（预期路径：{guide}）。")
        return 2

    status_zh = "已开放" if item["status"] == "OPEN" else "未解锁"
    print(f"题目单 - {lab_id} · {item['title']} [{status_zh}]")
    print("=" * 78)
    edit_files = item.get("edit_files", [])
    if edit_files:
        for rel in edit_files:
            print(f"作答文件 : {ROOT / rel}")
    targets = item.get("targets", [])
    if targets:
        print("目标函数 :")
        for label, rel, func_name in targets:
            lineno = find_def_line(ROOT / rel, func_name)
            loc = f"{rel}:{lineno}" if lineno is not None else rel
            print(f"  {label:<3} {func_name:<38} -> {loc}")
    readonly_files = item.get("readonly_files", [])
    if readonly_files:
        print("只读文件（请勿修改）:")
        for rel in readonly_files:
            print(f"  {ROOT / rel}")
    print("=" * 78)
    raw_guide = guide.read_text(encoding="utf-8", errors="replace")
    print(format_md_for_terminal(raw_guide), end="")
    print("-" * 78)
    print(f"运行验收 : python fvlab.py check {lab_id}")
    return 0


def _stream_run(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    on_line: Callable[[str], None] | None = None,
) -> int:
    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.stdout is not None
    for raw in proc.stdout:
        sys.stdout.write(raw)
        sys.stdout.flush()
        if on_line is not None:
            on_line(strip_ansi(raw.rstrip("\r\n")))
    return proc.wait()


def _merge_lattice(store_map: dict[str, str], tag: str, status: str) -> None:
    key = tag.upper()
    prev = store_map.get(key)
    if status == "fail":
        store_map[key] = "fail"
    elif status == "passed" and prev != "fail":
        store_map[key] = "passed"
    elif status == "todo" and prev not in ("fail", "passed"):
        store_map[key] = "todo"


def _check_01_smt() -> tuple[int, dict[str, str]]:
    lab_dir = ROOT / "labs" / "01-smt"
    uv = _find_uv()
    if not uv:
        print("错误: 未在 PATH 中找到 `uv`。")
        return 2, {}

    clean_env = os.environ.copy()
    clean_env.pop("VIRTUAL_ENV", None)
    tasks: dict[str, str] = {}

    def _on_z3_line(line: str) -> None:
        m = _RE_TASK_VERDICT.match(line)
        if m:
            verdict, tag = m.group(1), m.group(2)
            _merge_lattice(
                tasks,
                tag,
                "passed" if verdict == "PASS" else ("todo" if verdict == "TODO" else "fail"),
            )

    print("=== [1/2] Python Z3 验收 (labs/01-smt/verify.py) ===", flush=True)
    z3_rc = _stream_run(
        [uv, "run", "--project", str(lab_dir), "python", "verify.py"],
        cwd=lab_dir,
        env=clean_env,
        on_line=_on_z3_line,
    )

    mbt_dir = lab_dir / "mbt"
    mbt_rc = 0
    if mbt_dir.exists():
        print("\n=== [2/2] MoonBit 契约对照检查 (labs/01-smt/mbt) ===", flush=True)
        moon = _find_moon()
        if not moon:
            print("[SKIP] 未在 PATH 中找到 `moon`，跳过契约编译检查。", flush=True)
        else:
            chk_rc = _stream_run([moon, "check"], cwd=mbt_dir)
            tst_rc = _stream_run([moon, "test"], cwd=mbt_dir)
            mbt_rc = 0 if (chk_rc == 0 and tst_rc == 0) else 1
            if mbt_rc == 0:
                print("[PASS] MBT MoonBit 契约编译与单测通过", flush=True)
            else:
                print("[FAIL] MBT MoonBit 契约编译或单测未通过", flush=True)

    rc = 0 if (z3_rc == 0 and mbt_rc == 0) else 1
    return rc, tasks


def _has_native_miri(cargo: str) -> bool:
    try:
        proc = subprocess.run(
            [cargo, "+nightly", "miri", "--version"],
            capture_output=True,
            timeout=15,
        )
        return proc.returncode == 0
    except Exception:
        return False


def _detect_preferred_wsl_distro(wsl: str) -> str | None:
    try:
        proc = subprocess.run([wsl, "-l", "-q"], capture_output=True, timeout=20)
        if proc.returncode != 0:
            return None
        raw = proc.stdout
        txt = (
            raw.decode("utf-16-le", errors="ignore")
            if b"\x00" in raw
            else raw.decode("utf-8", errors="ignore")
        )
        skip_prefixes = ("docker-desktop", "rancher-desktop", "podman-machine")
        distros = [
            ln.strip().lstrip("\ufeff")
            for ln in txt.splitlines()
            if ln.strip()
            and not ln.strip().lstrip("\ufeff").lower().startswith(skip_prefixes)
        ]
        if not distros:
            return None
        for preferred in ("Ubuntu-26.04", "Ubuntu-24.04", "Ubuntu"):
            if preferred in distros:
                return preferred
        for d in distros:
            if d.lower().startswith("ubuntu"):
                return d
        return distros[0]
    except Exception:
        return None


def _run_miri_step(
    *,
    cargo: str,
    lab_dir: Path,
    clean_env: dict[str, str],
) -> tuple[int, bool, bool]:
    """Run Miri checks natively or via WSL; return (miri_rc, c1_ok, c2_ok)."""
    if _has_native_miri(cargo):
        all_rc = _stream_run(
            [cargo, "+nightly", "miri", "test", "--test", "verify"],
            cwd=lab_dir,
            env=clean_env,
        )
        ex_rc = _stream_run(
            [cargo, "+nightly", "miri", "test", "--lib", "example_0_miri_safe_slice"],
            cwd=lab_dir,
            env=clean_env,
        )
        if all_rc == 0:
            return (0 if ex_rc == 0 else 1), True, True
        c1_rc = _stream_run(
            [
                cargo,
                "+nightly",
                "miri",
                "test",
                "--test",
                "verify",
                "--",
                "--exact",
                "verify_c1_read_u32_unaligned",
            ],
            cwd=lab_dir,
            env=clean_env,
        )
        c2_rc = _stream_run(
            [
                cargo,
                "+nightly",
                "miri",
                "test",
                "--test",
                "verify",
                "--",
                "--exact",
                "verify_c2_swap_adjacent_in_slice",
            ],
            cwd=lab_dir,
            env=clean_env,
        )
        return 1, (c1_rc == 0), (c2_rc == 0)

    if sys.platform == "win32":
        wsl = shutil.which("wsl")
        distro = _detect_preferred_wsl_distro(wsl) if wsl else None
        if wsl and distro:
            manifest_win = str((lab_dir / "Cargo.toml").resolve())
            base_prefix = [wsl, "-d", distro, "--exec", "bash", "-lc"]

            def _wsl_miri(extra_args: str) -> int:
                script = (
                    '[ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"; '
                    'export PATH="$HOME/.cargo/bin:$PATH"; '
                    'manifest=$(wslpath -u "$1") || exit 2; '
                    '[ -f "$manifest" ] || { echo "错误: 无法解析清单路径: $1 -> $manifest"; exit 2; }; '
                    'tdir="/tmp/fvlab-02-pbt-miri-$(id -u)"; '
                    f'cargo +nightly miri test --manifest-path "$manifest" --target-dir "$tdir" {extra_args}'
                )
                return _stream_run([*base_prefix, script, "_", manifest_win], env=clean_env)

            all_rc = _wsl_miri("--test verify")
            ex_rc = _wsl_miri("--lib example_0_miri_safe_slice")
            if all_rc == 0:
                return (0 if ex_rc == 0 else 1), True, True
            c1_rc = _wsl_miri("--test verify -- --exact verify_c1_read_u32_unaligned")
            c2_rc = _wsl_miri("--test verify -- --exact verify_c2_swap_adjacent_in_slice")
            return 1, (c1_rc == 0), (c2_rc == 0)

    print("[FAIL] 未检测到 Miri，请安装: rustup toolchain install nightly --component miri", flush=True)
    return 1, False, False


def _check_02_pbt() -> tuple[int, dict[str, str]]:
    meta = LAB_BY_ID["02-pbt"]
    lab_dir = ROOT / "labs" / "02-pbt"
    cargo = shutil.which("cargo")
    if not cargo:
        print("错误: 未在 PATH 中找到 `cargo`。")
        return 2, {}

    clean_env = os.environ.copy()
    clean_env["CARGO_TERM_COLOR"] = "never"
    test_map: dict[str, str] = meta.get("test_map", {})
    tasks: dict[str, str] = {}

    def _on_rust_line(line: str) -> None:
        m = _RE_RUST_LINE.match(line)
        if not m:
            return
        short_name = m.group(1).rsplit("::", 1)[-1]
        verdict = m.group(2)
        mapped = test_map.get(short_name)
        if not mapped:
            return
        pre_only = mapped.startswith("!")
        tag = mapped[1:] if pre_only else mapped
        if verdict == "ok":
            if not pre_only:
                _merge_lattice(tasks, tag, "passed")
        else:
            _merge_lattice(tasks, tag, "fail")

    print("=== [1/2] 本机 Rust 测试 (Proptest + Bolero + verify) ===", flush=True)
    native_rc = _stream_run(
        [cargo, "test", "--no-fail-fast"],
        cwd=lab_dir,
        env=clean_env,
        on_line=_on_rust_line,
    )

    print("\n=== [2/2] Miri 未定义行为检查 ===", flush=True)
    miri_rc, c1_ok, c2_ok = _run_miri_step(
        cargo=cargo,
        lab_dir=lab_dir,
        clean_env=clean_env,
    )
    if c1_ok and tasks.get("C1") != "fail":
        _merge_lattice(tasks, "C1", "passed")
        print("[PASS] C1 Miri 未对齐读取检查通过", flush=True)
    else:
        _merge_lattice(tasks, "C1", "fail")
        print("[FAIL] C1 Miri 检出未对齐读取或越界缺陷", flush=True)

    if c2_ok and tasks.get("C2") != "fail":
        _merge_lattice(tasks, "C2", "passed")
        print("[PASS] C2 Miri Stacked Borrows 借用栈检查通过", flush=True)
    else:
        _merge_lattice(tasks, "C2", "fail")
        print("[FAIL] C2 Miri 检出 Stacked Borrows 借用违例或交换缺陷", flush=True)

    target_tags = [str(t).upper() for t, _r, _f in meta.get("targets", [])]
    passed_cnt = sum(1 for t in target_tags if tasks.get(t) == "passed")
    print(f"\nSummary: {passed_cnt}/{len(target_tags)} passed", flush=True)
    rc = 0 if (native_rc == 0 and miri_rc == 0 and passed_cnt == len(target_tags)) else 1
    return rc, tasks


def _check_generic_verify_py(lab_id: str) -> tuple[int, dict[str, str]]:
    """Default convention checker for future stages declaring labs/<stage>/verify.py."""
    meta = LAB_BY_ID[lab_id]
    lab_dir = ROOT / meta["dir"]
    verify_py = lab_dir / "verify.py"
    if not verify_py.is_file():
        print(f"错误: 阶段 '{lab_id}' 未配置检查脚本 {verify_py}。")
        return 2, {}
    uv = _find_uv()
    cmd = (
        [uv, "run", "--project", str(lab_dir), "python", "verify.py"]
        if (uv and (lab_dir / "pyproject.toml").is_file())
        else [sys.executable, str(verify_py)]
    )
    clean_env = os.environ.copy()
    clean_env.pop("VIRTUAL_ENV", None)
    tasks: dict[str, str] = {}

    def _on_line(line: str) -> None:
        m = _RE_TASK_VERDICT.match(line)
        if m:
            v, tag = m.group(1), m.group(2)
            _merge_lattice(
                tasks,
                tag,
                "passed" if v == "PASS" else ("todo" if v == "TODO" else "fail"),
            )

    rc = _stream_run(cmd, cwd=lab_dir, env=clean_env, on_line=_on_line)
    return rc, tasks


CHECKERS: dict[str, Callable[[], tuple[int, dict[str, str]]]] = {
    "01-smt": _check_01_smt,
    "02-pbt": _check_02_pbt,
}


def cmd_check(args: argparse.Namespace) -> int:
    lab_id = args.lab or "01-smt"
    meta = LAB_BY_ID.get(lab_id)
    if not meta:
        print(f"未知阶段 '{lab_id}'，请运行 `python fvlab.py list` 查看有效编号。")
        return 2
    if meta["status"] != "OPEN":
        print(f"阶段 '{lab_id}' 当前尚未解锁，请先完成已开放阶段。")
        return 2

    from tui.state import StateStore, compute_lab_fingerprint, invalidate_fp_cache

    invalidate_fp_cache(ROOT / meta["dir"])
    start_fp = compute_lab_fingerprint(ROOT, meta, force=True)
    checker = CHECKERS.get(lab_id)
    if checker is not None:
        rc, tasks = checker()
    else:
        rc, tasks = _check_generic_verify_py(lab_id)

    if os.environ.get("FVLAB_TUI_WORKER") != "1":
        invalidate_fp_cache(ROOT / meta["dir"])
        end_fp = compute_lab_fingerprint(ROOT, meta, force=True)
        if start_fp == end_fp:
            target_tags = [str(t).upper() for t, _r, _f in meta.get("targets", [])]
            total_cnt = max(1, len(target_tags))
            if target_tags:
                passed_cnt = sum(1 for t in target_tags if tasks.get(t) == "passed")
                if rc == 0 and not tasks:
                    passed_cnt = total_cnt
            else:
                passed_cnt = total_cnt if rc == 0 else 0
            StateStore(ROOT).record_check_result(
                meta,
                rc=rc,
                passed=passed_cnt,
                total=total_cnt,
                timed_out=False,
                tasks=tasks,
                fingerprint=end_fp,
            )
    return rc


def cmd_hint(args: argparse.Namespace) -> int:
    lab_hints = HINTS.get(args.lab)
    if not lab_hints:
        print(f"阶段 '{args.lab}' 暂无提示。")
        return 2
    task_key = args.task.lower()
    pair = lab_hints.get(task_key)
    if not pair:
        valid = ", ".join(sorted(lab_hints))
        print(f"阶段 '{args.lab}' 中不存在题目 '{args.task}'，可选编号：{valid}")
        return 2
    level = args.level
    idx = 0 if level == 1 else 1
    print(f"提示 [{args.lab} / {task_key.upper()}] (L{level}/2):")
    print(format_md_for_terminal(pair[idx]), end="")
    if level == 1:
        print(f"\n需要更具体的写法提示？运行: python fvlab.py hint {args.lab} {task_key} --level 2")
    return 0


def cmd_tui(args: argparse.Namespace) -> int:
    lab_id = args.lab
    if lab_id is not None and lab_id not in LAB_BY_ID:
        print(f"未知阶段 '{lab_id}'，请运行 `python fvlab.py list` 查看有效编号。")
        return 2
    try:
        from tui import run_tui

        # Eagerly verify textual is importable in this interpreter
        import textual  # noqa: F401
    except ImportError:
        if os.environ.get("FVLAB_BOOTSTRAPPED") == "1":
            print("错误: 虚拟环境中未能加载 `textual`，请运行 `uv sync` 检查依赖。")
            return 2
        uv = _find_uv()
        if not uv:
            print("错误: 当前 Python 未安装 `textual` 且未找到 `uv`。")
            return 2
        env = os.environ.copy()
        env["FVLAB_BOOTSTRAPPED"] = "1"
        cmd = [uv, "run", "--project", str(ROOT), "python", str(ROOT / "fvlab.py"), "tui"]
        if lab_id:
            cmd.append(lab_id)
        return subprocess.run(cmd, cwd=ROOT, env=env).returncode
    return run_tui(initial_lab=lab_id)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fvlab",
        description="10 阶段渐进式形式化验证与高保证测试实验工具。",
    )
    sub = parser.add_subparsers(dest="command", required=False)

    p_tui = sub.add_parser("tui", help="启动响应式交互终端界面（默认）。")
    p_tui.add_argument("lab", nargs="?", default=None, help="可选初始阶段编号。")
    p_tui.set_defaults(func=cmd_tui)

    p_list = sub.add_parser("list", help="列出全部 10 个阶段与当前状态。")
    p_list.set_defaults(func=cmd_list)

    p_intro = sub.add_parser("intro", help="查看指定阶段的目标、衔接与作答文件。")
    p_intro.add_argument("lab", help="阶段编号，如 01-smt")
    p_intro.set_defaults(func=cmd_intro)

    p_primer = sub.add_parser("primer", help="查看阶段导读大纲（加 --full 打印全文）。")
    p_primer.add_argument("lab", nargs="?", default="01-smt", help="默认: 01-smt")
    p_primer.add_argument(
        "--full",
        action="store_true",
        help="输出完整导读 Markdown 全文。",
    )
    p_primer.set_defaults(func=cmd_primer)

    p_task = sub.add_parser(
        "task",
        aliases=["guide"],
        help="查看作答文件、目标函数行号与完整题目说明。",
    )
    p_task.add_argument("lab", nargs="?", default="01-smt", help="默认: 01-smt")
    p_task.set_defaults(func=cmd_task)

    p_check = sub.add_parser("check", help="运行指定阶段的验收测试。")
    p_check.add_argument("lab", nargs="?", default="01-smt", help="默认: 01-smt")
    p_check.set_defaults(func=cmd_check)

    p_hint = sub.add_parser("hint", help="查看指定题目的分级提示。")
    p_hint.add_argument("lab", help="阶段编号，如 01-smt")
    p_hint.add_argument("task", help="题目编号，如 a1, a2, b, c1, c2, mbt")
    p_hint.add_argument(
        "--level",
        type=int,
        choices=(1, 2),
        default=1,
        help="提示深度: 1（思路点拨）或 2（具体写法）。",
    )
    p_hint.set_defaults(func=cmd_hint)

    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        args.lab = None
        return cmd_tui(args)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
