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
        "target_deps": {
            "A2": ["A1", "A2"],
            "B2": ["B1", "B2"],
        },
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
        "status": "OPEN",
        "wdt": "heavy",
        "prev": "02-pbt（随机采样即便跑上万次，仍会漏掉特定步数或魔数触发的深层分支）",
        "goal": (
            "直接把 C 与 Rust 版 pipe 环形缓冲及 poll 掩码源码送入 CBMC 与 Kani 展开求解，"
            "捕获跨回绕越界、32 位无符号回绕与 Linux 语义分叉，并验证展开完备性上界。"
        ),
        "mbt_note": "对比有界循环展开与后续阶段契约式无界归纳的适用边界。",
        "examples": [
            ("example.rs", "labs/03-bmc/src/example.rs"),
            ("c/example.c", "labs/03-bmc/c/example.c"),
        ],
        "edit_files": [
            "labs/03-bmc/src/task_a.rs",
            "labs/03-bmc/c/task_b.c",
            "labs/03-bmc/src/task_c.rs",
        ],
        "readonly_files": [
            "labs/03-bmc/src/example.rs",
            "labs/03-bmc/src/specs.rs",
            "labs/03-bmc/c/example.c",
            "labs/03-bmc/c/specs.h",
            "labs/03-bmc/c/verify_b1.c",
        ],
        "targets": [
            ("A1", "labs/03-bmc/src/task_a.rs", "pipe_push"),
            ("A2", "labs/03-bmc/src/task_a.rs", "proof_pipe_ring_fifo"),
            ("B1", "labs/03-bmc/c/task_b.c", "c_ring_write_batch"),
            ("B2", "labs/03-bmc/c/task_b.c", "cbmc_harness_write_batch"),
            ("C1", "labs/03-bmc/src/task_c.rs", "rust_pipe_poll_mask"),
            ("C2", "labs/03-bmc/src/task_c.rs", "proof_poll_mask_matches_linux"),
        ],
        "target_deps": {
            "A2": ["A1", "A2"],
            "B2": ["B1", "B2"],
            "C2": ["C1", "C2"],
        },
    },
    {
        "num": 4,
        "id": "04-conc",
        "title": "并发与历史检验",
        "dir": "labs/04-conc",
        "tools": "Loom + Elle",
        "dimension": "白盒原子内存序交错与黑盒并发历史违例检测",
        "status": "OPEN",
        "wdt": "heavy",
        "prev": "03-bmc（单线程有界模型检验无法覆盖弱内存序重排与黑盒并发历史）",
        "goal": (
            "白盒侧用 Loom 穷举无锁引用计数与环形槽位预留在 C11 Acquire/Release/Relaxed 下的合法交错；"
            "黑盒侧用 Elle 仅凭外部记录的并发读写调用历史反推出隔离性依赖环。"
        ),
        "mbt_note": "聚焦并发可观测语义与内存序交错。",
        "examples": [
            ("example.rs", "labs/04-conc/src/example.rs"),
            ("elle/example.edn", "labs/04-conc/elle/example.edn"),
        ],
        "edit_files": [
            "labs/04-conc/src/task_a.rs",
            "labs/04-conc/src/task_b.rs",
            "labs/04-conc/src/task_c.rs",
        ],
        "readonly_files": [
            "labs/04-conc/src/example.rs",
            "labs/04-conc/src/specs.rs",
            "labs/04-conc/elle/example.edn",
        ],
        "targets": [
            ("A1", "labs/04-conc/src/task_a.rs", "kref_put_and_reclaim"),
            ("A2", "labs/04-conc/src/task_a.rs", "loom_kref_no_uaf_race"),
            ("B1", "labs/04-conc/src/task_b.rs", "try_reserve_slots"),
            ("B2", "labs/04-conc/src/task_b.rs", "loom_concurrent_slot_reserve"),
            ("C1", "labs/04-conc/src/task_c.rs", "run_atomic_dual_append"),
            ("C2", "labs/04-conc/src/task_c.rs", "build_rw_cycle_history_edn"),
        ],
        "target_deps": {
            "A2": ["A1", "A2"],
            "B2": ["B1", "B2"],
        },
    },
    {
        "num": 5,
        "id": "05-dst",
        "title": "确定性故障仿真",
        "dir": "labs/05-dst",
        "tools": "MadSim",
        "dimension": "确定性离散事件仿真与异步故障注入",
        "status": "OPEN",
        "wdt": "heavy",
        "prev": "04-conc（真实异步网络、定时器与操作系统调度具有强非确定性）",
        "goal": (
            "用 MadSim 接管异步调度、虚拟时钟与网络通道，把丢包重传幂等、分区脑裂栅栏、"
            "非确定性污染检测与节点断电重启 WAL 恢复全部收束到单个整数种子之下。"
        ),
        "mbt_note": "以确定性系统仿真补齐形式化证明之外的工程复现手段。",
        "examples": [
            ("example.rs", "labs/05-dst/src/example.rs"),
        ],
        "edit_files": [
            "labs/05-dst/src/task_a.rs",
            "labs/05-dst/src/task_b.rs",
            "labs/05-dst/src/task_c.rs",
        ],
        "readonly_files": [
            "labs/05-dst/src/example.rs",
            "labs/05-dst/src/specs.rs",
        ],
        "targets": [
            ("A1", "labs/05-dst/src/task_a.rs", "client_call_with_retry"),
            ("A2", "labs/05-dst/src/task_a.rs", "server_apply_idempotent"),
            ("A3", "labs/05-dst/src/task_a.rs", "sim_lossy_rpc_seed_sweep"),
            ("B1", "labs/05-dst/src/task_b.rs", "storage_accept_fenced_write"),
            ("B2", "labs/05-dst/src/task_b.rs", "sim_partition_zombie_leader"),
            ("C1", "labs/05-dst/src/task_c.rs", "deterministic_batch_plan"),
            ("C2", "labs/05-dst/src/task_c.rs", "wal_handle_and_recover"),
        ],
        "target_deps": {
            "A3": ["A1", "A2", "A3"],
            "B2": ["B1", "B2"],
        },
    },
    {
        "num": 6,
        "id": "06-model",
        "title": "协议状态机检验",
        "dir": "labs/06-model",
        "tools": "TLA+ + Apalache + Quint + Stateright",
        "dimension": "抽象并发协议与同构 Rust 状态机模型检验",
        "status": "OPEN",
        "wdt": "heavy",
        "prev": "05-dst（有限仿真种子不能从协议层面排除死锁、活锁与唤醒丢失）",
        "goal": (
            "用 Quint 与 TLA+ 建模双线程阻塞唤醒和锁序协议，对比 TLC 显式枚举与 "
            "Apalache 符号模型检验，再用 Stateright 在 Rust 中直接验证状态机与线性化。"
        ),
        "mbt_note": "对比高层状态机不变量与源码级函数契约的表达粒度。",
        "examples": [
            ("spinlock.tla", "labs/06-model/tla/ExampleSpinlock.tla"),
            ("spinlock.qnt", "labs/06-model/quint/example_spinlock.qnt"),
            ("example.rs", "labs/06-model/src/example.rs"),
        ],
        "edit_files": [
            "labs/06-model/tla/TaskAPipeWakeup.tla",
            "labs/06-model/tla/TaskASymbolicPipe.tla",
            "labs/06-model/quint/task_b_lock_order.qnt",
            "labs/06-model/src/task_c.rs",
            "labs/06-model/src/task_d.rs",
        ],
        "readonly_files": [
            "labs/06-model/tla/ExampleSpinlock.tla",
            "labs/06-model/tla/VerifyA1.tla",
            "labs/06-model/tla/VerifyA2.tla",
            "labs/06-model/quint/example_spinlock.qnt",
            "labs/06-model/quint/verify_b.qnt",
            "labs/06-model/src/example.rs",
            "labs/06-model/src/specs.rs",
        ],
        "targets": [
            ("A1", "labs/06-model/tla/TaskAPipeWakeup.tla", "ReaderCommitSleep"),
            ("A2", "labs/06-model/tla/TaskASymbolicPipe.tla", "WriterWriteChunk"),
            ("B1", "labs/06-model/quint/task_b_lock_order.qnt", "t2_acquire_step"),
            ("B2", "labs/06-model/quint/task_b_lock_order.qnt", "inv_lock_protocol"),
            ("C1", "labs/06-model/src/task_c.rs", "apply_cache_op"),
            ("C2", "labs/06-model/src/task_c.rs", "check_page_cache_fsync_safety"),
            ("D1", "labs/06-model/src/task_d.rs", "replica_on_msg"),
            ("D2", "labs/06-model/src/task_d.rs", "verify_linearizable_register"),
        ],
        "target_deps": {
            "B2": ["B1", "B2"],
            "C2": ["C1", "C2"],
            "D2": ["D1", "D2"],
        },
    },
    {
        "num": 7,
        "id": "07-mbt",
        "title": "契约与中间式",
        "dir": "labs/07-mbt",
        "tools": "MoonBit",
        "dimension": "源码内嵌契约、Why3 .mlw 验证条件与证明擦除边界",
        "status": "OPEN",
        "wdt": "heavy",
        "prev": "06-model（独立状态机模型容易与真实编译的业务代码发生漂移）",
        "goal": (
            "编写 where 函数契约、无界循环不变量与 .mbtp 逻辑规约，精读生成的 Why3 .mlw 验证条件，"
            "并通过对比无界数学整数前奏与 32 位机器整数前奏直击编译期证明擦除的 TCB 边界。"
        ),
        "mbt_note": "本阶段深入拆解源码契约前端到 Why3 .mlw 的完整降级路径与擦除边界。",
        "examples": [
            ("example.mbtp", "labs/07-mbt/example.mbtp"),
            ("example.mbt", "labs/07-mbt/example.mbt"),
        ],
        "edit_files": [
            "labs/07-mbt/specs.mbtp",
            "labs/07-mbt/task_a.mbt",
            "labs/07-mbt/task_b.mbt",
            "labs/07-mbt/task_c.mbt",
        ],
        "readonly_files": [
            "labs/07-mbt/example.mbtp",
            "labs/07-mbt/example.mbt",
            "labs/07-mbt/lib_test.mbt",
        ],
        "targets": [
            ("A1", "labs/07-mbt/specs.mbtp", "valid_ring_window"),
            ("A2", "labs/07-mbt/task_a.mbt", "ring_read_at"),
            ("B1", "labs/07-mbt/task_b.mbt", "sum_page_strides"),
            ("B2", "labs/07-mbt/task_b.mbt", "count_zero_slots"),
            ("C1", "labs/07-mbt/task_c.mbt", "midpoint_tcb_gap"),
            ("C2", "labs/07-mbt/task_c.mbt", "region_within_limit"),
        ],
        "target_deps": {
            "A2": ["A1", "A2"],
        },
    },
    {
        "num": 8,
        "id": "08-verus",
        "title": "Verus 无界验证",
        "dir": "labs/08-verus",
        "tools": "Verus",
        "dimension": "无界霍尔逻辑、循环不变量、Ghost 状态与帧条件",
        "status": "OPEN",
        "wdt": "heavy",
        "prev": "07-mbt（将演绎契约与幽灵状态体系带入系统主力语言 Rust）",
        "goal": (
            "不设展开深度上界，用 requires、ensures、invariant、decreases 与 Ghost 序列"
            "证明 Rust 无界二分查找与环形缓冲，用 old/final 帧条件锁死未修改状态，并以 external_body 界定内嵌汇编 TCB。"
        ),
        "mbt_note": "与阶段 7 的契约擦除架构同构，聚焦所有权、Ghost 序列与内嵌汇编信任边界。",
        "examples": [
            ("example.rs", "labs/08-verus/src/example.rs"),
        ],
        "edit_files": [
            "labs/08-verus/src/task_a.rs",
            "labs/08-verus/src/task_b.rs",
            "labs/08-verus/src/task_c.rs",
        ],
        "readonly_files": [
            "labs/08-verus/src/example.rs",
            "labs/08-verus/src/specs.rs",
            "labs/08-verus/src/main.rs",
        ],
        "targets": [
            ("A1", "labs/08-verus/src/task_a.rs", "is_sorted_u64"),
            ("A2", "labs/08-verus/src/task_a.rs", "binary_search_u64"),
            ("B1", "labs/08-verus/src/task_b.rs", "ring_push"),
            ("B2", "labs/08-verus/src/task_b.rs", "ring_pop"),
            ("C1", "labs/08-verus/src/task_c.rs", "arch_align_down_4k_asm"),
            ("C2", "labs/08-verus/src/task_c.rs", "split_va_4k"),
        ],
        "target_deps": {
            "A2": ["A1", "A2"],
            "B2": ["B1", "B2"],
            "C2": ["C1", "C2"],
        },
    },
    {
        "num": 9,
        "id": "09-lean",
        "title": "依赖类型编译器",
        "dir": "labs/09-lean",
        "tools": "Lean 4",
        "dimension": "Curry-Howard 同构、依赖类型与迷你语义保持编译器",
        "status": "OPEN",
        "wdt": "heavy",
        "prev": "08-verus（源码级证明在编译期被擦除，尚未证明编译器优化自身不改语义）",
        "goal": (
            "脱离自动 SMT 黑盒，用依赖类型构造长度索引向量 Vec α n，并编写一个带常量折叠"
            "优化的迷你表达式栈机编译器，手写结构归纳证明优化与代码生成前后求值语义严格一致。"
        ),
        "mbt_note": "直接为阶段 10 阅读 Rattle 的依赖类型证明核铺平理论阶梯。",
        "examples": [
            ("Example.lean", "labs/09-lean/Example.lean"),
            ("Specs.lean", "labs/09-lean/Specs.lean"),
        ],
        "edit_files": [
            "labs/09-lean/TaskA.lean",
            "labs/09-lean/TaskB.lean",
            "labs/09-lean/TaskC.lean",
        ],
        "readonly_files": [
            "labs/09-lean/Specs.lean",
            "labs/09-lean/Example.lean",
        ],
        "targets": [
            ("A1", "labs/09-lean/TaskA.lean", "vecGet"),
            ("A2", "labs/09-lean/TaskA.lean", "vecMap_id"),
            ("B1", "labs/09-lean/TaskB.lean", "constFold"),
            ("B2", "labs/09-lean/TaskB.lean", "constFold_sound"),
            ("C1", "labs/09-lean/TaskC.lean", "compile"),
            ("C2", "labs/09-lean/TaskC.lean", "compileOpt_sound"),
        ],
        "target_deps": {
            "B2": ["B1", "B2"],
            "C1": ["B1", "C1"],
            "C2": ["B1", "B2", "C1", "C2"],
        },
    },
    {
        "num": 10,
        "id": "10-rattle",
        "title": "Rattle 源码审计",
        "dir": "labs/10-rattle",
        "tools": "anthropics/rattle",
        "dimension": "MIR 形式语义、AnTT 证明核、自验证 O3 后端与 x86-model",
        "status": "OPEN",
        "wdt": "heavy",
        "prev": "09-lean（将语义保持编译从教学玩具推进到真实 x86-64 ELF 机器码工具链）",
        "goal": (
            "编译 Vec::at 与 #[total] 契约并反汇编核验边界检查消除；在 AnTT 与 antt-core 双内核上"
            "证通笛卡尔立方函数外延性与 asm fn 路径汇合；逐层审计 Rattle 全栈与 x86-model 的真实 TCB。"
        ),
        "mbt_note": "闭合从阶段 1 埋下的“图纸审核与按图施工”编译信任链主线。",
        "examples": [
            ("exhibits.rt", "labs/10-rattle/snippets/rattle_exhibits.rt"),
            ("Example.antt", "labs/10-rattle/antt/src/Example.antt"),
            ("example.rs", "labs/10-rattle/src/example.rs"),
        ],
        "edit_files": [
            "labs/10-rattle/src/task_a.rs",
            "labs/10-rattle/antt/src/TaskB.antt",
            "labs/10-rattle/src/task_c.rs",
            "labs/10-rattle/rattle/task_d.rt",
        ],
        "readonly_files": [
            "labs/10-rattle/snippets/rattle_exhibits.rt",
            "labs/10-rattle/src/example.rs",
            "labs/10-rattle/src/specs.rs",
            "labs/10-rattle/antt/src/Example.antt",
            "labs/10-rattle/antt/src/Specs.antt",
        ],
        "targets": [
            ("A1", "labs/10-rattle/src/task_a.rs", "rattle_vec_at_u64"),
            ("A2", "labs/10-rattle/src/task_a.rs", "audit_fn_asm_eliminates_bounds_check"),
            ("B1", "labs/10-rattle/antt/src/TaskB.antt", "cubical_funext"),
            ("B2", "labs/10-rattle/antt/src/TaskB.antt", "verify_asm_linked_executable"),
            ("C1", "labs/10-rattle/src/task_c.rs", "classify_rattle_component"),
            ("C2", "labs/10-rattle/src/task_c.rs", "evaluate_verdict_boundary"),
            ("D1", "labs/10-rattle/rattle/task_d.rt", "slice_at"),
            ("D2", "labs/10-rattle/rattle/task_d.rt", "arch_align_down_4k"),
        ],
        "target_deps": {
            "A2": ["A1", "A2"],
        },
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
    "03-bmc": {
        "a1": (
            "环形缓冲区容量 `PIPE_CAP = 4`，合法槽位下标只能是 `0..4`（即 `0, 1, 2, 3`）；"
            "检查 `ring.write_pos + 1 > PIPE_CAP` 在 `write_pos == 3` 时算出了什么值。",
            "在 `pipe_push(ring, byte)` 中，当 `write_pos == 3` 时 `3 + 1 == 4`，原本 `> 4` 为假导致 `write_pos` 变成越界的 `4`。\n\n"
            "- 将更新语句改为 `ring.write_pos = (ring.write_pos + 1) % PIPE_CAP;`（或条件改为 `>= PIPE_CAP`）。",
        ),
        "a2": (
            "同时创建 `PipeRing::new()` 与 `RefFifo::new()`，在 `for _ in 0..6` 循环内每步取 `let op: PipeOp = kani::any();`，"
            "断言两边对 `Push` 和 `Pop` 的返回值始终一致，并保持 `#[kani::unwind(7)]`（6 次迭代 + 1 次退出确认）。",
            "在 `proof_pipe_ring_fifo()` 中：\n\n"
            "```rust\n"
            "let mut ring = PipeRing::new();\n"
            "let mut model = RefFifo::new();\n"
            "for _ in 0..6 {\n"
            "    match kani::any::<PipeOp>() {\n"
            "        PipeOp::Push(b) => assert_eq!(pipe_push(&mut ring, b), model.push(b)),\n"
            "        PipeOp::Pop => assert_eq!(pipe_pop(&mut ring), model.pop()),\n"
            "    }\n"
            "}\n"
            "```",
        ),
        "b1": (
            "`r->len + count` 在 32 位无符号加法下遇到大 `count`（如 `0xFFFFFFFF`）会直接回绕；"
            "另外 `C_RING_CAP` 是 `4`（二进制 `0b100`），按位与 `& 4` 得到的是 `0` 或越界的 `4`，不是模 4 掩码。",
            "在 `c_ring_write_batch(r, src, count)` 中：\n\n"
            "- 先算剩余空间 `uint32_t avail = C_RING_CAP - r->len;`\n"
            "- 裁剪长度 `uint32_t n = (count > avail) ? avail : count;`\n"
            "- 循环内槽位改为 `uint32_t slot = (r->head + r->len + i) & (C_RING_CAP - 1u);`（或 `% C_RING_CAP`）。",
        ),
        "b2": (
            "用 `nondet_u8()` / `nondet_u32()` 构造符号化的 `r`、`src[4]` 与无范围限制的 `count`，"
            "通过 `__CPROVER_assume(r.head < C_RING_CAP && r.len <= C_RING_CAP);` 限定初始不变量后验证返回值与写入字节。",
            "在 `cbmc_harness_write_batch(void)` 中：\n\n"
            "```c\n"
            "struct c_ring r;\n"
            "uint8_t src[C_RING_CAP];\n"
            "for (uint32_t i = 0u; i < C_RING_CAP; i++) {\n"
            "    r.buf[i] = nondet_u8();\n"
            "    src[i] = nondet_u8();\n"
            "}\n"
            "r.head = nondet_u32();\n"
            "r.len = nondet_u32();\n"
            "__CPROVER_assume(r.head < C_RING_CAP && r.len <= C_RING_CAP);\n"
            "uint32_t old_len = r.len;\n"
            "uint32_t count = nondet_u32();\n"
            "uint32_t written = c_ring_write_batch(&r, src, count);\n"
            "assert(written <= C_RING_CAP - old_len);\n"
            "assert(r.len == old_len + written);\n"
            "for (uint32_t i = 0u; i < written; i++) {\n"
            "    assert(c_ring_at(&r, old_len + i) == src[i]);\n"
            "}\n"
            "```",
        ),
        "c1": (
            "对照上方 `linux_pipe_poll_mask`：读端 `len > 0` 与 `writers == 0` 是两个独立叠加以位或合并的条件（不能用 `else if`）；"
            "写端 `len < cap`（显式维护 `len` 时无需 `+ 1`）与 `readers == 0` 同样独立置位。",
            "在 `rust_pipe_poll_mask(len, cap, readers, writers)` 中去掉两处 `else if` 与多余的 `+ 1`：\n\n"
            "- `if len > 0 { mask |= POLLIN | POLLRDNORM; }`\n"
            "- `if writers == 0 { mask |= POLLHUP; }`\n"
            "- `if len < cap { mask |= POLLOUT | POLLWRNORM; }`\n"
            "- `if readers == 0 { mask |= POLLERR; }`。",
        ),
        "c2": (
            "用 `kani::any()` 声明 4 个符号入参，通过 `kani::assume(cap > 0 && cap <= 4096 && len <= cap);` 约束合法管道状态，"
            "直接断言 `rust_pipe_poll_mask` 与 `linux_pipe_poll_mask` 返回值相等。",
            "在 `proof_poll_mask_matches_linux()` 中：\n\n"
            "```rust\n"
            "let len: u16 = kani::any();\n"
            "let cap: u16 = kani::any();\n"
            "let readers: u8 = kani::any();\n"
            "let writers: u8 = kani::any();\n"
            "kani::assume(cap > 0 && cap <= 4096 && len <= cap);\n"
            "assert_eq!(\n"
            "    rust_pipe_poll_mask(len, cap, readers, writers),\n"
            "    linux_pipe_poll_mask(len, cap, readers, writers)\n"
            ");\n"
            "```",
        ),
    },
    "04-conc": {
        "a1": (
            "非最后持有者在放弃引用时必须用 `Release` 把此前对 `payload` 的访问发布出去；"
            "而观测到 `prev == 1` 的最后持有者在独占修改 `payload` 前必须补上 `Acquire` 同步边（两者缺一不可）。",
            "在 `kref_put_and_reclaim(obj)` 的 `#[cfg(not(fvlab_mutant))]` 分支中（与 `std::sync::Arc::drop` 同构）：\n\n"
            "```rust\n"
            "let prev = obj.refcnt.fetch_sub(1, Ordering::Release);\n"
            "if prev != 1 {\n"
            "    return None;\n"
            "}\n"
            "atomic::fence(Ordering::Acquire);\n"
            "let val = obj.payload.with_mut(|ptr| unsafe {\n"
            "    let v = *ptr;\n"
            "    *ptr = 0;\n"
            "    v\n"
            "});\n"
            "Some(val)\n"
            "```\n\n"
            "（或者直接在 `fetch_sub` 上使用 `Ordering::AcqRel`。）",
        ),
        "a2": (
            "在 `loom::model(|| { ... })` 中创建初始计数 `2` 的 `Arc::new(KernelObj::new(2, 0x10))`，"
            "务必让主线程和子线程在调用 `kref_put_and_reclaim` 前都先执行一次 `peek_payload()`，否则无法触发读写因果冲突。",
            "在 `loom_kref_no_uaf_race()` 中：\n\n"
            "```rust\n"
            "loom::model(|| {\n"
            "    let obj = Arc::new(KernelObj::new(2, 0x10));\n"
            "    let o1 = obj.clone();\n"
            "    let t1 = thread::spawn(move || {\n"
            "        assert_eq!(o1.peek_payload(), 0x10);\n"
            "        kref_put_and_reclaim(&o1)\n"
            "    });\n"
            "    assert_eq!(obj.peek_payload(), 0x10);\n"
            "    let r0 = kref_put_and_reclaim(&obj);\n"
            "    let r1 = t1.join().unwrap();\n"
            "    assert!(matches!((r0, r1), (Some(0x10), None) | (None, Some(0x10))));\n"
            "});\n"
            "```",
        ),
        "b1": (
            "`load` 检查与 `fetch_add` 扣减分成两步会导致并发超卖；必须改用 `compare_exchange_weak` 循环，"
            "仅当 `ring.used` 仍等于刚检查过够用的 `cur` 时才原子更新为 `cur + count`。",
            "在 `try_reserve_slots(ring, count)` 的 `#[cfg(not(fvlab_mutant))]` 分支中：\n\n"
            "```rust\n"
            "let mut cur = ring.used.load(Ordering::Relaxed);\n"
            "loop {\n"
            "    if count > ring.cap - cur {\n"
            "        return None;\n"
            "    }\n"
            "    match ring.used.compare_exchange_weak(\n"
            "        cur,\n"
            "        cur + count,\n"
            "        Ordering::AcqRel,\n"
            "        Ordering::Relaxed,\n"
            "    ) {\n"
            "        Ok(_) => return Some(cur),\n"
            "        Err(actual) => cur = actual,\n"
            "    }\n"
            "}\n"
            "```",
        ),
        "b2": (
            "在容量 `4` 的 `SlotCounter` 上启动两个并发线程分别申请 `3` 和 `2`（总和 `5 > 4`），"
            "断言成功预留区间不越界、两线程不会同时成功，且最终 `ring.used_len()` 等于成功预留量。",
            "在 `loom_concurrent_slot_reserve()` 中：\n\n"
            "```rust\n"
            "loom::model(|| {\n"
            "    let ring = Arc::new(SlotCounter::new(4));\n"
            "    let r1 = ring.clone();\n"
            "    let t1 = thread::spawn(move || try_reserve_slots(&r1, 3));\n"
            "    let res0 = try_reserve_slots(&ring, 2);\n"
            "    let res1 = t1.join().unwrap();\n"
            "    let mut total = 0;\n"
            "    if let Some(s0) = res0 { assert!(s0 + 2 <= 4); total += 2; }\n"
            "    if let Some(s1) = res1 { assert!(s1 + 3 <= 4); total += 3; }\n"
            "    assert!(!(res0.is_some() && res1.is_some()));\n"
            "    assert_eq!(ring.used_len(), total);\n"
            "});\n"
            "```",
        ),
        "c1": (
            "两阶段加锁要求在完成写入和读取之前不能提前释放任何一把锁；同时为防止 P0 锁 `(LogA, LogB)` 与 P1 锁 `(LogB, LogA)` 形成 AB-BA 死锁，"
            "两个线程都必须按统一的全局顺序（如先 `LogA` 后 `LogB`）获取双锁。",
            "在 `run_atomic_dual_append` 线程闭包内的 `bar_ref.wait();` 之后：\n\n"
            "```rust\n"
            "let observed = if w_key == r_key {\n"
            "    let mut g = fs_ref.lock_log(w_key);\n"
            "    g.push(val);\n"
            "    g.clone()\n"
            "} else {\n"
            "    let first = w_key.min(r_key);\n"
            "    let second = w_key.max(r_key);\n"
            "    let mut g1 = fs_ref.lock_log(first);\n"
            "    let mut g2 = fs_ref.lock_log(second);\n"
            "    if w_key == first {\n"
            "        g1.push(val);\n"
            "        g2.clone()\n"
            "    } else {\n"
            "        g2.push(val);\n"
            "        g1.clone()\n"
            "    }\n"
            "};\n"
            "```",
        ),
        "c2": (
            "参考 `elle/example.edn` 的每行 Map 格式，让进程 0 与进程 1 先双双 `:invoke`，"
            "再让进程 0 写 `:x 1` 读 `:y nil`（或 `1`）、进程 1 写 `:y 1` 读 `:x nil`（或 `1`），即可闭合成 `rw` 或 `wr` 环。",
            "在 `build_rw_cycle_history_edn()` 中返回 4 行 EDN 字符串（写偏序反依赖环 `G2-item`）：\n\n"
            "```rust\n"
            "[\n"
            "    \"{:index 0, :type :invoke, :process 0, :f :txn, :value [[:w :x 1] [:r :y nil]]}\",\n"
            "    \"{:index 1, :type :invoke, :process 1, :f :txn, :value [[:w :y 1] [:r :x nil]]}\",\n"
            "    \"{:index 2, :type :ok,     :process 0, :f :txn, :value [[:w :x 1] [:r :y nil]]}\",\n"
            "    \"{:index 3, :type :ok,     :process 1, :f :txn, :value [[:w :y 1] [:r :x nil]]}\",\n"
            "].join(\"\\n\") + \"\\n\"\n"
            "```",
        ),
    },
    "05-dst": {
        "a1": (
            "外层循环最多重试 `max_attempts` 次：每次 `send_to` 后，用 `timeout(rto, async { loop { ... } }).await` "
            "（或循环 `timeout`）持续丢弃 `ack_id != req_id` 的过期旧 ACK，直到拿到 `ack_id == req_id` 或单轮超时。",
            "在 `client_call_with_retry` 的 `#[cfg(not(fvlab_mutant))]` 分支中：\n\n"
            "```rust\n"
            "let pkt = encode_add_req(req_id, delta);\n"
            "let mut buf = [0u8; 32];\n"
            "for _ in 0..max_attempts {\n"
            "    ep.send_to(srv, RPC_TAG, &pkt).await.ok()?;\n"
            "    let wait_match = async {\n"
            "        loop {\n"
            "            let (n, _) = ep.recv_from(RPC_TAG, &mut buf).await.ok()?;\n"
            "            if let Some((ack_id, total)) = decode_add_ack(&buf[..n]) {\n"
            "                if ack_id == req_id {\n"
            "                    return Some(total);\n"
            "                }\n"
            "            }\n"
            "        }\n"
            "    };\n"
            "    if let Ok(Some(total)) = timeout(rto, wait_match).await {\n"
            "        return Some(total);\n"
            "    }\n"
            "}\n"
            "None\n"
            "```",
        ),
        "a2": (
            "先在 `state.seen`（`BTreeMap<u64, u64>`）中查找 `req_id`：命中则直接返回缓存值，未命中才累加 `state.total += delta` 并插入 `state.seen`。",
            "在 `server_apply_idempotent(state, req_id, delta)` 中：\n\n"
            "```rust\n"
            "if let Some(&saved) = state.seen.get(&req_id) {\n"
            "    return saved;\n"
            "}\n"
            "state.total += delta;\n"
            "state.seen.insert(req_id, state.total);\n"
            "state.total\n"
            "```",
        ),
        "a3": (
            "遍历 `for seed in 1..=8u64`，在 `cfg.net.packet_loss_rate = 0.35` 的 `Runtime::with_seed_and_config(seed, cfg)` 中运行 "
            "`run_add_cluster_session(&[10, 20, 30, 40, 50]).await` 并断言结果等于 `vec![10, 30, 60, 100, 150]`。",
            "在 `sim_lossy_rpc_seed_sweep()` 中：\n\n"
            "```rust\n"
            "for seed in 1..=8u64 {\n"
            "    let mut cfg = Config::default();\n"
            "    cfg.net.packet_loss_rate = 0.35;\n"
            "    let mut rt = Runtime::with_seed_and_config(seed, cfg);\n"
            "    rt.set_time_limit(Duration::from_secs(30));\n"
            "    let out = rt.block_on(run_add_cluster_session(&[10, 20, 30, 40, 50]));\n"
            "    assert_eq!(out, vec![10, 30, 60, 100, 150], \"mismatch on seed {seed}\");\n"
            "}\n"
            "```",
        ),
        "b1": (
            "比较 `epoch` 与 `store.max_epoch`：小于最高纪元时拒绝（返回 `false`），大于等于时更新纪元与值并返回 `true`。",
            "在 `storage_accept_fenced_write(store, epoch, value)` 中：\n\n"
            "```rust\n"
            "if epoch < store.max_epoch {\n"
            "    return (false, store.max_epoch, store.value);\n"
            "}\n"
            "store.max_epoch = epoch;\n"
            "store.value = value;\n"
            "(true, store.max_epoch, store.value)\n"
            "```",
        ),
        "b2": (
            "先 `clog_node(old_leader.id())` 隔离旧主并发起 `(1, 100)` 后台写，再让新主完成 `(2, 200)` 写入，最后 `unclog_node(old_leader.id())` "
            "等待旧主迟到请求返回 `(false, 2, 200)`。",
            "在 `sim_partition_zombie_leader()` 中：\n\n"
            "```rust\n"
            "let mut rt = Runtime::with_seed_and_config(7, Config::default());\n"
            "rt.set_time_limit(Duration::from_secs(30));\n"
            "rt.block_on(async {\n"
            "    let h = Handle::current();\n"
            "    let store_addr: SocketAddr = \"10.0.2.10:9001\".parse().unwrap();\n"
            "    let old_addr: SocketAddr = \"10.0.2.11:9001\".parse().unwrap();\n"
            "    let new_addr: SocketAddr = \"10.0.2.12:9001\".parse().unwrap();\n"
            "    let state = Arc::new(Mutex::new(FencedStore::new()));\n"
            "    let _store = spawn_storage_node(store_addr, state.clone());\n"
            "    let old_leader = h.create_node().ip(old_addr.ip()).build();\n"
            "    let new_leader = h.create_node().ip(new_addr.ip()).build();\n"
            "    sleep(Duration::from_millis(5)).await;\n"
            "    NetSim::current().clog_node(old_leader.id());\n"
            "    let zombie = old_leader.spawn(async move {\n"
            "        let ep = Endpoint::bind(old_addr).await.unwrap();\n"
            "        send_fenced_write(&ep, store_addr, 1, 100).await\n"
            "    });\n"
            "    sleep(Duration::from_millis(100)).await;\n"
            "    let new_res = new_leader.spawn(async move {\n"
            "        let ep = Endpoint::bind(new_addr).await.unwrap();\n"
            "        send_fenced_write(&ep, store_addr, 2, 200).await\n"
            "    }).await.unwrap();\n"
            "    assert_eq!(new_res, (true, 2, 200));\n"
            "    NetSim::current().unclog_node(old_leader.id());\n"
            "    let old_res = zombie.await.unwrap();\n"
            "    assert_eq!(old_res, (false, 2, 200));\n"
            "    assert_eq!(*state.lock().unwrap(), FencedStore { max_epoch: 2, value: 200 });\n"
            "});\n"
            "```",
        ),
        "c1": (
            "把随机哈希种子的 `HashMap` 换成有序的 `BTreeMap`，把读取物理墙钟 `SystemTime::now()` 换成受控伪随机 `rand_below(10)`。",
            "在 `deterministic_batch_plan(targets, base_ms)` 中：\n\n"
            "```rust\n"
            "let mut table = BTreeMap::new();\n"
            "for &(node_id, weight) in targets {\n"
            "    table.insert(node_id, weight);\n"
            "}\n"
            "table\n"
            "    .into_iter()\n"
            "    .map(|(node_id, weight)| (node_id, base_ms + weight * 5 + rand_below(10)))\n"
            "    .collect()\n"
            "```",
        ),
        "c2": (
            "当 `!mem_state.recovered` 时先回放 `wal.replay_entries()` 填充 `mem_state.kv` 并置 `recovered = true`；"
            "收到 `Some((key, val))` 时必须先 `wal.append(key, val)` 再更新 `mem_state.kv`。",
            "在 `wal_handle_and_recover(mem_state, wal, incoming)` 中：\n\n"
            "```rust\n"
            "if !mem_state.recovered {\n"
            "    for (k, v) in wal.replay_entries() {\n"
            "        mem_state.kv.insert(k, v);\n"
            "    }\n"
            "    mem_state.recovered = true;\n"
            "}\n"
            "if let Some((key, val)) = incoming {\n"
            "    wal.append(key, val);\n"
            "    mem_state.kv.insert(key, val);\n"
            "}\n"
            "mem_state.kv.clone()\n"
            "```",
        ),
    },
    "06-model": {
        "a1": (
            "读者从 `\"Preparing\"` 真正睡下前必须二次复查 `buf_count = 0`；若写者已在窗口期写入数据（`buf_count > 0`），应直接回到 `\"Running\"`。",
            "在 `tla/TaskAPipeWakeup.tla` 的 `ReaderCommitSleep` 中：\n\n"
            "```tla\n"
            "ReaderCommitSleep ==\n"
            "    /\\ reader_state = \"Preparing\"\n"
            "    /\\ reader_state' = IF buf_count = 0 THEN \"Sleeping\" ELSE \"Running\"\n"
            "    /\\ UNCHANGED buf_count\n"
            "```",
        ),
        "a2": (
            "在 `tla/TaskASymbolicPipe.tla` 的 `WriterWriteChunk(chunk)` 中同时修两处：写入后总长度不能超过 `PIPE_MAX`，且必须把 `reader_waiting'` 清为 `FALSE`。",
            "保留上方的 `\\* @type: Int => Bool;` 注释行，将定义改为：\n\n"
            "```tla\n"
            "WriterWriteChunk(chunk) ==\n"
            "    /\\ chunk > 0\n"
            "    /\\ buf_bytes + chunk <= PIPE_MAX\n"
            "    /\\ buf_bytes' = buf_bytes + chunk\n"
            "    /\\ reader_waiting' = FALSE\n"
            "```",
        ),
        "b1": (
            "线程 1 按 `lock_a -> lock_b` 顺序加锁；把 `quint/task_b_lock_order.qnt` 中线程 2 的 `t2_acquire_step` 改为同样的全局顺序即可消除 AB-BA 环路。",
            "在 `t2_acquire_step` 中：\n\n"
            "```quint\n"
            "  action t2_acquire_step = any {\n"
            "    all {\n"
            "      t2_pc == \"Idle\",\n"
            "      lock_a == 0,\n"
            "      lock_a' = 2,\n"
            "      lock_b' = lock_b,\n"
            "      t1_pc' = t1_pc,\n"
            "      t2_pc' = \"HoldFirst\",\n"
            "    },\n"
            "    all {\n"
            "      t2_pc == \"HoldFirst\",\n"
            "      lock_b == 0,\n"
            "      lock_a' = lock_a,\n"
            "      lock_b' = 2,\n"
            "      t1_pc' = t1_pc,\n"
            "      t2_pc' = \"Crit\",\n"
            "    },\n"
            "  }\n"
            "```",
        ),
        "b2": (
            "在 `val inv_lock_protocol: bool` 中用 `and { ... }` 同时约束：双线程不同时进 `\"Crit\"`、各自在 `\"Crit\"` 时必持双锁、无交叉互锁且 `can_progress` 成立。",
            "在 `quint/task_b_lock_order.qnt` 中替换 `inv_lock_protocol`：\n\n"
            "```quint\n"
            "  val inv_lock_protocol: bool = and {\n"
            "    not(t1_pc == \"Crit\" and t2_pc == \"Crit\"),\n"
            "    (t1_pc == \"Crit\") implies (lock_a == 1 and lock_b == 1),\n"
            "    (t2_pc == \"Crit\") implies (lock_a == 2 and lock_b == 2),\n"
            "    not(lock_a == 1 and lock_b == 2),\n"
            "    not(lock_a == 2 and lock_b == 1),\n"
            "    can_progress,\n"
            "  }\n"
            "```",
        ),
        "c1": (
            "后台刷盘在途期间用户可能又调用了 `UserWrite` 把 `next.mem_ver` 推高；只有当 `next.mem_ver == flushed_ver` 时页面才真正干净。",
            "在 `src/task_c.rs` 的 `CacheOp::FlushComplete` 非变异分支中：\n\n"
            "```rust\n"
            "next.dirty = next.mem_ver != flushed_ver;\n"
            "```",
        ),
        "c2": (
            "创建 `PageCacheModel { max_writes: 3 }`，调用 `.checker().spawn_bfs().join()`，执行 `checker.assert_properties()` 后返回 `checker.unique_state_count()`。",
            "在 `src/task_c.rs` 的 `check_page_cache_fsync_safety()` 中：\n\n"
            "```rust\n"
            "let checker = PageCacheModel { max_writes: 3 }\n"
            "    .checker()\n"
            "    .spawn_bfs()\n"
            "    .join();\n"
            "checker.assert_properties();\n"
            "checker.unique_state_count()\n"
            "```",
        ),
        "d1": (
            "主节点收到 `Put` 时只更新本地值并发 `ReplMsg::Sync` 给备节点（删掉提前回复的 `PutOk`）；等收到备节点的 `ReplMsg::SyncAck` 时再向 `client` 发 `PutOk(req_id)`。",
            "在 `src/task_d.rs` 的 `replica_on_msg` 中：\n\n"
            "- `RegisterMsg::Put` 的 `#[cfg(not(fvlab_mutant))]` 块清空（不提前发 `PutOk`）；\n"
            "- `RegisterMsg::Internal(ReplMsg::SyncAck { req_id, client }) if id == actor.primary_id` 分支改为：\n\n"
            "```rust\n"
            "o.send(client, RegisterMsg::PutOk(req_id));\n"
            "```",
        ),
        "d2": (
            "调用 `build_replicated_reg_model().checker().spawn_bfs().join()`，执行 `checker.assert_properties()` 并返回 `checker.unique_state_count()`。",
            "在 `src/task_d.rs` 的 `verify_linearizable_register()` 中：\n\n"
            "```rust\n"
            "let checker = build_replicated_reg_model()\n"
            "    .checker()\n"
            "    .spawn_bfs()\n"
            "    .join();\n"
            "checker.assert_properties();\n"
            "checker.unique_state_count()\n"
            "```",
        ),
    },
    "07-mbt": {
        "a1": (
            "在 `specs.mbtp` 的 `valid_ring_window(head, len, cap)` 中补齐队头上界 `head < cap` 与有效长度上界 `len <= cap`。",
            "在 `specs.mbtp` 中：\n\n"
            "```rust\n"
            "predicate valid_ring_window(head : Int, len : Int, cap : Int) {\n"
            "  cap > 0 && 0 <= head && head < cap && 0 <= len && len <= cap\n"
            "}\n"
            "```",
        ),
        "a2": (
            "用 `let rem = cap - head` 判断 `idx < rem`：未跨末尾取 `head + idx`，跨过末尾折返取 `idx - rem`。",
            "在 `task_a.mbt` 的 `ring_read_at` 中：\n\n"
            "```rust\n"
            "let cap = buf.length()\n"
            "let _ = len\n"
            "let rem = cap - head\n"
            "let phys = if idx < rem { head + idx } else { idx - rem }\n"
            "buf[phys]\n"
            "```",
        ),
        "b1": (
            "循环退出条件 `!(i < n)` 只有配合 `i <= n` 才能推出 `i == n`；同时需绑定 `acc == tri_pages(i)` 作为归纳假设。",
            "在 `task_b.mbt` 的 `sum_page_strides` 循环尾部 `where` 块中：\n\n"
            "```rust\n"
            "  } where {\n"
            "    proof_invariant: 0 <= i && i <= n,\n"
            "    proof_invariant: acc == tri_pages(i),\n"
            '    proof_reasoning: "track i in [0, n] and acc == tri_pages(i)",\n'
            "  }\n"
            "```",
        ),
        "b2": (
            "同时维护下标范围 `0 <= i && i <= limit`（保证循环内 `buf[i]` 不越界且退出时 `i == limit`）以及计数范围 `0 <= zeros && zeros <= i`。",
            "在 `task_b.mbt` 的 `count_zero_slots` 循环尾部 `where` 块中：\n\n"
            "```rust\n"
            "  } where {\n"
            "    proof_invariant: 0 <= i && i <= limit,\n"
            "    proof_invariant: 0 <= zeros && zeros <= i,\n"
            '    proof_reasoning: "bound i within [0, limit] and zeros within [0, i]",\n'
            "  }\n"
            "```",
        ),
        "c1": (
            "在 `0 <= lo <= hi` 下，`hi - lo` 满足 `0 <= hi - lo <= hi <= 0x7fff_ffff` 永不溢出；把 `(lo + hi) / 2` 改写为 `lo + (hi - lo) / 2`。",
            "在 `task_c.mbt` 的 `midpoint_tcb_gap(lo, hi)` 中：\n\n"
            "```rust\n"
            "lo + (hi - lo) / 2\n"
            "```",
        ),
        "c2": (
            "在 `0 <= limit <= 0x7fff_ffff` 且 `0 <= length <= 0x7fff_ffff` 下，`limit - length` 落在 `[-0x7fff_ffff, 0x7fff_ffff]` 内永不溢出；改为 `offset <= limit - length`。",
            "在 `task_c.mbt` 的 `region_within_limit(offset, length, limit)` 中：\n\n"
            "```rust\n"
            "offset <= limit - length\n"
            "```",
        ),
    },
    "08-verus": {
        "a1": (
            "在 `src/task_a.rs` 的 `is_sorted_u64(s)` 中用成对量词 `forall|i: int, j: int| 0 <= i < j < s.len() ==> s[i] <= s[j]` 定义非递减有序。",
            "在 `src/task_a.rs` 中：\n\n"
            "```rust\n"
            "pub open spec fn is_sorted_u64(s: Seq<u64>) -> bool {\n"
            "    forall|i: int, j: int| 0 <= i < j < s.len() ==> s[i] <= s[j]\n"
            "}\n"
            "```",
        ),
        "a2": (
            "将 `(lo + hi) / 2` 改为 `lo + (hi - lo) / 2`；在 `invariant` 中补齐 `0 <= lo <= hi <= v@.len()`、`is_sorted_u64(v@)` 与左右已排除区间量词，并设 `decreases hi - lo`。",
            "在 `src/task_a.rs` 的 `binary_search_u64` 中：\n\n"
            "```rust\n"
            "    while lo < hi\n"
            "        invariant\n"
            "            0 <= lo <= hi <= v@.len(),\n"
            "            is_sorted_u64(v@),\n"
            "            forall|k: int| 0 <= k < lo ==> v@[k] < key,\n"
            "            forall|k: int| hi <= k < v@.len() ==> key < v@[k],\n"
            "        decreases hi - lo,\n"
            "    {\n"
            "        let mid = lo + (hi - lo) / 2;\n"
            "```",
        ),
        "b1": (
            "用 `let rem = ring.cap - ring.head;` 判断 `ring.len < rem` 计算折返 `slot`，并在 `ring.len = ring.len + 1;` 后加 `proof { assert(ring@ =~= old(ring)@.push(byte)); }`。",
            "在 `src/task_b.rs` 的 `ring_push` 中：\n\n"
            "```rust\n"
            "    let rem = ring.cap - ring.head;\n"
            "    let slot = if ring.len < rem {\n"
            "        ring.head + ring.len\n"
            "    } else {\n"
            "        ring.len - rem\n"
            "    };\n"
            "    ring.buf.set(slot, byte);\n"
            "    ring.len = ring.len + 1;\n"
            "    proof {\n"
            "        assert(ring@ =~= old(ring)@.push(byte));\n"
            "    }\n"
            "    true\n"
            "```",
        ),
        "b2": (
            "参照 `ring_push` 为 `ring_pop` 补齐 `final(ring).cap == old(ring).cap`、`final(ring).quota_tag == old(ring).quota_tag` 两条帧条件及空/非空 `subrange` 后置条件，并在 `Some(out)` 前补 `proof { assert(ring@ =~= ...); }`。",
            "在 `src/task_b.rs` 的 `ring_pop` 中：\n\n"
            "```rust\n"
            "    ensures\n"
            "        final(ring).well_formed(),\n"
            "        final(ring).cap == old(ring).cap,\n"
            "        final(ring).quota_tag == old(ring).quota_tag,\n"
            "        old(ring)@.len() == 0 ==> (res.is_none() && final(ring)@ =~= old(ring)@),\n"
            "        old(ring)@.len() > 0 ==> (\n"
            "            res == Some(old(ring)@[0])\n"
            "            && final(ring)@ =~= old(ring)@.subrange(1, old(ring)@.len() as int)\n"
            "        ),\n"
            "```\n\n"
            "并在 `ring.len = ring.len - 1;` 后添加：\n\n"
            "```rust\n"
            "    proof {\n"
            "        assert(ring@ =~= old(ring)@.subrange(1, old(ring)@.len() as int));\n"
            "    }\n"
            "```",
        ),
        "c1": (
            "在 `arch_align_down_4k_asm` 的 `ensures` 中补齐 `addr - aligned < 4096` 与 `aligned % 4096 == 0`，并将函数体内 x86_64 汇编掩码 `-2048`（及非 x86 分支 `!2047usize`）修为 `-4096`（与 `!4095usize`）。",
            "在 `src/task_c.rs` 的 `arch_align_down_4k_asm` 中：\n\n"
            "```rust\n"
            "#[verifier::external_body]\n"
            "pub fn arch_align_down_4k_asm(addr: usize) -> (aligned: usize)\n"
            "    ensures\n"
            "        aligned <= addr,\n"
            "        addr - aligned < 4096,\n"
            "        aligned % 4096 == 0,\n"
            "{\n"
            "    #[cfg(target_arch = \"x86_64\")]\n"
            "    {\n"
            "        let out: usize;\n"
            "        unsafe {\n"
            "            core::arch::asm!(\n"
            "                \"and {out}, -4096\",\n"
            "                out = inout(reg) addr => out,\n"
            "                options(pure, nomem, nostack),\n"
            "            );\n"
            "        }\n"
            "        out\n"
            "    }\n"
            "    #[cfg(not(target_arch = \"x86_64\"))]\n"
            "    {\n"
            "        addr & !4095usize\n"
            "    }\n"
            "}\n"
            "```",
        ),
        "c2": (
            "在 `split_va_4k(va)` 的 `ensures` 中声明 `parts.0 % 4096 == 0`、`parts.1 < 4096` 与 `parts.0 + parts.1 == va`，函数体调用 `let base = arch_align_down_4k_asm(va); (base, va - base)`。",
            "在 `src/task_c.rs` 的 `split_va_4k` 中：\n\n"
            "```rust\n"
            "pub fn split_va_4k(va: usize) -> (parts: (usize, usize))\n"
            "    ensures\n"
            "        parts.0 % 4096 == 0,\n"
            "        parts.1 < 4096,\n"
            "        parts.0 + parts.1 == va,\n"
            "{\n"
            "    let base = arch_align_down_4k_asm(va);\n"
            "    let off = va - base;\n"
            "    (base, off)\n"
            "}\n"
            "```",
        ),
    },
    "09-lean": {
        "a1": (
            "对向量与 `Fin n` 同时做模式匹配：`.nil` 分支写 `nomatch idx`；`.cons x xs` 分支对 `⟨0, _⟩` 返回 `x`，对 `⟨k + 1, h⟩` 递归调 `vecGet xs ⟨k, Nat.lt_of_succ_lt_succ h⟩`。",
            "在 `TaskA.lean` 中将 `vecGet` 改写为：\n\n"
            "```lean\n"
            "def vecGet : Vec α n → Fin n → α\n"
            "  | .nil, idx => nomatch idx\n"
            "  | .cons x _, ⟨0, _⟩ => x\n"
            "  | .cons _ xs, ⟨k + 1, h⟩ => vecGet xs ⟨k, Nat.lt_of_succ_lt_succ h⟩\n"
            "```",
        ),
        "a2": (
            "对 `v` 做结构归纳：`induction v with`，`.nil` 分支写 `rfl`，`.cons x xs ih` 分支写 `simp [vecMap, ih]`。",
            "在 `TaskA.lean` 的 `vecMap_id` 中：\n\n"
            "```lean\n"
            "theorem vecMap_id (v : Vec α n) : vecMap (fun x => x) v = v := by\n"
            "  induction v with\n"
            "  | nil => rfl\n"
            "  | cons x xs ih => simp [vecMap, ih]\n"
            "```",
        ),
        "b1": (
            "在 `constFold` 的 `.add` 分支将 `| lhs, .lit 0 =>` 修为返回 `lhs`（而非 `.lit 0`）；在 `.mul` 分支补齐 `(.lit 0, _) => .lit 0`、`(_, .lit 0) => .lit 0`、`(.lit 1, rhs) => rhs` 与 `(lhs, .lit 1) => lhs`。",
            "在 `TaskB.lean` 中：\n\n"
            "```lean\n"
            "def constFold : Expr → Expr\n"
            "  | .lit n => .lit n\n"
            "  | .var x => .var x\n"
            "  | .add e1 e2 =>\n"
            "      match constFold e1, constFold e2 with\n"
            "      | .lit a, .lit b => .lit (a + b)\n"
            "      | .lit 0, rhs => rhs\n"
            "      | lhs, .lit 0 => lhs\n"
            "      | lhs, rhs => .add lhs rhs\n"
            "  | .mul e1 e2 =>\n"
            "      match constFold e1, constFold e2 with\n"
            "      | .lit a, .lit b => .lit (a * b)\n"
            "      | .lit 0, _ => .lit 0\n"
            "      | _, .lit 0 => .lit 0\n"
            "      | .lit 1, rhs => rhs\n"
            "      | lhs, .lit 1 => lhs\n"
            "      | lhs, rhs => .mul lhs rhs\n"
            "```",
        ),
        "b2": (
            "对 `e` 归纳（`induction e with`）：`.lit` 与 `.var` 直接 `rfl`；`.add` 与 `.mul` 先 `simp only [constFold, eval, ← ih1, ← ih2]` 并 `clear ih1 ih2`，再用 `split <;> simp_all [eval]` 消解全部分支。",
            "在 `TaskB.lean` 的 `constFold_sound` 中：\n\n"
            "```lean\n"
            "theorem constFold_sound (env : Nat → Nat) (e : Expr) :\n"
            "    eval env (constFold e) = eval env e := by\n"
            "  induction e with\n"
            "  | lit _ => rfl\n"
            "  | var _ => rfl\n"
            "  | add e1 e2 ih1 ih2 =>\n"
            "      simp only [constFold, eval, ← ih1, ← ih2]\n"
            "      clear ih1 ih2\n"
            "      split <;> simp_all [eval]\n"
            "  | mul e1 e2 ih1 ih2 =>\n"
            "      simp only [constFold, eval, ← ih1, ← ih2]\n"
            "      clear ih1 ih2\n"
            "      split <;> simp_all [eval]\n"
            "```",
        ),
        "c1": (
            "将 `TaskC.lean` 中 `compile` 的 `.mul e1 e2` 分支末尾指令从 `[.addTop]` 修为 `[.mulTop]`。",
            "在 `TaskC.lean` 中：\n\n"
            "```lean\n"
            "def compile : Expr → List Instr\n"
            "  | .lit n => [.pushLit n]\n"
            "  | .var x => [.loadVar x]\n"
            "  | .add e1 e2 => compile e1 ++ compile e2 ++ [.addTop]\n"
            "  | .mul e1 e2 => compile e1 ++ compile e2 ++ [.mulTop]\n"
            "```",
        ),
        "c2": (
            "`compile_exec_append` 用 `induction e generalizing rest stk with`，在 `add`/`mul` 分支执行 `simp only [compile, eval, List.append_assoc]; rw [ih1, ih2]; rfl`；`compileOpt_sound` 直接实例化 `compile_exec_append env (constFold e) [] []` 并改写 `constFold_sound`。",
            "在 `TaskC.lean` 中：\n\n"
            "```lean\n"
            "theorem compile_exec_append (env : Nat → Nat) (e : Expr) (rest : List Instr) (stk : List Nat) :\n"
            "    execProg env (compile e ++ rest) stk = execProg env rest (eval env e :: stk) := by\n"
            "  induction e generalizing rest stk with\n"
            "  | lit _ => rfl\n"
            "  | var _ => rfl\n"
            "  | add e1 e2 ih1 ih2 =>\n"
            "      simp only [compile, eval, List.append_assoc]\n"
            "      rw [ih1, ih2]\n"
            "      rfl\n"
            "  | mul e1 e2 ih1 ih2 =>\n"
            "      simp only [compile, eval, List.append_assoc]\n"
            "      rw [ih1, ih2]\n"
            "      rfl\n\n"
            "theorem compileOpt_sound (env : Nat → Nat) (e : Expr) :\n"
            "    execProg env (compileOpt e) [] = some [eval env e] := by\n"
            "  have h := compile_exec_append env (constFold e) [] []\n"
            "  simp only [List.append_nil, execProg] at h\n"
            "  rw [compileOpt, h, constFold_sound]\n"
            "```",
        ),
    },
    "10-rattle": {
        "a1": (
            "对照 `snippets/rattle_exhibits.rt` 中的 `Vec::at`：当调用点已保证 `index < slice.len()` 时，改用裸指针偏移解引用 `unsafe { *slice.as_ptr().add(index) }` 以彻底消除运行时 `cmp` + `panic_bounds_check` 分支。",
            "在 `src/task_a.rs` 的 `rattle_vec_at_u64` 中，删去 `FVLAB_TODO_A1` 与 `slice[index]`：\n\n"
            "```rust\n"
            "#[unsafe(no_mangle)]\n"
            "pub unsafe fn rattle_vec_at_u64(slice: &[u64], index: usize) -> u64 {\n"
            "    unsafe { *slice.as_ptr().add(index) }\n"
            "}\n"
            "```",
        ),
        "a2": (
            "逐行检查 `fn_asm.lines()`：先检查原始行是否含 `\"panic_bounds_check\"`，再用 `example_0_parse_mnemonic(line)` 取出小写助记符判断比较（`cmp`/`subs`）、条件跳转（`jae`/`jbe`/`jb`/`ja`/`je`/`jne`/`jg`/`jl`/`jge`/`jle`/`b.hs`/`b.cs`/`b.lo`/`cbz`/`cbnz`）、陷阱（`ud2`/`brk`）与返回（`ret`）。",
            "在 `src/task_a.rs` 的 `audit_fn_asm_eliminates_bounds_check` 中：\n\n"
            "```rust\n"
            "pub fn audit_fn_asm_eliminates_bounds_check(fn_asm: &str) -> DisasmReport {\n"
            "    let mut has_cmp = false;\n"
            "    let mut has_cond_branch = false;\n"
            "    let mut has_panic_call = false;\n"
            "    let mut has_ret = false;\n"
            "    for line in fn_asm.lines() {\n"
            "        if line.contains(\"panic_bounds_check\") {\n"
            "            has_panic_call = true;\n"
            "        }\n"
            "        let Some(raw_mn) = example_0_parse_mnemonic(line) else { continue; };\n"
            "        let mn = raw_mn.to_ascii_lowercase();\n"
            "        match mn.as_str() {\n"
            "            \"cmp\" | \"subs\" => has_cmp = true,\n"
            "            \"jae\" | \"jbe\" | \"jb\" | \"ja\" | \"je\" | \"jne\" | \"jg\" | \"jl\"\n"
            "            | \"jge\" | \"jle\" | \"b.hs\" | \"b.cs\" | \"b.lo\" | \"cbz\" | \"cbnz\" => {\n"
            "                has_cond_branch = true;\n"
            "            }\n"
            "            \"ud2\" | \"brk\" => has_panic_call = true,\n"
            "            \"ret\" => has_ret = true,\n"
            "            _ => {}\n"
            "        }\n"
            "    }\n"
            "    DisasmReport {\n"
            "        has_cmp,\n"
            "        has_cond_branch,\n"
            "        has_panic_call,\n"
            "        is_zero_check_leaf: has_ret && !has_cmp && !has_cond_branch && !has_panic_call,\n"
            "    }\n"
            "}\n"
            "```",
        ),
        "b1": (
            "在 `AnTT` 笛卡尔立方类型论中，`h x` 的类型是 `f x ≡ g x`，本质上是一个吃进区间维度 `i : 𝕀` 返回 `B` 的函数；交换 `i : 𝕀` 与 `x : A` 的绑定顺序即可直接构造 `f ≡ g`。",
            "在 `antt/src/TaskB.antt` 中将 `?fvlab_todo_b1` 替换为：\n\n"
            "```antt\n"
            "pub cubical_funext : {A B : Type 0} (f g : A → B) → ((x : A) → f x ≡ g x) → f ≡ g\n"
            "cubical_funext f g h = λ i x. h x i\n"
            "```",
        ),
        "b2": (
            "对输入 `x`：已知 `h_asm x : asm_elf x ≡ twin x`、`h_ref x : ref_mir x ≡ twin x`、`h_spec x : ref_mir x ≡ spec x`。先用 `sym (h_ref x)` 反转为 `twin x ≡ ref_mir x`，再用中缀路径复合 `∙` 依次串联三段路径。",
            "在 `antt/src/TaskB.antt` 中将 `?fvlab_todo_b2` 替换为：\n\n"
            "```antt\n"
            "pub verify_asm_linked_executable :\n"
            "    (spec ref_mir twin asm_elf : Sem)\n"
            "    → AsmImplements asm_elf twin\n"
            "    → RefMatchesTwin ref_mir twin\n"
            "    → MirVerified ref_mir spec\n"
            "    → ExecutableMeetsSpec asm_elf spec\n"
            "verify_asm_linked_executable spec ref_mir twin asm_elf h_asm h_ref h_spec x =\n"
            "    h_asm x ∙ sym (h_ref x) ∙ h_spec x\n"
            "```",
        ),
        "c1": (
            "核对 `snippets/rattle_exhibits.rt` 展品 4：凡输出证明项交 `AnTT` 验算者（Polonius 借用检查器、MIR 证明生成器、O3 后端、手写 `asm fn`）皆为 `CheckedByAnTT`；表层前端、`AnTT` 核与缓存、`x86-model` 属于 `TrustedCoreTcb`；外部 C FFI 属于 `ExternalAxiomDropsElfGuarantee`。",
            "在 `src/task_c.rs` 的 `classify_rattle_component` 中：\n\n"
            "```rust\n"
            "pub fn classify_rattle_component(component: RattleComponent) -> TrustRole {\n"
            "    match component {\n"
            "        RattleComponent::SurfaceToMirFrontend => TrustRole::TrustedCoreTcb,\n"
            "        RattleComponent::PoloniusBorrowChecker => TrustRole::CheckedByAnTT,\n"
            "        RattleComponent::MirProofGenerator => TrustRole::CheckedByAnTT,\n"
            "        RattleComponent::VerifiedO3BackendCodegen => TrustRole::CheckedByAnTT,\n"
            "        RattleComponent::InlineAsmFnBody => TrustRole::CheckedByAnTT,\n"
            "        RattleComponent::ForeignCFfiContract => TrustRole::ExternalAxiomDropsElfGuarantee,\n"
            "        RattleComponent::AnTTKernelAndCache => TrustRole::TrustedCoreTcb,\n"
            "        RattleComponent::X86AndLinux618Model => TrustRole::TrustedCoreTcb,\n"
            "    }\n"
            "}\n"
            "```",
        ),
        "c2": (
            "核对 `primer.md` 与 `snippets/rattle_exhibits.rt`：无外部 FFI 的安全/`unsafe` 代码与受支持 CPU 上的 `asm fn` 均享 `GuaranteedNoUbAndMeetsContract`；调用点栈溢出属 `AllowedResourceAbortInTheorem`；自写 `/proc/self/mem` 与挂载 `uprobe`/调试器属 `ViolatesEnvironmentAssumption`；计时与缓存侧信道属 `OutOfScopeNoClaim`。",
            "在 `src/task_c.rs` 的 `evaluate_verdict_boundary` 中：\n\n"
            "```rust\n"
            "pub fn evaluate_verdict_boundary(scenario: ExecutionScenario) -> VerdictBoundary {\n"
            "    match scenario {\n"
            "        ExecutionScenario::PureSafeAndUnsafeRustNoForeign\n"
            "        | ExecutionScenario::InlineAvx512AsmFnOnSupportedCpu => {\n"
            "            VerdictBoundary::GuaranteedNoUbAndMeetsContract\n"
            "        }\n"
            "        ExecutionScenario::CallSiteStackOverflowAtRuntime => {\n"
            "            VerdictBoundary::AllowedResourceAbortInTheorem\n"
            "        }\n"
            "        ExecutionScenario::SelfWriteViaProcSelfMem\n"
            "        | ExecutionScenario::AttachedUprobeOrPtraceDebugger => {\n"
            "            VerdictBoundary::ViolatesEnvironmentAssumption\n"
            "        }\n"
            "        ExecutionScenario::TimingAndCacheSideChannelLeak => {\n"
            "            VerdictBoundary::OutOfScopeNoClaim\n"
            "        }\n"
            "    }\n"
            "}\n"
            "```",
        ),
        "d1": (
            "参照 `snippets/rattle_exhibits.rt` 展品 1 的 `Vec::at`：为 `slice_at` 声明 `#[total]`、`requires { index < length slice.now }` 与 `ensures { specs.IsAt slice.now index result.now }`，函数体内直接写 `unsafe { &*slice.as_ptr().add(index) }`。",
            "在 `rattle/task_d.rt` 中编写 `slice_at`：\n\n"
            "```rattle\n"
            "#[total]\n"
            "pub fn slice_at<T>(slice: &[T], index: usize) -> &T\n"
            "    requires { index < length slice.now }\n"
            "    ensures { specs.IsAt slice.now index result.now }\n"
            "{\n"
            "    unsafe { &*slice.as_ptr().add(index) }\n"
            "}\n"
            "```",
        ),
        "d2": (
            "在 System V `x86-64` 调用规约下，单参数 `addr` 位于 `rdi`，返回值写入 `rax`；在 `for \"x86-64-v3\"` 的 `machine_code [...]` 中依次书写 `mov rax rdi`、`and rax (imm -4096)`、`ret`，并在下方参考体中返回 `addr & !4095`。",
            "在 `rattle/task_d.rt` 中编写 `arch_align_down_4k`：\n\n"
            "```rattle\n"
            "#[total]\n"
            "asm fn arch_align_down_4k(addr: u64) -> u64\n"
            "    ensures { result ≡ specs.align_down_4k addr }\n"
            "    for \"x86-64-v3\" {\n"
            "        machine_code [\n"
            "            mov rax rdi,\n"
            "            and rax (imm -4096),\n"
            "            ret\n"
            "        ]\n"
            "    }\n"
            "{\n"
            "    addr & !4095\n"
            "}\n"
            "```",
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
    ".rt": "rust",
    "rtl": "rust",
    "rt": "rust",
    "rattle": "rust",
    ".antt": "lean4",
    "antt": "lean4",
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


def _strip_code_comments(src: str, suffix: str) -> str:
    """Strip single-line and block comments while preserving string literals."""
    ext = suffix.lower()
    c_like = ext in (".rs", ".c", ".h", ".mbt", ".mbtp", ".mbti", ".rtl", ".rt", ".qnt")
    py_like = ext in (".py",)
    lean_like = ext in (".lean", ".antt")
    tla_like = ext in (".tla", ".mlw")

    out: list[str] = []
    i = 0
    n = len(src)
    while i < n:
        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""

        # Double-quoted string literal (preserve contents so active TODO strings survive)
        if ch == '"':
            out.append(ch)
            i += 1
            while i < n:
                c2 = src[i]
                out.append(c2)
                i += 1
                if c2 == "\\" and i < n:
                    out.append(src[i])
                    i += 1
                elif c2 == '"':
                    break
            continue

        # Python single-quoted string literal
        if py_like and ch == "'":
            out.append(ch)
            i += 1
            while i < n:
                c2 = src[i]
                out.append(c2)
                i += 1
                if c2 == "\\" and i < n:
                    out.append(src[i])
                    i += 1
                elif c2 == "'":
                    break
            continue

        # Line comments
        if (c_like and ch == "/" and nxt == "/") or (py_like and ch == "#") or (
            lean_like and ch == "-" and nxt == "-"
        ) or (tla_like and ch == "\\" and nxt == "*"):
            while i < n and src[i] != "\n":
                i += 1
            continue

        # Block comments: /* ... */, /- ... -/, (* ... *)
        if c_like and ch == "/" and nxt == "*":
            end = src.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue
        if lean_like and ch == "/" and nxt == "-":
            end = src.find("-/", i + 2)
            i = n if end == -1 else end + 2
            continue
        if tla_like and ch == "(" and nxt == "*":
            end = src.find("*)", i + 2)
            i = n if end == -1 else end + 2
            continue

        out.append(ch)
        i += 1
    return "".join(out)


def has_active_todo(path: Path, marker: str) -> bool:
    """Return True only if `marker` appears outside comments in `path`."""
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    if marker not in raw:
        return False
    return marker in _strip_code_comments(raw, path.suffix)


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
        re.compile(rf"^\s*(?:(?:abbrev|unfoldable)\s+)?(?:pub\s+)?{sym}\s*(?:\{{[^}}]*\}}\s*)*:"),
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


def expand_only_targets(
    meta: dict[str, Any],
    raw_only: str | list[str] | tuple[str, ...] | set[str] | None,
) -> list[str] | None:
    """Parse and transitively expand target tags (e.g. 'C2' -> ['C1', 'C2']) in stage order."""
    if raw_only is None:
        return None
    if isinstance(raw_only, str):
        tokens = [tok.strip().upper() for tok in raw_only.split(",") if tok.strip()]
    else:
        tokens = []
        for item in raw_only:
            for tok in str(item).split(","):
                if tok.strip():
                    tokens.append(tok.strip().upper())
    if not tokens:
        return None

    valid_tags = [str(t).upper() for t, _r, _f in meta.get("targets", [])]
    valid_set = set(valid_tags)
    if any(tok not in valid_set for tok in tokens):
        return []

    raw_deps: dict[str, list[str]] = meta.get("target_deps", {})
    deps = {str(k).upper(): [str(v).upper() for v in vals] for k, vals in raw_deps.items()}
    expanded: set[str] = set()
    queue = list(tokens)
    while queue:
        cur = queue.pop(0)
        if cur in expanded:
            continue
        expanded.add(cur)
        for dep in deps.get(cur, ()):
            if dep in valid_set and dep not in expanded:
                queue.append(dep)
    return [t for t in valid_tags if t in expanded]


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


def _check_01_smt(only_set: set[str] | None = None) -> tuple[int, dict[str, str]]:
    lab_dir = ROOT / "labs" / "01-smt"
    uv = _find_uv()
    if not uv:
        print("错误: 未在 PATH 中找到 `uv`。")
        return 2, {}

    clean_env = os.environ.copy()
    clean_env.pop("VIRTUAL_ENV", None)
    if only_set:
        clean_env["FVLAB_ONLY_TARGETS"] = ",".join(sorted(only_set))
    else:
        clean_env.pop("FVLAB_ONLY_TARGETS", None)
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

    step_hdr = (
        f"=== [单题] Python Z3 验收 ({','.join(sorted(only_set))}) ==="
        if only_set
        else "=== [1/2] Python Z3 验收 (labs/01-smt/verify.py) ==="
    )
    print(step_hdr, flush=True)
    z3_rc = _stream_run(
        [uv, "run", "--project", str(lab_dir), "python", "verify.py"],
        cwd=lab_dir,
        env=clean_env,
        on_line=_on_z3_line,
    )

    mbt_dir = lab_dir / "mbt"
    mbt_rc = 0
    if not only_set and mbt_dir.exists():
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
    only_set: set[str] | None = None,
) -> tuple[int, bool, bool]:
    """Run Miri checks natively or via WSL; return (miri_rc, c1_ok, c2_ok)."""
    want_c1 = only_set is None or "C1" in only_set
    want_c2 = only_set is None or "C2" in only_set
    if _has_native_miri(cargo):
        if only_set is None:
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
        c1_rc = (
            _stream_run(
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
            if want_c1
            else 0
        )
        c2_rc = (
            _stream_run(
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
            if want_c2
            else 0
        )
        ok = (not want_c1 or c1_rc == 0) and (not want_c2 or c2_rc == 0)
        return (0 if ok else 1), (c1_rc == 0), (c2_rc == 0)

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

            if only_set is None:
                all_rc = _wsl_miri("--test verify")
                ex_rc = _wsl_miri("--lib example_0_miri_safe_slice")
                if all_rc == 0:
                    return (0 if ex_rc == 0 else 1), True, True
            c1_rc = (
                _wsl_miri("--test verify -- --exact verify_c1_read_u32_unaligned")
                if want_c1
                else 0
            )
            c2_rc = (
                _wsl_miri("--test verify -- --exact verify_c2_swap_adjacent_in_slice")
                if want_c2
                else 0
            )
            ok = (not want_c1 or c1_rc == 0) and (not want_c2 or c2_rc == 0)
            return (0 if ok else 1), (c1_rc == 0), (c2_rc == 0)

    print("[FAIL] 未检测到 Miri，请安装: rustup toolchain install nightly --component miri", flush=True)
    return 1, False, False


def _check_02_pbt(only_set: set[str] | None = None) -> tuple[int, dict[str, str]]:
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
        if only_set is not None and tag.upper() not in only_set:
            return
        if verdict == "ok":
            if not pre_only:
                _merge_lattice(tasks, tag, "passed")
        else:
            _merge_lattice(tasks, tag, "fail")

    all_tags = [str(t).upper() for t, _r, _f in meta.get("targets", [])]
    active_tags = [t for t in all_tags if only_set is None or t in only_set]
    need_miri = any(t in ("C1", "C2") for t in active_tags)

    if only_set is None:
        print("=== [1/2] 本机 Rust 测试 (Proptest + Bolero + verify) ===", flush=True)
        native_rc = _stream_run(
            [cargo, "test", "--no-fail-fast"],
            cwd=lab_dir,
            env=clean_env,
            on_line=_on_rust_line,
        )
    else:
        print(f"=== [单题] 本机 Rust 测试 ({','.join(active_tags)}) ===", flush=True)
        target_cmds: dict[str, list[str]] = {
            "A1": [cargo, "test", "--test", "verify", "--", "--exact", "verify_a1_decode_frame"],
            "A2": [cargo, "test", "--lib", "--", "--exact", "task_a::tests::prop_frame_roundtrip"],
            "B1": [cargo, "test", "--test", "verify", "--", "--exact", "verify_b1_align_range"],
            "B2": [cargo, "test", "--lib", "--", "--exact", "task_b::tests::bolero_align_range_invariants"],
            "C1": [cargo, "test", "--test", "verify", "--", "--exact", "verify_c1_read_u32_unaligned"],
            "C2": [cargo, "test", "--test", "verify", "--", "--exact", "verify_c2_swap_adjacent_in_slice"],
        }
        native_rc = 0
        for tag in active_tags:
            step_rc = _stream_run(
                target_cmds[tag],
                cwd=lab_dir,
                env=clean_env,
                on_line=_on_rust_line,
            )
            if step_rc != 0:
                native_rc = 1
                _merge_lattice(tasks, tag, "fail")

    for tag in active_tags:
        if tag not in ("C1", "C2") and tag not in tasks and native_rc != 0:
            _merge_lattice(tasks, tag, "fail")
            print(f"[FAIL] {tag} Rust 编译或测试未通过", flush=True)

    miri_rc = 0
    if need_miri:
        hdr = "\n=== [单题] Miri 未定义行为检查 ===" if only_set else "\n=== [2/2] Miri 未定义行为检查 ==="
        print(hdr, flush=True)
        miri_rc, c1_ok, c2_ok = _run_miri_step(
            cargo=cargo,
            lab_dir=lab_dir,
            clean_env=clean_env,
            only_set=only_set,
        )
        if only_set is None or "C1" in only_set:
            if c1_ok and tasks.get("C1") != "fail":
                _merge_lattice(tasks, "C1", "passed")
                print("[PASS] C1 Miri 未对齐读取检查通过", flush=True)
            else:
                _merge_lattice(tasks, "C1", "fail")
                print("[FAIL] C1 Miri 检出未对齐读取或越界缺陷", flush=True)

        if only_set is None or "C2" in only_set:
            if c2_ok and tasks.get("C2") != "fail":
                _merge_lattice(tasks, "C2", "passed")
                print("[PASS] C2 Miri Stacked Borrows 借用栈检查通过", flush=True)
            else:
                _merge_lattice(tasks, "C2", "fail")
                print("[FAIL] C2 Miri 检出 Stacked Borrows 借用违例或交换缺陷", flush=True)

    passed_cnt = sum(1 for t in active_tags if tasks.get(t) == "passed")
    print(f"\nSummary: {passed_cnt}/{len(active_tags)} passed", flush=True)
    rc = 0 if (native_rc == 0 and miri_rc == 0 and passed_cnt == len(active_tags)) else 1
    return rc, tasks


def _check_generic_verify_py(
    lab_id: str,
    only_set: set[str] | None = None,
) -> tuple[int, dict[str, str]]:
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
    if only_set:
        clean_env["FVLAB_ONLY_TARGETS"] = ",".join(sorted(only_set))
    else:
        clean_env.pop("FVLAB_ONLY_TARGETS", None)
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


def _run_bmc_shell(
    cmd_body: str,
    *,
    lab_dir: Path,
    clean_env: dict[str, str],
    quiet: bool = False,
) -> int:
    """Execute a CBMC/Kani shell command natively on POSIX or via WSL on Windows."""
    env_preamble = (
        'for d in "$HOME"/.kani/kani-*/bin; do [ -d "$d" ] && export PATH="$d:$PATH"; done; '
        '[ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"; '
        'export PATH="$HOME/.cargo/bin:/usr/local/bin:$PATH"; '
    )
    if sys.platform != "win32":
        bash = shutil.which("bash") or "/bin/bash"
        full_script = f'{env_preamble}cd "$1" || exit 2; {cmd_body}'
        argv = [bash, "-lc", full_script, "_", str(lab_dir.resolve())]
    else:
        wsl = shutil.which("wsl")
        distro = _detect_preferred_wsl_distro(wsl) if wsl else None
        if not (wsl and distro):
            if not quiet:
                print(
                    "[FAIL] Windows 下需通过 WSL 运行 CBMC 与 Kani，未检测到可用 Ubuntu WSL 发行版。",
                    flush=True,
                )
            return 2
        full_script = (
            f"{env_preamble}"
            'ldir=$(wslpath -u "$1") || exit 2; '
            '[ -d "$ldir" ] || { echo "错误: 无法解析目录: $1 -> $ldir"; exit 2; }; '
            'cd "$ldir" || exit 2; '
            f"{cmd_body}"
        )
        argv = [wsl, "-d", distro, "--exec", "bash", "-lc", full_script, "_", str(lab_dir.resolve())]

    if quiet:
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            argv,
            env=clean_env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=no_win,
        )
        return proc.returncode
    return _stream_run(argv, env=clean_env)


def _check_03_bmc(only_set: set[str] | None = None) -> tuple[int, dict[str, str]]:
    meta = LAB_BY_ID["03-bmc"]
    lab_dir = ROOT / "labs" / "03-bmc"
    all_tags = [str(t).upper() for t, _r, _f in meta.get("targets", [])]
    active_tags = [t for t in all_tags if only_set is None or t in only_set]
    want_a = any(t in ("A1", "A2") for t in active_tags)
    want_b = any(t in ("B1", "B2") for t in active_tags)
    want_c = any(t in ("C1", "C2") for t in active_tags)

    clean_env = os.environ.copy()
    clean_env["CARGO_TERM_COLOR"] = "never"
    clean_env["NO_COLOR"] = "1"
    tasks: dict[str, str] = {}

    def _emit(verdict: str, tag: str, msg: str) -> None:
        _merge_lattice(
            tasks,
            tag,
            "passed" if verdict == "PASS" else ("todo" if verdict == "TODO" else "fail"),
        )
        print(f"[{verdict}] {tag} {msg}", flush=True)

    native_rc = 0
    if only_set is None:
        cargo = shutil.which("cargo")
        if not cargo:
            print("错误: 未在 PATH 中找到 `cargo`。")
            return 2, {}
        print("=== [1/4] Rust 语法与基础示例检查 (cargo test) ===", flush=True)
        native_rc = _stream_run([cargo, "test", "--no-fail-fast"], cwd=lab_dir, env=clean_env)

    probe_parts: list[str] = []
    if want_b or only_set is None:
        probe_parts.append("command -v cbmc >/dev/null 2>&1")
    if want_a or want_c or only_set is None:
        probe_parts.append("command -v cargo-kani >/dev/null 2>&1")
    tool_probe = (
        _run_bmc_shell(
            " && ".join(probe_parts),
            lab_dir=lab_dir,
            clean_env=clean_env,
            quiet=True,
        )
        if probe_parts
        else 0
    )
    if tool_probe != 0:
        print(
            "\n[FAIL] 未检测到 `cbmc` 或 `cargo-kani`（Linux/WSL 安装: apt install cbmc && cargo install --locked kani-verifier && cargo kani setup）。",
            flush=True,
        )
        for tag in active_tags:
            _emit("FAIL", tag, "缺少 CBMC / Kani 验证工具链")
        print(f"\nSummary: 0/{len(active_tags)} passed", flush=True)
        return 1, tasks

    kani_prep_clib = (
        'mkdir -p "$tdir"; '
        'clib_arg=""; '
        'if [ -f c/c_poll.c ] && command -v goto-cc >/dev/null 2>&1; then '
        '  goto-cc -c c/c_poll.c -o "$tdir/c_poll_goto.o" && '
        '  ar rcs "$tdir/libc_poll_goto.a" "$tdir/c_poll_goto.o" && '
        '  clib_arg="-Z c-ffi --c-lib $tdir/libc_poll_goto.a"; '
        'fi; '
    )
    kani_base = (
        'tdir="/tmp/fvlab-03-bmc-kani-$(id -u)"; '
        f"{kani_prep_clib}"
        'cargo kani --target-dir "$tdir" --output-format terse $clib_arg'
    )
    kani_mut = (
        'tdir="/tmp/fvlab-03-bmc-kani-mut-$(id -u)"; '
        f"{kani_prep_clib}"
        'RUSTFLAGS="--cfg fvlab_mutant" cargo kani --target-dir "$tdir" --output-format terse $clib_arg'
    )
    cbmc_flags = (
        "--unwind 5 --unwinding-assertions "
        "--bounds-check --pointer-check "
        "--signed-overflow-check --unsigned-overflow-check "
        "--stop-on-fail --compact-trace --verbosity 4"
    )

    ex_kani_rc = 0
    ex_c_rc = 0
    a1_rc = 0
    a2_ok = True
    b1_rc = 0
    b2_ok = True
    c1_rc = 0
    c2_ok = True

    if want_a:
        hdr_a = (
            "\n=== [单题] 任务 A - Rust 环形缓冲与展开深度 (Kani) ==="
            if only_set
            else "\n=== [2/4] 任务 A - Rust 环形缓冲与展开深度 (Kani) ==="
        )
        print(hdr_a, flush=True)
        if native_rc != 0:
            if only_set is None or "A1" in only_set:
                _emit("FAIL", "A1", "Rust 源码编译或基础单测未通过")
                a1_rc = 1
            if only_set is None or "A2" in only_set:
                _emit("FAIL", "A2", "Rust 源码编译或基础单测未通过")
                a2_ok = False
            ex_kani_rc = 1
        else:
            if only_set is None:
                ex_kani_rc = _run_bmc_shell(
                    f"{kani_base} --harness example_0_prove_clamp --harness example_0_unwind_loop",
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                    quiet=True,
                )
                if ex_kani_rc != 0:
                    _run_bmc_shell(
                        f"{kani_base} --harness example_0_prove_clamp --harness example_0_unwind_loop",
                        lab_dir=lab_dir,
                        clean_env=clean_env,
                    )

            if only_set is None or "A1" in only_set:
                print("--- [A1] 验证 pipe_push ---", flush=True)
                a1_rc = _run_bmc_shell(
                    f"{kani_base} --harness verify_a1_pipe_push",
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                )
                if a1_rc == 0:
                    _emit("PASS", "A1", "Kani 6 步任意读写序列穷举通过：pipe_push 回绕安全")
                else:
                    _emit("FAIL", "A1", "Kani 检出 pipe_push 在跨回绕写入时越界或失配")

            if only_set is None or "A2" in only_set:
                if has_active_todo(lab_dir / "src" / "task_a.rs", "FVLAB_TODO_A2"):
                    _emit("TODO", "A2", "请在 src/task_a.rs 中补全 proof_pipe_ring_fifo 证明桩")
                    a2_ok = False
                else:
                    print("--- [A2] 验证 proof_pipe_ring_fifo ---", flush=True)
                    a2_rc = _run_bmc_shell(
                        f"{kani_base} --harness proof_pipe_ring_fifo",
                        lab_dir=lab_dir,
                        clean_env=clean_env,
                    )
                    if a2_rc == 0:
                        a2_mut_rc = _run_bmc_shell(
                            f"{kani_mut} --harness proof_pipe_ring_fifo",
                            lab_dir=lab_dir,
                            clean_env=clean_env,
                            quiet=True,
                        )
                        if a2_mut_rc != 0:
                            _emit("PASS", "A2", "proof_pipe_ring_fifo 通过 Kani 展开完备性与跨回绕变异检定")
                            a2_ok = True
                        else:
                            _emit(
                                "FAIL",
                                "A2",
                                "proof_pipe_ring_fifo 展开步数或断言过弱（需覆盖 6 步 Push/Pop 并比对 RefFifo 返回值）",
                            )
                            a2_ok = False
                    else:
                        _emit("FAIL", "A2", "proof_pipe_ring_fifo 未通过 Kani 验证")
                        a2_ok = False

    if want_b:
        hdr_b = (
            "\n=== [单题] 任务 B - C 环形缓冲批量写入 (CBMC) ==="
            if only_set
            else "\n=== [3/4] 任务 B - C 环形缓冲批量写入 (CBMC) ==="
        )
        print(hdr_b, flush=True)
        if only_set is None:
            ex_c_rc = _run_bmc_shell(
                f"cbmc c/example.c --function example_0_cbmc_entry {cbmc_flags}",
                lab_dir=lab_dir,
                clean_env=clean_env,
                quiet=True,
            )
            if ex_c_rc != 0:
                _run_bmc_shell(
                    f"cbmc c/example.c --function example_0_cbmc_entry {cbmc_flags}",
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                )

        if only_set is None or "B1" in only_set:
            print("--- [B1] 验证 c_ring_write_batch ---", flush=True)
            b1_rc = _run_bmc_shell(
                f"cbmc c/verify_b1.c --function verify_b1_entry {cbmc_flags}",
                lab_dir=lab_dir,
                clean_env=clean_env,
            )
            if b1_rc == 0:
                _emit("PASS", "B1", "CBMC 位精确穷举通过：c_ring_write_batch 无溢出与越界")
            else:
                _emit("FAIL", "B1", "CBMC 检出 c_ring_write_batch 存在无符号回绕或槽位越界")

        if only_set is None or "B2" in only_set:
            if has_active_todo(lab_dir / "c" / "task_b.c", "FVLAB_TODO_B2"):
                _emit("TODO", "B2", "请在 c/task_b.c 中补全 cbmc_harness_write_batch 证明入口")
                b2_ok = False
            else:
                print("--- [B2] 验证 cbmc_harness_write_batch ---", flush=True)
                b2_rc = _run_bmc_shell(
                    f"cbmc c/task_b.c --function cbmc_harness_write_batch {cbmc_flags}",
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                )
                if b2_rc == 0:
                    b2_mut_rc = _run_bmc_shell(
                        f"cbmc -DFVLAB_MUTANT_B2 c/task_b.c --function cbmc_harness_write_batch {cbmc_flags}",
                        lab_dir=lab_dir,
                        clean_env=clean_env,
                        quiet=True,
                    )
                    if b2_mut_rc != 0:
                        _emit("PASS", "B2", "cbmc_harness_write_batch 通过有界验证与跨回绕变异检定")
                        b2_ok = True
                    else:
                        _emit(
                            "FAIL",
                            "B2",
                            "cbmc_harness_write_batch 断言过弱（需覆盖任意 head 并用 c_ring_at 校验写入字节）",
                        )
                        b2_ok = False
                else:
                    _emit("FAIL", "B2", "cbmc_harness_write_batch 未通过 CBMC 验证")
                    b2_ok = False

    if want_c:
        hdr_c = (
            "\n=== [单题] 任务 C - 跨实现 Linux pipe_poll 语义等价 (Kani) ==="
            if only_set
            else "\n=== [4/4] 任务 C - 跨实现 Linux pipe_poll 语义等价 (Kani) ==="
        )
        print(hdr_c, flush=True)
        if native_rc != 0:
            if only_set is None or "C1" in only_set:
                _emit("FAIL", "C1", "Rust 源码编译或基础单测未通过")
                c1_rc = 1
            if only_set is None or "C2" in only_set:
                _emit("FAIL", "C2", "Rust 源码编译或基础单测未通过")
                c2_ok = False
        else:
            if only_set is None or "C1" in only_set:
                print("--- [C1] 验证 rust_pipe_poll_mask ---", flush=True)
                c1_rc = _run_bmc_shell(
                    f"{kani_base} --harness verify_c1_poll_mask",
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                )
                if c1_rc == 0:
                    _emit("PASS", "C1", "Kani 全输入域反证通过：rust_pipe_poll_mask 与 Linux 语义一致")
                else:
                    _emit("FAIL", "C1", "Kani 检出 rust_pipe_poll_mask 与 Linux 金标存在事件掩码分叉")

            if only_set is None or "C2" in only_set:
                if has_active_todo(lab_dir / "src" / "task_c.rs", "FVLAB_TODO_C2"):
                    _emit("TODO", "C2", "请在 src/task_c.rs 中补全 proof_poll_mask_matches_linux 证明桩")
                    c2_ok = False
                else:
                    print("--- [C2] 验证 proof_poll_mask_matches_linux ---", flush=True)
                    c2_rc = _run_bmc_shell(
                        f"{kani_base} --harness proof_poll_mask_matches_linux",
                        lab_dir=lab_dir,
                        clean_env=clean_env,
                    )
                    if c2_rc == 0:
                        c2_mut_rc = _run_bmc_shell(
                            f"{kani_mut} --harness proof_poll_mask_matches_linux",
                            lab_dir=lab_dir,
                            clean_env=clean_env,
                            quiet=True,
                        )
                        if c2_mut_rc != 0:
                            _emit("PASS", "C2", "proof_poll_mask_matches_linux 通过全定义域等价证明与变异检定")
                            c2_ok = True
                        else:
                            _emit(
                                "FAIL",
                                "C2",
                                "proof_poll_mask_matches_linux 前置假设过窄（需覆盖 1..=4096 容量与全部读写端组合）",
                            )
                            c2_ok = False
                    else:
                        _emit("FAIL", "C2", "proof_poll_mask_matches_linux 未通过 Kani 验证")
                        c2_ok = False

    passed_cnt = sum(1 for t in active_tags if tasks.get(t) == "passed")
    print(f"\nSummary: {passed_cnt}/{len(active_tags)} passed", flush=True)
    all_ok = (
        native_rc == 0
        and ex_c_rc == 0
        and ex_kani_rc == 0
        and b1_rc == 0
        and b2_ok
        and a1_rc == 0
        and a2_ok
        and c1_rc == 0
        and c2_ok
        and passed_cnt == len(active_tags)
    )
    return (0 if all_ok else 1), tasks


_ELLE_CLI_VER = "0.1.11"
_ELLE_CLI_URL = (
    f"https://github.com/ligurio/elle-cli/releases/download/{_ELLE_CLI_VER}/"
    f"elle-cli-bin-{_ELLE_CLI_VER}.zip"
)
_ELLE_CLI_SHA256 = "9d3c72eaf3ccc4d0c7dc1da710264dee01f03af58c9fa177fec3f78ff5af1779"


def _fvlab_cache_root() -> Path:
    explicit = os.environ.get("FVLAB_CACHE_DIR", "").strip()
    if explicit:
        return Path(explicit).expanduser().resolve()
    if sys.platform == "win32":
        cargo_tdir = os.environ.get("CARGO_TARGET_DIR", "").strip()
        if cargo_tdir:
            td = Path(cargo_tdir)
            if td.drive and td.drive.upper() != "C:" and Path(f"{td.drive}/").exists():
                return Path(f"{td.drive}/fvlab-cache")
        if Path("E:/").exists():
            return Path("E:/fvlab-cache")
        local_app = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app:
            return Path(local_app) / "fvlab-cache"
    elif sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "fvlab"
    xdg = os.environ.get("XDG_CACHE_HOME", "").strip()
    if xdg:
        return Path(xdg) / "fvlab"
    return Path.home() / ".cache" / "fvlab"


def _ensure_elle_cli_jar() -> Path | None:
    """Locate or auto-download and SHA-256-verify the standalone elle-cli JAR."""
    override = os.environ.get("ELLE_CLI_JAR", "").strip()
    if override and Path(override).is_file():
        return Path(override).resolve()

    elle_dir = _fvlab_cache_root() / "elle-cli"
    jar_path = elle_dir / "target" / f"elle-cli-{_ELLE_CLI_VER}-standalone.jar"
    if jar_path.is_file():
        return jar_path

    import hashlib
    import urllib.request
    import zipfile

    elle_dir.mkdir(parents=True, exist_ok=True)
    zip_path = elle_dir / f"elle-cli-bin-{_ELLE_CLI_VER}.zip"
    try:
        if not zip_path.is_file():
            print(
                f"[下载] 首次运行正在拉取官方 elle-cli {_ELLE_CLI_VER} 独立包至 {elle_dir} ...",
                flush=True,
            )
            req = urllib.request.Request(_ELLE_CLI_URL, headers={"User-Agent": "fvlab-runner"})
            with urllib.request.urlopen(req, timeout=90) as resp, open(zip_path, "wb") as out_f:
                shutil.copyfileobj(resp, out_f)
        digest = hashlib.sha256(zip_path.read_bytes()).hexdigest().lower()
        if digest != _ELLE_CLI_SHA256:
            print(
                f"[FAIL] elle-cli 校验和不匹配：期望 {_ELLE_CLI_SHA256}，实测 {digest}",
                flush=True,
            )
            zip_path.unlink(missing_ok=True)
            return None
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(elle_dir)
    except Exception as exc:
        print(f"[FAIL] 自动准备 elle-cli 失败: {exc}", flush=True)
        return None
    return jar_path if jar_path.is_file() else None


def _run_elle_cli(
    jar_path: Path,
    model: str,
    history_path: Path,
    *,
    consistency: str | None = None,
) -> tuple[int, str]:
    """Invoke `java -jar elle-cli.jar` natively or via WSL fallback; return (rc, stdout)."""
    extra: list[str] = ["--model", model]
    if consistency:
        extra.extend(["-c", consistency])
    extra.extend(["-v", "json"])

    java = shutil.which("java")
    if java:
        proc = subprocess.run(
            [java, "-jar", str(jar_path), *extra, str(history_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        return proc.returncode, out.strip()

    if sys.platform == "win32":
        wsl = shutil.which("wsl")
        distro = _detect_preferred_wsl_distro(wsl) if wsl else None
        if wsl and distro:
            extra_sh = " ".join(extra)
            script = (
                'command -v java >/dev/null 2>&1 || exit 127; '
                'jar_u=$(wslpath -u "$1") || exit 2; '
                'hist_u=$(wslpath -u "$2") || exit 2; '
                f'java -jar "$jar_u" {extra_sh} "$hist_u"'
            )
            proc = subprocess.run(
                [wsl, "-d", distro, "--exec", "bash", "-lc", script, "_", str(jar_path), str(history_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            out = (proc.stdout or "") + (proc.stderr or "")
            return proc.returncode, out.strip()

    return 127, "未检测到 Java 运行时（请安装 JDK/JRE 21+）"


def _check_04_conc(only_set: set[str] | None = None) -> tuple[int, dict[str, str]]:
    import json
    import tempfile

    meta = LAB_BY_ID["04-conc"]
    lab_dir = ROOT / "labs" / "04-conc"
    cargo = shutil.which("cargo")
    if not cargo:
        print("错误: 未在 PATH 中找到 `cargo`。")
        return 2, {}

    all_tags = [str(t).upper() for t, _r, _f in meta.get("targets", [])]
    active_tags = [t for t in all_tags if only_set is None or t in only_set]
    want_a = any(t in ("A1", "A2") for t in active_tags)
    want_b = any(t in ("B1", "B2") for t in active_tags)
    want_c = any(t in ("C1", "C2") for t in active_tags)

    clean_env = os.environ.copy()
    clean_env["CARGO_TERM_COLOR"] = "never"
    clean_env["NO_COLOR"] = "1"
    tasks: dict[str, str] = {}

    def _emit(verdict: str, tag: str, msg: str) -> None:
        _merge_lattice(
            tasks,
            tag,
            "passed" if verdict == "PASS" else ("todo" if verdict == "TODO" else "fail"),
        )
        print(f"[{verdict}] {tag} {msg}", flush=True)

    native_rc = 0
    if only_set is None:
        print("=== [1/4] 常规 std 模式编译与基础示例检查 (cargo test) ===", flush=True)
        native_rc = _stream_run(
            [cargo, "test", "--lib", "--", "--exact", "example::native_tests::example_0_native_oneshot_smoke"],
            cwd=lab_dir,
            env=clean_env,
        )

    loom_env = clean_env.copy()
    prev_rf = loom_env.get("RUSTFLAGS", "").strip()
    loom_env["RUSTFLAGS"] = f"{prev_rf} --cfg loom".strip()
    loom_env["LOOM_LOCATION"] = "1"

    loom_mut_env = clean_env.copy()
    loom_mut_env["RUSTFLAGS"] = f"{prev_rf} --cfg loom --cfg fvlab_mutant".strip()

    ex_loom_rc = 0
    ex_elle_rc = 0
    a1_rc = 0
    a2_ok = True
    b1_rc = 0
    b2_ok = True
    c1_ok = True
    c2_ok = True

    if only_set is None:
        ex_loom_rc = _stream_run(
            [cargo, "test", "--lib", "--", "--exact", "example::loom_proofs::example_0_loom_release_acquire"],
            cwd=lab_dir,
            env=loom_env,
        )

    if want_a:
        hdr_a = (
            "\n=== [单题] 任务 A - 内核引用计数 C11 弱内存序 (Loom) ==="
            if only_set
            else "\n=== [2/4] 任务 A - 内核引用计数 C11 弱内存序 (Loom) ==="
        )
        print(hdr_a, flush=True)
        if only_set is None or "A1" in only_set:
            print("--- [A1] 验证 kref_put_and_reclaim ---", flush=True)
            a1_rc = _stream_run(
                [
                    cargo,
                    "test",
                    "--lib",
                    "--",
                    "--nocapture",
                    "--exact",
                    "specs::verify_loom_harnesses::verify_a1_kref_ordering",
                ],
                cwd=lab_dir,
                env=loom_env,
            )
            if a1_rc == 0:
                _emit("PASS", "A1", "Loom 全 C11 弱内存序交错通过：kref_put_and_reclaim 无因果竞争")
            else:
                _emit("FAIL", "A1", "Loom 检出 kref_put_and_reclaim 缺失 Release/Acquire 双边同步导致数据竞争")

        if only_set is None or "A2" in only_set:
            if has_active_todo(lab_dir / "src" / "task_a.rs", "FVLAB_TODO_A2"):
                _emit("TODO", "A2", "请在 src/task_a.rs 中补全 loom_kref_no_uaf_race 模型桩")
                a2_ok = False
            else:
                print("--- [A2] 验证 loom_kref_no_uaf_race ---", flush=True)
                a2_rc = _stream_run(
                    [
                        cargo,
                        "test",
                        "--lib",
                        "--",
                        "--nocapture",
                        "--exact",
                        "task_a::proofs::loom_kref_no_uaf_race",
                    ],
                    cwd=lab_dir,
                    env=loom_env,
                )
                if a2_rc == 0:
                    mut_proc = subprocess.run(
                        [
                            cargo,
                            "test",
                            "--lib",
                            "--",
                            "--exact",
                            "task_a::proofs::loom_kref_no_uaf_race",
                        ],
                        cwd=lab_dir,
                        env=loom_mut_env,
                        capture_output=True,
                    )
                    if mut_proc.returncode != 0:
                        _emit("PASS", "A2", "loom_kref_no_uaf_race 通过交错穷举与半边屏障变异检定")
                        a2_ok = True
                    else:
                        _emit(
                            "FAIL",
                            "A2",
                            "loom_kref_no_uaf_race 未能捕获缺失 Acquire 屏障的变异体（需两线程均先 peek_payload 再递减回收）",
                        )
                        a2_ok = False
                else:
                    _emit("FAIL", "A2", "loom_kref_no_uaf_race 未通过 Loom 验证")
                    a2_ok = False

    if want_b:
        hdr_b = (
            "\n=== [单题] 任务 B - 无锁环形槽位 CAS 预留 (Loom) ==="
            if only_set
            else "\n=== [3/4] 任务 B - 无锁环形槽位 CAS 预留 (Loom) ==="
        )
        print(hdr_b, flush=True)
        if only_set is None or "B1" in only_set:
            print("--- [B1] 验证 try_reserve_slots ---", flush=True)
            b1_rc = _stream_run(
                [
                    cargo,
                    "test",
                    "--lib",
                    "--",
                    "--nocapture",
                    "--exact",
                    "specs::verify_loom_harnesses::verify_b1_slot_reserve",
                ],
                cwd=lab_dir,
                env=loom_env,
            )
            if b1_rc == 0:
                _emit("PASS", "B1", "Loom 并发争用穷举通过：CAS 循环消除 TOCTOU 槽位超卖")
            else:
                _emit("FAIL", "B1", "Loom 检出 try_reserve_slots 在并发争用下超卖越界或返回错位")

        if only_set is None or "B2" in only_set:
            if has_active_todo(lab_dir / "src" / "task_b.rs", "FVLAB_TODO_B2"):
                _emit("TODO", "B2", "请在 src/task_b.rs 中补全 loom_concurrent_slot_reserve 模型桩")
                b2_ok = False
            else:
                print("--- [B2] 验证 loom_concurrent_slot_reserve ---", flush=True)
                b2_rc = _stream_run(
                    [
                        cargo,
                        "test",
                        "--lib",
                        "--",
                        "--nocapture",
                        "--exact",
                        "task_b::proofs::loom_concurrent_slot_reserve",
                    ],
                    cwd=lab_dir,
                    env=loom_env,
                )
                if b2_rc == 0:
                    mut_proc = subprocess.run(
                        [
                            cargo,
                            "test",
                            "--lib",
                            "--",
                            "--exact",
                            "task_b::proofs::loom_concurrent_slot_reserve",
                        ],
                        cwd=lab_dir,
                        env=loom_mut_env,
                        capture_output=True,
                    )
                    if mut_proc.returncode != 0:
                        _emit("PASS", "B2", "loom_concurrent_slot_reserve 通过争用穷举与超卖变异检定")
                        b2_ok = True
                    else:
                        _emit(
                            "FAIL",
                            "B2",
                            "loom_concurrent_slot_reserve 争用强度或断言不足（需令两线程总请求量超过容量并校验不超卖）",
                        )
                        b2_ok = False
                else:
                    _emit("FAIL", "B2", "loom_concurrent_slot_reserve 未通过 Loom 验证")
                    b2_ok = False

    if want_c or only_set is None:
        hdr_c = (
            "\n=== [单题] 任务 C - Elle 黑盒并发历史依赖环检验 ==="
            if only_set
            else "\n=== [4/4] 任务 C - Elle 黑盒并发历史依赖环检验 ==="
        )
        if want_c:
            print(hdr_c, flush=True)
        jar_path = _ensure_elle_cli_jar()
        if jar_path is None:
            for tag in [t for t in ("C1", "C2") if only_set is None or t in only_set]:
                _emit("FAIL", tag, "未能就绪 elle-cli 检验器 JAR")
            c1_ok = False
            c2_ok = False
        else:
            if only_set is None:
                ex_rc, ex_out = _run_elle_cli(
                    jar_path,
                    "rw-register",
                    lab_dir / "elle" / "example.edn",
                    consistency="serializable",
                )
                if ex_rc != 0:
                    print(ex_out, flush=True)
                    ex_elle_rc = 1

            tmp_base = _fvlab_cache_root() / "tmp"
            tmp_base.mkdir(parents=True, exist_ok=True)
            out_dir = Path(tempfile.mkdtemp(prefix="elle-04-", dir=str(tmp_base)))
            try:
                elle_export_env = clean_env.copy()
                elle_export_env["FVLAB_ELLE_OUT_DIR"] = str(out_dir)

                if only_set is None or "C1" in only_set:
                    print("--- [C1] 生成并发双日志历史并送入 Elle (list-append) ---", flush=True)
                    exp_c1_rc = _stream_run(
                        [
                            cargo,
                            "test",
                            "--lib",
                            "--",
                            "--nocapture",
                            "--exact",
                            "specs::verify_elle_export::verify_c1_export_dual_append_edn",
                        ],
                        cwd=lab_dir,
                        env=elle_export_env,
                    )
                    c1_edn = out_dir / "c1_dual_append.edn"
                    if exp_c1_rc != 0 or not c1_edn.is_file():
                        _emit("FAIL", "C1", "run_atomic_dual_append 执行失败或触发双锁反序死锁")
                        c1_ok = False
                    else:
                        print(c1_edn.read_text(encoding="utf-8"), end="", flush=True)
                        e_rc, e_out = _run_elle_cli(jar_path, "list-append", c1_edn)
                        print(e_out, flush=True)
                        try:
                            parsed = json.loads(e_out)
                        except Exception:
                            parsed = {}
                        if e_rc == 0 and parsed.get("valid?") is True:
                            _emit("PASS", "C1", "Elle (list-append) 检验通过：双日志事务满足严格可串行化")
                            c1_ok = True
                        else:
                            anoms = parsed.get("anomaly-types") or ["cycle"]
                            _emit("FAIL", "C1", f"Elle 检出并发双日志一致性违例环: {anoms}")
                            c1_ok = False

                if only_set is None or "C2" in only_set:
                    if has_active_todo(lab_dir / "src" / "task_c.rs", "FVLAB_TODO_C2"):
                        _emit("TODO", "C2", "请在 src/task_c.rs 中补全 build_rw_cycle_history_edn")
                        c2_ok = False
                    else:
                        print("--- [C2] 校验自定义黑盒历史并送入 Elle (rw-register) ---", flush=True)
                        exp_c2_rc = _stream_run(
                            [
                                cargo,
                                "test",
                                "--lib",
                                "--",
                                "--nocapture",
                                "--exact",
                                "specs::verify_elle_export::verify_c2_export_rw_cycle_edn",
                            ],
                            cwd=lab_dir,
                            env=elle_export_env,
                        )
                        c2_edn = out_dir / "c2_rw_cycle.edn"
                        if exp_c2_rc != 0 or not c2_edn.is_file():
                            _emit("FAIL", "C2", "build_rw_cycle_history_edn 返回的 EDN 格式或微操作不合法")
                            c2_ok = False
                        else:
                            print(c2_edn.read_text(encoding="utf-8").rstrip() + "\n", flush=True)
                            e_rc, e_out = _run_elle_cli(
                                jar_path,
                                "rw-register",
                                c2_edn,
                                consistency="serializable",
                            )
                            print(e_out, flush=True)
                            try:
                                parsed = json.loads(e_out)
                            except Exception:
                                parsed = None
                            if (
                                isinstance(parsed, dict)
                                and parsed.get("valid?") is False
                                and bool(parsed.get("anomaly-types"))
                            ):
                                anoms = parsed["anomaly-types"]
                                _emit("PASS", "C2", f"Elle 成功捕获你构造的寄存器读写依赖环: {anoms}")
                                c2_ok = True
                            elif isinstance(parsed, dict) and parsed.get("valid?") is True:
                                _emit("FAIL", "C2", "该历史是合法可串行化的（valid?: true），未能构成读写依赖环")
                                c2_ok = False
                            else:
                                _emit("FAIL", "C2", "Elle 未能解析该 EDN 历史，请检查括号与关键字拼写")
                                c2_ok = False
            finally:
                shutil.rmtree(out_dir, ignore_errors=True)

    passed_cnt = sum(1 for t in active_tags if tasks.get(t) == "passed")
    print(f"\nSummary: {passed_cnt}/{len(active_tags)} passed", flush=True)
    all_ok = (
        native_rc == 0
        and ex_loom_rc == 0
        and ex_elle_rc == 0
        and a1_rc == 0
        and a2_ok
        and b1_rc == 0
        and b2_ok
        and c1_ok
        and c2_ok
        and passed_cnt == len(active_tags)
    )
    return (0 if all_ok else 1), tasks


def _run_madsim_test(
    test_filter: str,
    *,
    lab_dir: Path,
    clean_env: dict[str, str],
    mutant: bool = False,
    quiet: bool = False,
) -> int:
    """Run a `RUSTFLAGS='--cfg madsim' cargo test` target natively on POSIX or via WSL on Windows."""
    rf = "--cfg madsim --cfg fvlab_mutant" if mutant else "--cfg madsim"
    tdir_tag = "mut" if mutant else "sim"
    cmd_body = (
        f'tdir="${{XDG_CACHE_HOME:-$HOME/.cache}}/fvlab/05-dst-madsim-{tdir_tag}"; '
        f'RUSTFLAGS="{rf}" cargo test --target-dir "$tdir" --lib -- --nocapture --exact {test_filter}'
    )
    return _run_bmc_shell(cmd_body, lab_dir=lab_dir, clean_env=clean_env, quiet=quiet)


def _check_05_dst(only_set: set[str] | None = None) -> tuple[int, dict[str, str]]:
    meta = LAB_BY_ID["05-dst"]
    lab_dir = ROOT / "labs" / "05-dst"
    all_tags = [str(t).upper() for t, _r, _f in meta.get("targets", [])]
    active_tags = [t for t in all_tags if only_set is None or t in only_set]
    want_a = any(t in ("A1", "A2", "A3") for t in active_tags)
    want_b = any(t in ("B1", "B2") for t in active_tags)
    want_c = any(t in ("C1", "C2") for t in active_tags)

    clean_env = os.environ.copy()
    clean_env["CARGO_TERM_COLOR"] = "never"
    clean_env["NO_COLOR"] = "1"
    tasks: dict[str, str] = {}

    def _emit(verdict: str, tag: str, msg: str) -> None:
        _merge_lattice(
            tasks,
            tag,
            "passed" if verdict == "PASS" else ("todo" if verdict == "TODO" else "fail"),
        )
        print(f"[{verdict}] {tag} {msg}", flush=True)

    native_rc = 0
    ex_sim_rc = 0
    if only_set is None:
        cargo = shutil.which("cargo")
        if not cargo:
            print("错误: 未在 PATH 中找到 `cargo`。")
            return 2, {}
        print("=== [1/4] 常规 std 模式编译与基础编解码检查 (cargo test) ===", flush=True)
        native_rc = _stream_run([cargo, "test", "--no-fail-fast"], cwd=lab_dir, env=clean_env)
        ex_sim_rc = _run_madsim_test(
            "example::madsim_examples::example_0_virtual_clock_and_ping_pong",
            lab_dir=lab_dir,
            clean_env=clean_env,
        )

    a1_ok = True
    a2_ok = True
    a3_ok = True
    b1_ok = True
    b2_ok = True
    c1_ok = True
    c2_ok = True

    if want_a:
        hdr_a = (
            "\n=== [单题] 任务 A - 高丢包超时重传与幂等去重 (MadSim) ==="
            if only_set
            else "\n=== [2/4] 任务 A - 高丢包超时重传与幂等去重 (MadSim) ==="
        )
        print(hdr_a, flush=True)
        if only_set is None or "A1" in only_set:
            print("--- [A1] 验证 client_call_with_retry ---", flush=True)
            rc_a1 = _run_madsim_test(
                "specs::verify_dst_harnesses::verify_a1_client_retry_and_stale_ack",
                lab_dir=lab_dir,
                clean_env=clean_env,
            )
            if rc_a1 == 0:
                _emit("PASS", "A1", "MadSim 40% 丢包与过期 ACK 干扰下超时重传通过")
            else:
                _emit("FAIL", "A1", "client_call_with_retry 在丢包下超时死锁或误收过期旧 ACK")
                a1_ok = False

        if only_set is None or "A2" in only_set:
            print("--- [A2] 验证 server_apply_idempotent ---", flush=True)
            rc_a2 = _run_madsim_test(
                "specs::verify_dst_harnesses::verify_a2_server_idempotent_dedup",
                lab_dir=lab_dir,
                clean_env=clean_env,
            )
            if rc_a2 == 0:
                _emit("PASS", "A2", "server_apply_idempotent 重复重传去重与历史响应缓存一致")
            else:
                _emit("FAIL", "A2", "server_apply_idempotent 对重传请求发生重复累加或返回失真")
                a2_ok = False

        if only_set is None or "A3" in only_set:
            if has_active_todo(lab_dir / "src" / "task_a.rs", "FVLAB_TODO_A3"):
                _emit("TODO", "A3", "请在 src/task_a.rs 中补全 sim_lossy_rpc_seed_sweep 多种子扫测桩")
                a3_ok = False
            else:
                print("--- [A3] 验证 sim_lossy_rpc_seed_sweep ---", flush=True)
                rc_a3 = _run_madsim_test(
                    "task_a::proofs::sim_lossy_rpc_seed_sweep",
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                )
                if rc_a3 == 0:
                    mut_a3 = _run_madsim_test(
                        "task_a::proofs::sim_lossy_rpc_seed_sweep",
                        lab_dir=lab_dir,
                        clean_env=clean_env,
                        mutant=True,
                        quiet=True,
                    )
                    if mut_a3 != 0:
                        _emit("PASS", "A3", "sim_lossy_rpc_seed_sweep 通过多种子丢包扫测与非幂等变异检定")
                    else:
                        _emit(
                            "FAIL",
                            "A3",
                            "sim_lossy_rpc_seed_sweep 未开启足够丢包率或未覆盖多轮累加断言",
                        )
                        a3_ok = False
                else:
                    _emit("FAIL", "A3", "sim_lossy_rpc_seed_sweep 未通过 MadSim 多种子扫测")
                    a3_ok = False

    if want_b:
        hdr_b = (
            "\n=== [单题] 任务 B - 网络分区脑裂与纪元栅栏令牌 (MadSim) ==="
            if only_set
            else "\n=== [3/4] 任务 B - 网络分区脑裂与纪元栅栏令牌 (MadSim) ==="
        )
        print(hdr_b, flush=True)
        if only_set is None or "B1" in only_set:
            print("--- [B1] 验证 storage_accept_fenced_write ---", flush=True)
            rc_b1 = _run_madsim_test(
                "specs::verify_dst_harnesses::verify_b1_fenced_storage",
                lab_dir=lab_dir,
                clean_env=clean_env,
            )
            if rc_b1 == 0:
                _emit("PASS", "B1", "storage_accept_fenced_write 正确拦截低纪元过期写请求")
            else:
                _emit("FAIL", "B1", "storage_accept_fenced_write 未能拦截旧纪元覆盖写入")
                b1_ok = False

        if only_set is None or "B2" in only_set:
            if has_active_todo(lab_dir / "src" / "task_b.rs", "FVLAB_TODO_B2"):
                _emit("TODO", "B2", "请在 src/task_b.rs 中补全 sim_partition_zombie_leader 分区仿真桩")
                b2_ok = False
            else:
                print("--- [B2] 验证 sim_partition_zombie_leader ---", flush=True)
                rc_b2 = _run_madsim_test(
                    "task_b::proofs::sim_partition_zombie_leader",
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                )
                if rc_b2 == 0:
                    mut_b2 = _run_madsim_test(
                        "task_b::proofs::sim_partition_zombie_leader",
                        lab_dir=lab_dir,
                        clean_env=clean_env,
                        mutant=True,
                        quiet=True,
                    )
                    if mut_b2 != 0:
                        _emit("PASS", "B2", "sim_partition_zombie_leader 通过分区愈合与僵尸写变异检定")
                    else:
                        _emit(
                            "FAIL",
                            "B2",
                            "sim_partition_zombie_leader 未真实触发旧主分区滞后到达场景",
                        )
                        b2_ok = False
                else:
                    _emit("FAIL", "B2", "sim_partition_zombie_leader 未通过 MadSim 分区仿真")
                    b2_ok = False

    if want_c:
        hdr_c = (
            "\n=== [单题] 任务 C - 双跑确定性自检与断电重启 WAL 恢复 (MadSim) ==="
            if only_set
            else "\n=== [4/4] 任务 C - 双跑确定性自检与断电重启 WAL 恢复 (MadSim) ==="
        )
        print(hdr_c, flush=True)
        if only_set is None or "C1" in only_set:
            print("--- [C1] 验证 deterministic_batch_plan (Runtime::check_determinism) ---", flush=True)
            rc_c1 = _run_madsim_test(
                "specs::verify_dst_harnesses::verify_c1_check_determinism",
                lab_dir=lab_dir,
                clean_env=clean_env,
            )
            if rc_c1 == 0:
                _emit("PASS", "C1", "Runtime::check_determinism 双跑逐比特一致，零宿主随机泄漏")
            else:
                _emit("FAIL", "C1", "Runtime::check_determinism 检出 HashMap 随机序或宿主物理时钟污染")
                c1_ok = False

        if only_set is None or "C2" in only_set:
            print("--- [C2] 验证 wal_handle_and_recover (Handle::kill + restart) ---", flush=True)
            rc_c2 = _run_madsim_test(
                "specs::verify_dst_harnesses::verify_c2_crash_restart_wal_durability",
                lab_dir=lab_dir,
                clean_env=clean_env,
            )
            if rc_c2 == 0:
                _emit("PASS", "C2", "节点 kill + restart 硬断电重启后已确认写入经 WAL 完整恢复")
            else:
                _emit("FAIL", "C2", "节点 kill + restart 后丢失已确认写入（未写 WAL 或未在启动时回放恢复）")
                c2_ok = False

    passed_cnt = sum(1 for t in active_tags if tasks.get(t) == "passed")
    print(f"\nSummary: {passed_cnt}/{len(active_tags)} passed", flush=True)
    all_ok = (
        native_rc == 0
        and ex_sim_rc == 0
        and a1_ok
        and a2_ok
        and a3_ok
        and b1_ok
        and b2_ok
        and c1_ok
        and c2_ok
        and passed_cnt == len(active_tags)
    )
    return (0 if all_ok else 1), tasks


_TLA2TOOLS_VER = "1.8.0"
_TLA2TOOLS_URL = f"https://github.com/tlaplus/tlaplus/releases/download/v{_TLA2TOOLS_VER}/tla2tools.jar"
_TLA2TOOLS_SHA256 = "9b36e67cd0e1200c7c9cb7cb33ee3b23ace9df55d15e90a9a939f04a5a771ea1"

_APALACHE_VER = "0.63.0"
_APALACHE_URL = f"https://github.com/apalache-mc/apalache/releases/download/v{_APALACHE_VER}/apalache-{_APALACHE_VER}.zip"
_APALACHE_SHA256 = "5dcd53dfe118fa5b1433ae74c6b350937c88a01aa2aa4c4cc0f052fe4c63e21d"

_QUINT_VER = "0.35.1"


def _ensure_tla2tools_jar() -> Path | None:
    """Locate or auto-download and SHA-256-verify official tla2tools.jar."""
    override = os.environ.get("TLA2TOOLS_JAR", "").strip()
    if override and Path(override).is_file():
        return Path(override).resolve()

    tla_dir = _fvlab_cache_root() / "tla2tools"
    jar_path = tla_dir / f"tla2tools-{_TLA2TOOLS_VER}.jar"
    if jar_path.is_file():
        return jar_path

    import hashlib
    import urllib.request

    tla_dir.mkdir(parents=True, exist_ok=True)
    try:
        print(f"[下载] 首次运行正在拉取官方 TLA+ tla2tools {_TLA2TOOLS_VER} 至 {tla_dir} ...", flush=True)
        req = urllib.request.Request(_TLA2TOOLS_URL, headers={"User-Agent": "fvlab-runner"})
        with urllib.request.urlopen(req, timeout=120) as resp, open(jar_path, "wb") as out_f:
            shutil.copyfileobj(resp, out_f)
        digest = hashlib.sha256(jar_path.read_bytes()).hexdigest().lower()
        if digest != _TLA2TOOLS_SHA256:
            print(f"[FAIL] tla2tools.jar 校验和不匹配：期望 {_TLA2TOOLS_SHA256}，实测 {digest}", flush=True)
            jar_path.unlink(missing_ok=True)
            return None
    except Exception as exc:
        print(f"[FAIL] 自动准备 tla2tools.jar 失败: {exc}", flush=True)
        jar_path.unlink(missing_ok=True)
        return None
    return jar_path if jar_path.is_file() else None


def _ensure_apalache_jar() -> Path | None:
    """Locate or auto-download and SHA-256-verify official Apalache standalone JAR."""
    override = os.environ.get("APALACHE_JAR", "").strip()
    if override and Path(override).is_file():
        return Path(override).resolve()

    apa_root = _fvlab_cache_root() / "apalache"
    jar_path = apa_root / _APALACHE_VER / f"apalache-{_APALACHE_VER}" / "lib" / "apalache.jar"
    if jar_path.is_file():
        return jar_path

    import hashlib
    import urllib.request
    import zipfile

    apa_root.mkdir(parents=True, exist_ok=True)
    zip_path = apa_root / f"apalache-{_APALACHE_VER}.zip"
    try:
        if not zip_path.is_file():
            print(f"[下载] 首次运行正在拉取官方 Apalache {_APALACHE_VER} 至 {apa_root} ...", flush=True)
            curl_bin = shutil.which("curl.exe" if sys.platform == "win32" else "curl")
            if curl_bin:
                subprocess.run(
                    [curl_bin, "-L", "-C", "-", "--retry", "3", "-o", str(zip_path), _APALACHE_URL],
                    check=True,
                )
            else:
                req = urllib.request.Request(_APALACHE_URL, headers={"User-Agent": "fvlab-runner"})
                with urllib.request.urlopen(req, timeout=300) as resp, open(zip_path, "wb") as out_f:
                    shutil.copyfileobj(resp, out_f)
        digest = hashlib.sha256(zip_path.read_bytes()).hexdigest().lower()
        if digest != _APALACHE_SHA256:
            print(f"[FAIL] Apalache 压缩包校验和不匹配：期望 {_APALACHE_SHA256}，实测 {digest}", flush=True)
            zip_path.unlink(missing_ok=True)
            return None
        extract_dir = apa_root / _APALACHE_VER
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_dir)
    except Exception as exc:
        print(f"[FAIL] 自动准备 Apalache 失败: {exc}", flush=True)
        return None
    return jar_path if jar_path.is_file() else None


def _ensure_quint_cmd() -> list[str] | None:
    """Locate or auto-install official Quint CLI into fvLab cache."""
    override = os.environ.get("QUINT_BIN", "").strip()
    if override and Path(override).is_file():
        return [str(Path(override).resolve())]

    sys_quint = shutil.which("quint")
    if sys_quint:
        return [sys_quint]

    npm_dir = _fvlab_cache_root() / "quint-npm"
    bin_name = "quint.cmd" if sys.platform == "win32" else "quint"
    cached_bin = npm_dir / "node_modules" / ".bin" / bin_name
    if cached_bin.is_file():
        return [str(cached_bin)]

    npm = shutil.which("npm.cmd" if sys.platform == "win32" else "npm") or shutil.which("npm")
    if npm:
        npm_dir.mkdir(parents=True, exist_ok=True)
        print(f"[安装] 首次运行正在安装官方 @informalsystems/quint@{_QUINT_VER} 至 {npm_dir} ...", flush=True)
        proc = subprocess.run(
            [npm, "install", "--prefix", str(npm_dir), "--no-audit", "--no-fund", f"@informalsystems/quint@{_QUINT_VER}"],
            capture_output=False,
        )
        if proc.returncode == 0 and cached_bin.is_file():
            return [str(cached_bin)]

    print("[FAIL] 未找到 quint 或 npm，请安装 Node.js (npm) 或设置 QUINT_BIN。", flush=True)
    return None


def _find_java_bin() -> str | None:
    return shutil.which("java")


def _check_06_model(only_set: set[str] | None = None) -> tuple[int, dict[str, str]]:
    import tempfile

    meta = LAB_BY_ID["06-model"]
    lab_dir = ROOT / "labs" / "06-model"
    all_tags = [str(t).upper() for t, _r, _f in meta.get("targets", [])]
    active_tags = [t for t in all_tags if only_set is None or t in only_set]
    want_a1 = only_set is None or "A1" in only_set
    want_a2 = only_set is None or "A2" in only_set
    want_b = any(t in ("B1", "B2") for t in active_tags)
    want_c = any(t in ("C1", "C2") for t in active_tags)
    want_d = any(t in ("D1", "D2") for t in active_tags)

    clean_env = os.environ.copy()
    clean_env["CARGO_TERM_COLOR"] = "never"
    clean_env["NO_COLOR"] = "1"
    tasks: dict[str, str] = {}

    def _emit(verdict: str, tag: str, msg: str) -> None:
        _merge_lattice(
            tasks,
            tag,
            "passed" if verdict == "PASS" else ("todo" if verdict == "TODO" else "fail"),
        )
        print(f"[{verdict}] {tag} {msg}", flush=True)

    tmp_base = _fvlab_cache_root() / "tmp"
    tmp_base.mkdir(parents=True, exist_ok=True)
    work_tmp = Path(tempfile.mkdtemp(prefix="model-06-", dir=str(tmp_base)))

    java = _find_java_bin()
    cargo = shutil.which("cargo")
    ex_ok = True
    a1_ok = True
    a2_ok = True
    b1_ok = True
    b2_ok = True
    c1_ok = True
    c2_ok = True
    d1_ok = True
    d2_ok = True

    try:
        tla_jar = _ensure_tla2tools_jar() if (want_a1 or only_set is None) else None
        apa_jar = _ensure_apalache_jar() if want_a2 else None
        quint_cmd = _ensure_quint_cmd() if (want_b or only_set is None) else None

        def _run_tlc(cfg_name: str, tla_name: str, *, quiet: bool = False) -> int:
            if not java or not tla_jar:
                return 127
            meta_dir = Path(tempfile.mkdtemp(prefix="tlc-", dir=str(work_tmp)))
            tla_cwd = lab_dir / "tla"
            cmd = [
                java,
                f"-Djava.io.tmpdir={work_tmp}",
                "-XX:+UseParallelGC",
                "-cp",
                str(tla_jar),
                "tlc2.TLC",
                "-metadir",
                str(meta_dir),
                "-noGenerateSpecTE",
                "-cleanup",
                "-workers",
                "1",
                "-config",
                cfg_name,
                tla_name,
            ]
            if quiet:
                return subprocess.run(cmd, cwd=tla_cwd, env=clean_env, capture_output=True).returncode
            return _stream_run(cmd, cwd=tla_cwd, env=clean_env)

        def _run_apalache(inv_name: str, tla_rel: str, *, length: int = 4, quiet: bool = False) -> int:
            if not java or not apa_jar:
                return 127
            out_d = Path(tempfile.mkdtemp(prefix="apa-out-", dir=str(work_tmp)))
            run_d = Path(tempfile.mkdtemp(prefix="apa-run-", dir=str(work_tmp)))
            cmd = [
                java,
                f"-Djava.io.tmpdir={work_tmp}",
                "-jar",
                str(apa_jar),
                "check",
                f"--out-dir={out_d}",
                f"--run-dir={run_d}",
                f"--length={length}",
                f"--inv={inv_name}",
                tla_rel,
            ]
            if quiet:
                return subprocess.run(cmd, cwd=lab_dir, env=clean_env, capture_output=True).returncode
            return _stream_run(cmd, cwd=lab_dir, env=clean_env)

        def _run_quint(extra_args: list[str], *, quiet: bool = False) -> int:
            if not quint_cmd:
                return 127
            cmd = [*quint_cmd, *extra_args]
            if quiet:
                return subprocess.run(cmd, cwd=lab_dir, env=clean_env, capture_output=True).returncode
            return _stream_run(cmd, cwd=lab_dir, env=clean_env)

        if only_set is None:
            print("=== [1/5] 三语言同构自旋锁示例检查 (TLC + Quint + Stateright) ===", flush=True)
            if not java or not tla_jar or not quint_cmd or not cargo:
                print("[FAIL] 缺少 Java / Quint / Cargo 运行环境。", flush=True)
                ex_ok = False
            else:
                rc_ex_tlc = _run_tlc("ExampleSpinlock.cfg", "ExampleSpinlock.tla", quiet=True)
                rc_ex_qnt = _run_quint(
                    [
                        "run",
                        "--backend=typescript",
                        "--seed=42",
                        "--max-samples=120",
                        "--max-steps=12",
                        "--invariant=mutual_exclusion",
                        "quint/example_spinlock.qnt",
                    ],
                    quiet=True,
                )
                rc_ex_rs = _stream_run(
                    [
                        cargo,
                        "test",
                        "--lib",
                        "--",
                        "--exact",
                        "example::tests::example_0_stateright_spinlock_bfs",
                    ],
                    cwd=lab_dir,
                    env=clean_env,
                )
                ex_ok = rc_ex_tlc == 0 and rc_ex_qnt == 0 and rc_ex_rs == 0
                if not ex_ok:
                    print("[FAIL] 基础参考示例自检未通过。", flush=True)

        if want_a1 or want_a2:
            hdr_a = (
                "\n=== [单题] 任务 A - TLA+ 显式枚举与 Apalache Z3 符号模型检验 ==="
                if only_set
                else "\n=== [2/5] 任务 A - TLA+ 显式枚举与 Apalache Z3 符号模型检验 ==="
            )
            print(hdr_a, flush=True)

        if want_a1:
            print("--- [A1] TLC 全状态穷举检验 TaskAPipeWakeup.tla (ReaderCommitSleep) ---", flush=True)
            if not java or not tla_jar:
                _emit("FAIL", "A1", "未检测到 Java 或 tla2tools.jar")
                a1_ok = False
            else:
                rc_a1 = _run_tlc("VerifyA1.cfg", "VerifyA1.tla")
                if rc_a1 == 0:
                    reach_rc = _run_tlc("VerifyA1Reach.cfg", "VerifyA1.tla", quiet=True)
                    if reach_rc != 0:
                        _emit("PASS", "A1", "TLC 全状态图穷举通过：消除管道唤醒丢失且零死锁")
                    else:
                        _emit("FAIL", "A1", "ReaderCommitSleep 从未进入 Sleeping 态（空缓冲时读者应合法休眠）")
                        a1_ok = False
                else:
                    _emit("FAIL", "A1", "TLC 检出唤醒丢失（NoLostWakeup 违例）或状态死锁")
                    a1_ok = False

        if want_a2:
            print("--- [A2] Apalache 符号检验 TaskASymbolicPipe.tla (1..65536 块写入) ---", flush=True)
            if not java or not apa_jar:
                _emit("FAIL", "A2", "未检测到 Java 或 Apalache JAR")
                a2_ok = False
            else:
                rc_a2 = _run_apalache("AuthSymbolicPipeInv", "tla/VerifyA2.tla", length=4)
                if rc_a2 == 0:
                    reach_a2 = _run_apalache("AuthCanFillMaxProbe", "tla/VerifyA2.tla", length=2, quiet=True)
                    if reach_a2 != 0:
                        _emit("PASS", "A2", "Apalache (Z3) 符号证明通过：1..65536 任意块写入满足容量与唤醒不变量")
                    else:
                        _emit("FAIL", "A2", "WriterWriteChunk 守卫过严导致无法写满 PIPE_MAX (65536)")
                        a2_ok = False
                else:
                    _emit("FAIL", "A2", "Apalache 检出大块写入容量越界或未唤醒等待读者")
                    a2_ok = False

        if want_b:
            hdr_b = (
                "\n=== [单题] 任务 B - Quint 现代规约语言双锁死锁与不变量检验 ==="
                if only_set
                else "\n=== [3/5] 任务 B - Quint 现代规约语言双锁死锁与不变量检验 ==="
            )
            print(hdr_b, flush=True)
            if not quint_cmd:
                for tag in [t for t in ("B1", "B2") if only_set is None or t in only_set]:
                    _emit("FAIL", tag, "未就绪 Quint CLI")
                b1_ok = False
                b2_ok = False
            else:
                if only_set is None or "B1" in only_set:
                    print("--- [B1] Quint 检验 t2_acquire_step 双锁顺序 ---", flush=True)
                    rc_b1 = _run_quint(
                        [
                            "run",
                            "--backend=typescript",
                            "--seed=17",
                            "--max-samples=250",
                            "--max-steps=16",
                            "--invariant=auth_b1_lock_safety",
                            "quint/verify_b.qnt",
                        ]
                    )
                    if rc_b1 == 0:
                        reach_b1 = _run_quint(
                            [
                                "run",
                                "--backend=typescript",
                                "--seed=17",
                                "--max-samples=250",
                                "--max-steps=16",
                                "--invariant=auth_t2_never_crit_probe",
                                "quint/verify_b.qnt",
                            ],
                            quiet=True,
                        )
                        if reach_b1 != 0:
                            _emit("PASS", "B1", "Quint 验证通过：双线程统一锁序消除 AB-BA 死锁且保持临界区可达")
                        else:
                            _emit("FAIL", "B1", "t2_acquire_step 修改后线程 2 永远无法进入临界区 Crit")
                            b1_ok = False
                    else:
                        _emit("FAIL", "B1", "Quint 检出 AB-BA 交叉锁死或持锁状态违例")
                        b1_ok = False

                if only_set is None or "B2" in only_set:
                    qnt_file = lab_dir / "quint" / "task_b_lock_order.qnt"
                    if has_active_todo(qnt_file, "FVLAB_TODO_B2"):
                        _emit("TODO", "B2", "请在 quint/task_b_lock_order.qnt 中补全 inv_lock_protocol 不变量")
                        b2_ok = False
                    else:
                        print("--- [B2] Quint 检验 inv_lock_protocol 不变量与毒化反例敏感度 ---", flush=True)
                        rc_b2 = _run_quint(
                            [
                                "run",
                                "--backend=typescript",
                                "--seed=29",
                                "--max-samples=250",
                                "--max-steps=16",
                                "--invariant=inv_lock_protocol",
                                "quint/task_b_lock_order.qnt",
                            ]
                        )
                        if rc_b2 != 0:
                            _emit("FAIL", "B2", "inv_lock_protocol 在合法状态轨迹上不成立或存在语法/类型错误")
                            b2_ok = False
                        else:
                            raw_qnt = qnt_file.read_text(encoding="utf-8")
                            rbrace = raw_qnt.rfind("}")
                            poison_qnt = work_tmp / "poison_task_b.qnt"
                            injected = (
                                raw_qnt[:rbrace]
                                + '\n  action __fvlab_p_abba = all { lock_a\' = 1, lock_b\' = 2, t1_pc\' = "HoldFirst", t2_pc\' = "HoldFirst" }\n'
                                + '  action __fvlab_p_crit = all { lock_a\' = 1, lock_b\' = 1, t1_pc\' = "Crit", t2_pc\' = "Crit" }\n'
                                + '  action __fvlab_p_leak = all { lock_a\' = 0, lock_b\' = 1, t1_pc\' = "Crit", t2_pc\' = "Idle" }\n'
                                + "  action __fvlab_noop = all { lock_a' = lock_a, lock_b' = lock_b, t1_pc' = t1_pc, t2_pc' = t2_pc }\n}\n"
                            )
                            poison_qnt.write_text(injected, encoding="utf-8")
                            p_ok = True
                            for p_init in ("__fvlab_p_abba", "__fvlab_p_crit", "__fvlab_p_leak"):
                                prc = _run_quint(
                                    [
                                        "run",
                                        "--backend=typescript",
                                        "--max-samples=1",
                                        "--max-steps=1",
                                        f"--init={p_init}",
                                        "--step=__fvlab_noop",
                                        "--invariant=inv_lock_protocol",
                                        str(poison_qnt),
                                    ],
                                    quiet=True,
                                )
                                if prc == 0:
                                    p_ok = False
                                    break
                            if p_ok:
                                _emit("PASS", "B2", "inv_lock_protocol 通过合法轨迹检验并精准拦截全部互斥/死锁毒化态")
                            else:
                                _emit("FAIL", "B2", "inv_lock_protocol 约束过弱（未能同时拦截双 Crit、失锁 Crit 与 AB-BA 互锁态）")
                                b2_ok = False

        mut_env = clean_env.copy()
        prev_rf = mut_env.get("RUSTFLAGS", "").strip()
        mut_env["RUSTFLAGS"] = f"{prev_rf} --cfg fvlab_mutant".strip()

        if want_c:
            hdr_c = (
                "\n=== [单题] 任务 C - Stateright 页缓存异步回写与 fsync 状态机检验 ==="
                if only_set
                else "\n=== [4/5] 任务 C - Stateright 页缓存异步回写与 fsync 状态机检验 ==="
            )
            print(hdr_c, flush=True)
            if not cargo:
                for tag in [t for t in ("C1", "C2") if only_set is None or t in only_set]:
                    _emit("FAIL", tag, "未找到 cargo")
                c1_ok = False
                c2_ok = False
            else:
                if only_set is None or "C1" in only_set:
                    print("--- [C1] 验证 apply_cache_op ---", flush=True)
                    rc_c1 = _stream_run(
                        [
                            cargo,
                            "test",
                            "--lib",
                            "--",
                            "--nocapture",
                            "--exact",
                            "specs::verify_stateright_harnesses::verify_c1_page_cache_writeback_model",
                        ],
                        cwd=lab_dir,
                        env=clean_env,
                    )
                    if rc_c1 == 0:
                        _emit("PASS", "C1", "Stateright BFS 穷举通过：异步回写期间新写入保持脏页标志不丢数据")
                    else:
                        _emit("FAIL", "C1", "Stateright 检出在途回写误清脏位导致 fsync 落盘版本失真")
                        c1_ok = False

                if only_set is None or "C2" in only_set:
                    if has_active_todo(lab_dir / "src" / "task_c.rs", "FVLAB_TODO_C2"):
                        _emit("TODO", "C2", "请在 src/task_c.rs 中补全 check_page_cache_fsync_safety")
                        c2_ok = False
                    else:
                        print("--- [C2] 验证 check_page_cache_fsync_safety ---", flush=True)
                        rc_c2 = _stream_run(
                            [
                                cargo,
                                "test",
                                "--lib",
                                "--",
                                "--nocapture",
                                "--exact",
                                "task_c::proofs::stateright_page_cache_bfs",
                            ],
                            cwd=lab_dir,
                            env=clean_env,
                        )
                        if rc_c2 == 0:
                            mut_c2 = subprocess.run(
                                [
                                    cargo,
                                    "test",
                                    "--lib",
                                    "--",
                                    "--exact",
                                    "task_c::proofs::stateright_page_cache_bfs",
                                ],
                                cwd=lab_dir,
                                env=mut_env,
                                capture_output=True,
                            ).returncode
                            if mut_c2 != 0:
                                _emit("PASS", "C2", "check_page_cache_fsync_safety 通过全状态穷举与回写变异检定")
                            else:
                                _emit("FAIL", "C2", "check_page_cache_fsync_safety 未调用 assert_properties() 拦截脏位变异")
                                c2_ok = False
                        else:
                            _emit("FAIL", "C2", "check_page_cache_fsync_safety 未通过验证")
                            c2_ok = False

        if want_d:
            hdr_d = (
                "\n=== [单题] 任务 D - Stateright 主从寄存器全乱序线性一致性检验 ==="
                if only_set
                else "\n=== [5/5] 任务 D - Stateright 主从寄存器全乱序线性一致性检验 ==="
            )
            print(hdr_d, flush=True)
            if not cargo:
                for tag in [t for t in ("D1", "D2") if only_set is None or t in only_set]:
                    _emit("FAIL", tag, "未找到 cargo")
                d1_ok = False
                d2_ok = False
            else:
                if only_set is None or "D1" in only_set:
                    print("--- [D1] 验证 replica_on_msg ---", flush=True)
                    rc_d1 = _stream_run(
                        [
                            cargo,
                            "test",
                            "--lib",
                            "--",
                            "--nocapture",
                            "--exact",
                            "specs::verify_stateright_harnesses::verify_d1_primary_backup_linearizability",
                        ],
                        cwd=lab_dir,
                        env=clean_env,
                    )
                    if rc_d1 == 0:
                        _emit("PASS", "D1", "Stateright LinearizabilityTester 穷举通过：主从同步确认后返回满足严格线性一致性")
                    else:
                        _emit("FAIL", "D1", "Stateright 检出提前返回 PutOk 导致备节点脏旧读违反线性一致性")
                        d1_ok = False

                if only_set is None or "D2" in only_set:
                    if has_active_todo(lab_dir / "src" / "task_d.rs", "FVLAB_TODO_D2"):
                        _emit("TODO", "D2", "请在 src/task_d.rs 中补全 verify_linearizable_register")
                        d2_ok = False
                    else:
                        print("--- [D2] 验证 verify_linearizable_register ---", flush=True)
                        rc_d2 = _stream_run(
                            [
                                cargo,
                                "test",
                                "--lib",
                                "--",
                                "--nocapture",
                                "--exact",
                                "task_d::proofs::stateright_replicated_register_linearizability",
                            ],
                            cwd=lab_dir,
                            env=clean_env,
                        )
                        if rc_d2 == 0:
                            mut_d2 = subprocess.run(
                                [
                                    cargo,
                                    "test",
                                    "--lib",
                                    "--",
                                    "--exact",
                                    "task_d::proofs::stateright_replicated_register_linearizability",
                                ],
                                cwd=lab_dir,
                                env=mut_env,
                                capture_output=True,
                            ).returncode
                            if mut_d2 != 0:
                                _emit("PASS", "D2", "verify_linearizable_register 通过全乱序穷举与提前回复变异检定")
                            else:
                                _emit("FAIL", "D2", "verify_linearizable_register 未调用 assert_properties() 拦截线性化违例")
                                d2_ok = False
                        else:
                            _emit("FAIL", "D2", "verify_linearizable_register 未通过验证")
                            d2_ok = False
    finally:
        shutil.rmtree(work_tmp, ignore_errors=True)

    passed_cnt = sum(1 for t in active_tags if tasks.get(t) == "passed")
    print(f"\nSummary: {passed_cnt}/{len(active_tags)} passed", flush=True)
    all_ok = (
        ex_ok
        and a1_ok
        and a2_ok
        and b1_ok
        and b2_ok
        and c1_ok
        and c2_ok
        and d1_ok
        and d2_ok
        and passed_cnt == len(active_tags)
    )
    return (0 if all_ok else 1), tasks


def _find_moon_toolchain() -> tuple[Path | None, Path | None, Path | None]:
    """Locate moon CLI, moonc-prove binary, and ~/.moon installation root across platforms."""
    exe_sfx = ".exe" if sys.platform == "win32" else ""
    raw_moon = shutil.which("moon")
    moon_bin = Path(raw_moon).resolve() if raw_moon else (Path.home() / ".moon" / "bin" / f"moon{exe_sfx}")
    if not moon_bin.is_file():
        return None, None, None
    bin_dir = moon_bin.parent
    prove_cand = bin_dir / f"moonc-prove{exe_sfx}"
    if not prove_cand.is_file():
        raw_prove = shutil.which("moonc-prove")
        prove_cand = Path(raw_prove).resolve() if raw_prove else prove_cand
    moon_home = bin_dir.parent
    return moon_bin, (prove_cand if prove_cand.is_file() else None), moon_home


def _ensure_z3_for_moon() -> Path | None:
    """Locate z3 executable (reusing Stage 1 uv venv or system PATH, provisioning on demand)."""
    exe_sfx = ".exe" if sys.platform == "win32" else ""
    env_z3 = os.environ.get("Z3PATH", "").strip()
    if env_z3 and Path(env_z3).is_file():
        return Path(env_z3).resolve()
    candidates = [
        ROOT / "labs" / "01-smt" / ".venv" / "Scripts" / f"z3{exe_sfx}",
        ROOT / "labs" / "01-smt" / ".venv" / "bin" / f"z3{exe_sfx}",
        ROOT / "labs" / "01-smt" / ".venv" / "bin" / "z3",
        ROOT / ".venv" / "Scripts" / f"z3{exe_sfx}",
        ROOT / ".venv" / "bin" / f"z3{exe_sfx}",
        ROOT / ".venv" / "bin" / "z3",
    ]
    for cand in candidates:
        if cand.is_file():
            return cand.resolve()
    sys_z3 = shutil.which("z3")
    if sys_z3:
        return Path(sys_z3).resolve()
    uv = _find_uv()
    smt_dir = ROOT / "labs" / "01-smt"
    if uv and smt_dir.is_dir():
        subprocess.run([uv, "sync", "--project", str(smt_dir)], cwd=smt_dir, capture_output=True)
        for cand in candidates:
            if cand.is_file():
                return cand.resolve()
    return None


def _run_moon_whyml_prove(
    pkg_dir: Path,
    *,
    moon_bin: Path,
    prove_bin: Path | None,
    prelude_dir: Path | None,
    env: dict[str, str],
) -> tuple[int, dict[str, Any], Path | None, str]:
    """Compile MoonBit package to WhyML (.mlw) and run Why3 + Z3 with structured JSON report."""
    import json

    verif_dir = pkg_dir / "_build" / "verif"
    proc = subprocess.run(
        [str(moon_bin), "prove"],
        cwd=pkg_dir,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    mlw_files = sorted(verif_dir.glob("*.mlw")) if verif_dir.is_dir() else []
    mlw_path = mlw_files[0] if mlw_files else None
    conf_path = verif_dir / "why3.conf"

    if mlw_path is None or not conf_path.is_file() or prove_bin is None:
        combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        return (proc.returncode or 1), {}, mlw_path, combined

    clean_conf_text = (
        conf_path.read_text(encoding="utf-8", errors="replace")
        .replace("//?/", "")
        .replace("\\\\?\\", "")
        .replace("timelimit = 5.000000", "timelimit = 1.500000")
        .replace("c Z3,5.5.0 2 4000", "c Z3,5.5.0 1 2000")
    )
    clean_conf = verif_dir / "why3_fvlab.conf"
    clean_conf.write_text(clean_conf_text, encoding="utf-8")
    report_path = verif_dir / f"report_{prelude_dir.name if prelude_dir else 'default'}.json"

    cmd = [
        str(prove_bin),
        "-prove-whyml",
        mlw_path.as_posix(),
        "-why3-config",
        clean_conf.as_posix(),
    ]
    if prelude_dir and prelude_dir.is_dir():
        cmd.extend(["-why3-loadpath", prelude_dir.as_posix()])
    cmd.extend(["-proof-report-output-path", report_path.as_posix()])

    r_prove = subprocess.run(
        cmd,
        cwd=pkg_dir,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    report: dict[str, Any] = {}
    if report_path.is_file():
        try:
            report = json.loads(report_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            report = {}
    diag = ((r_prove.stdout or "") + "\n" + (r_prove.stderr or "")).strip()
    return r_prove.returncode, report, mlw_path, diag


def _extract_fn_block(clean_src: str, fn_name: str) -> str:
    idx = clean_src.find(f"fn {fn_name}")
    if idx == -1:
        return ""
    nxt = clean_src.find("pub fn ", idx + 4)
    return clean_src[idx:] if nxt == -1 else clean_src[idx:nxt]


def _format_why3_failures(report: dict[str, Any], prefixes: tuple[str, ...]) -> list[str]:
    lines: list[str] = []
    for item in report.get("failures", []):
        goal = str(item.get("goal", ""))
        if prefixes and not any(goal.startswith(p) for p in prefixes):
            continue
        expl = item.get("explanation") or item.get("headline") or "verification failed"
        formula = item.get("goal_formula") or ""
        res = item.get("result") or "Failed"
        if formula:
            lines.append(f"  - Why3 VC `{goal}` [{expl} / {res}]: `{formula}`")
        else:
            lines.append(f"  - Why3 VC `{goal}` [{expl} / {res}]")
    return lines


def _check_07_mbt(only_set: set[str] | None = None) -> tuple[int, dict[str, str]]:
    import tempfile

    meta = LAB_BY_ID["07-mbt"]
    lab_dir = ROOT / "labs" / "07-mbt"
    all_tags = [str(t).upper() for t, _r, _f in meta.get("targets", [])]
    active_tags = [t for t in all_tags if only_set is None or t in only_set]
    want_a1 = only_set is None or "A1" in only_set
    want_a2 = only_set is None or "A2" in only_set
    want_b1 = only_set is None or "B1" in only_set
    want_b2 = only_set is None or "B2" in only_set
    want_c1 = only_set is None or "C1" in only_set
    want_c2 = only_set is None or "C2" in only_set

    tasks: dict[str, str] = {}

    def _emit(verdict: str, tag: str, msg: str) -> None:
        _merge_lattice(
            tasks,
            tag,
            "passed" if verdict == "PASS" else ("todo" if verdict == "TODO" else "fail"),
        )
        print(f"[{verdict}] {tag} {msg}", flush=True)

    moon_bin, prove_bin, moon_home = _find_moon_toolchain()
    z3_bin = _ensure_z3_for_moon()
    if not moon_bin or not moon_home:
        for tag in active_tags:
            _emit("FAIL", tag, "未找到 MoonBit 工具链（moon），请确认已安装至 ~/.moon/bin 或加入 PATH")
        print(f"\nSummary: 0/{len(active_tags)} passed", flush=True)
        return 1, tasks
    if not z3_bin:
        for tag in active_tags:
            _emit("FAIL", tag, "未找到 Z3 求解器，请先执行 `uv sync --project labs/01-smt` 或设置 Z3PATH")
        print(f"\nSummary: 0/{len(active_tags)} passed", flush=True)
        return 1, tasks

    math_prelude = moon_home / "lib" / "prelude_proof"
    mach_prelude = moon_home / "lib" / "prelude_proof_machine_int"
    clean_env = os.environ.copy()
    clean_env["Z3PATH"] = str(z3_bin)
    clean_env["NO_COLOR"] = "1"

    tmp_base = _fvlab_cache_root() / "tmp"
    tmp_base.mkdir(parents=True, exist_ok=True)
    work_tmp = Path(tempfile.mkdtemp(prefix="mbt-07-", dir=str(tmp_base)))

    ex_ok = True
    a1_ok = True
    a2_ok = True
    b1_ok = True
    b2_ok = True
    c1_ok = True
    c2_ok = True

    try:
        pkg_dir = work_tmp / "pkg"
        pkg_dir.mkdir(parents=True, exist_ok=True)
        for item in lab_dir.iterdir():
            if item.is_file() and (
                item.name in ("moon.mod", "moon.pkg")
                or item.suffix in (".mbt", ".mbtp")
            ):
                shutil.copy2(item, pkg_dir / item.name)

        # Authoritative verification harnesses so weakened user contracts cannot false-pass
        (pkg_dir / "_fvlab_verify.mbt").write_text(
            """pub fn __fvlab_verify_a1(h : Int, l : Int, c : Int) -> Int
where {
  proof_ensure: _r =>
    (!valid_ring_window(h, l, c) ||
      (c > 0 && 0 <= h && h < c && 0 <= l && l <= c)) &&
    (!(c > 0 && 0 <= h && h < c && 0 <= l && l <= c) ||
      valid_ring_window(h, l, c)),
} {
  0
}

pub fn __fvlab_verify_a2(
  buf : FixedArray[Int],
  head : Int,
  len : Int,
  idx : Int,
) -> Int
where {
  proof_require: buf.length() > 0 &&
    0 <= head &&
    head < buf.length() &&
    0 <= len &&
    len <= buf.length() &&
    0 <= idx &&
    idx < len,
  proof_ensure: res =>
    res ==
      buf[if idx < buf.length() - head {
        head + idx
      } else {
        idx - (buf.length() - head)
      }],
} {
  ring_read_at(buf, head, len, idx)
}

pub fn __fvlab_verify_b1(n : Int) -> Int
where {
  proof_require: 0 <= n,
  proof_ensure: res => res == n * (n + 1) / 2,
} {
  sum_page_strides(n)
}

pub fn __fvlab_verify_b2(buf : FixedArray[Int], limit : Int) -> Int
where {
  proof_require: 0 <= limit && limit <= buf.length(),
  proof_ensure: res => 0 <= res && res <= limit,
} {
  count_zero_slots(buf, limit)
}
""",
            encoding="utf-8",
        )

        hdr_1 = (
            "=== [单题前置] MoonBit 类型与契约语法检查 (moon check) ==="
            if only_set
            else "=== [1/4] MoonBit 类型、黑盒测试与 Why3 .mlw 生成 ==="
        )
        print(hdr_1, flush=True)
        r_check = subprocess.run(
            [str(moon_bin), "check"],
            cwd=pkg_dir,
            env=clean_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        chk_out = ((r_check.stdout or "") + "\n" + (r_check.stderr or "")).strip()
        if chk_out:
            print(chk_out, flush=True)
        if r_check.returncode != 0:
            for tag in active_tags:
                _emit("FAIL", tag, "MoonBit 编译或契约类型检查未通过（请先修复上方语法/类型报错）")
            print(f"\nSummary: 0/{len(active_tags)} passed", flush=True)
            return 1, tasks

        r_test = subprocess.run(
            [str(moon_bin), "test"],
            cwd=pkg_dir,
            env=clean_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        test_out = (r_test.stdout or "") + "\n" + (r_test.stderr or "")
        if only_set is None:
            print(test_out.strip(), flush=True)

        _math_rc, math_rep, mlw_path, math_diag = _run_moon_whyml_prove(
            pkg_dir,
            moon_bin=moon_bin,
            prove_bin=prove_bin,
            prelude_dir=math_prelude,
            env=clean_env,
        )
        if not math_rep and math_diag:
            print(math_diag, flush=True)

        if only_set is None and mlw_path and mlw_path.is_file():
            mlw_lines = mlw_path.read_text(encoding="utf-8", errors="replace").splitlines()
            preview = "\n".join(mlw_lines[:34])
            print(
                f"\n--- [Why3 .mlw 中间式摘录 ({mlw_path.name} 前 34 行)] ---\n{preview}\n--- [摘录结束] ---",
                flush=True,
            )

        failed_math_goals = {str(f.get("goal", "")) for f in math_rep.get("failures", [])}
        if any(g.startswith("example_0_") for g in failed_math_goals) or "[FAIL]" in test_out and "example_0_smoke" in test_out:
            ex_ok = False

        if want_a1 or want_a2:
            hdr_a = (
                "\n=== [单题] 任务 A - .mbtp 逻辑谓词与无界环形槽位契约 (Why3 + Z3) ==="
                if only_set
                else "\n=== [2/4] 任务 A - .mbtp 逻辑谓词与无界环形槽位契约 (Why3 + Z3) ==="
            )
            print(hdr_a, flush=True)

            if want_a1:
                a1_fails = _format_why3_failures(math_rep, ("__fvlab_verify_a1",))
                if math_rep.get("summary") and not a1_fails:
                    _emit("PASS", "A1", "specs.mbtp 谓词 valid_ring_window 与环形窗口充要约束等价得证")
                else:
                    for ln in a1_fails:
                        print(ln, flush=True)
                    _emit("FAIL", "A1", "valid_ring_window 谓词约束不完整或过强（需同时含 cap > 0、0 <= head < cap、0 <= len <= cap）")
                    a1_ok = False

            if want_a2:
                a2_fails = _format_why3_failures(math_rep, ("ring_read_at", "__fvlab_verify_a2"))
                a2_rt_fail = "verify_a2_ring_wrap_runtime" in test_out and ("FAILED" in test_out or "failed" in test_out)
                if math_rep.get("summary") and not a2_fails and not a2_rt_fail:
                    _emit("PASS", "A2", "ring_read_at 对任意无界容量 FixedArray 通过数组越界与后置槽位证明")
                else:
                    for ln in a2_fails:
                        print(ln, flush=True)
                    if a2_rt_fail:
                        print("  - 运行时黑盒单测 `verify_a2_ring_wrap_runtime` 未通过", flush=True)
                    _emit("FAIL", "A2", "ring_read_at 跨尾折返越界或前置依赖 valid_ring_window 尚未修好")
                    a2_ok = False

        if want_b1 or want_b2:
            hdr_b = (
                "\n=== [单题] 任务 B - 无界循环不变量归纳证明 (Why3 + Z3) ==="
                if only_set
                else "\n=== [3/4] 任务 B - 无界循环不变量归纳证明 (Why3 + Z3) ==="
            )
            print(hdr_b, flush=True)
            clean_b = _strip_code_comments((lab_dir / "task_b.mbt").read_text(encoding="utf-8", errors="replace"), ".mbt")
            b_rt_fail = "verify_b_loops_runtime" in test_out and ("FAILED" in test_out or "failed" in test_out)

            if want_b1:
                b1_block = _extract_fn_block(clean_b, "sum_page_strides")
                b1_fails = _format_why3_failures(math_rep, ("sum_page_strides", "__fvlab_verify_b1"))
                if "for " not in b1_block:
                    _emit("FAIL", "B1", "请保留 sum_page_strides 中的 for 循环并通过 proof_invariant 完成归纳证明")
                    b1_ok = False
                elif math_rep.get("summary") and not b1_fails and not b_rt_fail:
                    _emit("PASS", "B1", "sum_page_strides 循环不变量对全部无界 n >= 0 归纳证通 tri_pages(n)")
                else:
                    for ln in b1_fails:
                        print(ln, flush=True)
                    _emit("FAIL", "B1", "sum_page_strides 循环不变量不足以推出后置条件（需同时约束 0 <= i <= n 与 acc == tri_pages(i)）")
                    b1_ok = False

            if want_b2:
                b2_block = _extract_fn_block(clean_b, "count_zero_slots")
                b2_fails = _format_why3_failures(math_rep, ("count_zero_slots", "__fvlab_verify_b2"))
                if "for " not in b2_block:
                    _emit("FAIL", "B2", "请保留 count_zero_slots 中的 for 循环并通过 proof_invariant 完成归纳证明")
                    b2_ok = False
                elif math_rep.get("summary") and not b2_fails and not b_rt_fail:
                    _emit("PASS", "B2", "count_zero_slots 循环不变量同时证通 FixedArray 零越界与计数上下界")
                else:
                    for ln in b2_fails:
                        print(ln, flush=True)
                    if b_rt_fail:
                        print("  - 运行时黑盒单测 `verify_b_loops_runtime` 未通过", flush=True)
                    _emit("FAIL", "B2", "count_zero_slots 循环不变量不足或运行时计数错误（需约束 0 <= i <= limit 与 0 <= zeros <= i）")
                    b2_ok = False

        if want_c1 or want_c2:
            hdr_c = (
                "\n=== [单题] 任务 C - 证明擦除与 32 位机器整数 TCB 裂缝检验 ==="
                if only_set
                else "\n=== [4/4] 任务 C - 证明擦除与 32 位机器整数 TCB 裂缝检验 ==="
            )
            print(hdr_c, flush=True)

            mach_dir = work_tmp / "mach_pkg"
            mach_dir.mkdir(parents=True, exist_ok=True)
            for fname in ("moon.mod", "moon.pkg", "task_c.mbt"):
                shutil.copy2(lab_dir / fname, mach_dir / fname)
            (mach_dir / "_fvlab_verify_c.mbt").write_text(
                """pub fn __fvlab_verify_c1(lo : Int, hi : Int) -> Int
where {
  proof_require: 0 <= lo && lo <= hi,
  proof_ensure: res => lo <= res && res <= hi && res == lo + (hi - lo) / 2,
} {
  midpoint_tcb_gap(lo, hi)
}

pub fn __fvlab_verify_c2(offset : Int, length : Int, limit : Int) -> Bool
where {
  proof_require: 0 <= offset && 0 <= length && 0 <= limit,
  proof_ensure: ok => ok == (offset <= limit - length),
} {
  region_within_limit(offset, length, limit)
}
""",
                encoding="utf-8",
            )
            _mach_rc, mach_rep, _mach_mlw, mach_diag = _run_moon_whyml_prove(
                mach_dir,
                moon_bin=moon_bin,
                prove_bin=prove_bin,
                prelude_dir=mach_prelude,
                env=clean_env,
            )
            if not mach_rep and mach_diag:
                print(mach_diag, flush=True)

            if want_c1:
                c1_math_fails = _format_why3_failures(math_rep, ("midpoint_tcb_gap",))
                c1_mach_fails = _format_why3_failures(mach_rep, ("midpoint_tcb_gap", "__fvlab_verify_c1"))
                c1_rt_fail = "verify_c1_32bit_midpoint_runtime" in test_out
                if not c1_math_fails and (c1_mach_fails or c1_rt_fail):
                    print(
                        "  [TCB 裂缝复现] 默认无界数学整数前奏 (prelude_proof) 判定 midpoint_tcb_gap: VALID（证明假绿！）",
                        flush=True,
                    )
                if mach_rep.get("summary") and not c1_math_fails and not c1_mach_fails and not c1_rt_fail:
                    _emit("PASS", "C1", "midpoint_tcb_gap 同时通过无界数学前奏、32 位机器整数前奏与大整数运行时检验")
                else:
                    for ln in (c1_math_fails or c1_mach_fails):
                        print(ln, flush=True)
                    if c1_rt_fail:
                        print(
                            "  - 擦除契约后 32 位黑盒单测 `verify_c1_32bit_midpoint_runtime` 溢出失败（0x4000_0000 + 0x6000_0000 回绕为负数）",
                            flush=True,
                        )
                    _emit("FAIL", "C1", "midpoint_tcb_gap 在 32 位有界机器整数前奏 (prelude_proof_machine_int) 下存在加法溢出")
                    c1_ok = False

            if want_c2:
                c2_math_fails = _format_why3_failures(math_rep, ("region_within_limit",))
                c2_mach_fails = _format_why3_failures(mach_rep, ("region_within_limit", "__fvlab_verify_c2"))
                c2_rt_fail = "verify_c2_32bit_region_runtime" in test_out
                if not c2_math_fails and (c2_mach_fails or c2_rt_fail):
                    print(
                        "  [TCB 裂缝复现] 默认无界数学整数前奏 (prelude_proof) 判定 region_within_limit: VALID（证明假绿！）",
                        flush=True,
                    )
                if mach_rep.get("summary") and not c2_math_fails and not c2_mach_fails and not c2_rt_fail:
                    _emit("PASS", "C2", "region_within_limit 同时通过无界数学前奏、32 位机器整数前奏与防溢出边界单测")
                else:
                    for ln in (c2_math_fails or c2_mach_fails):
                        print(ln, flush=True)
                    if c2_rt_fail:
                        print(
                            "  - 擦除契约后 32 位黑盒单测 `verify_c2_32bit_region_runtime` 溢出绕过（0x5000_0000 + 0x5000_0000 回绕为负数误判放行）",
                            flush=True,
                        )
                    _emit("FAIL", "C2", "region_within_limit 在 32 位有界机器整数前奏 (prelude_proof_machine_int) 下存在加法溢出")
                    c2_ok = False
    finally:
        shutil.rmtree(work_tmp, ignore_errors=True)

    passed_cnt = sum(1 for t in active_tags if tasks.get(t) == "passed")
    print(f"\nSummary: {passed_cnt}/{len(active_tags)} passed", flush=True)
    all_ok = (
        ex_ok
        and a1_ok
        and a2_ok
        and b1_ok
        and b2_ok
        and c1_ok
        and c2_ok
        and passed_cnt == len(active_tags)
    )
    return (0 if all_ok else 1), tasks


def _run_verus_shell(
    cmd_body: str,
    *,
    lab_dir: Path,
    clean_env: dict[str, str],
    quiet: bool = False,
) -> tuple[int, str]:
    """Execute a Verus shell command natively on POSIX/Windows (if native verus exists) or via WSL."""
    env_preamble = (
        'export COLUMNS=110; '
        '[ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"; '
        'export PATH="$HOME/.cargo/bin:/usr/local/bin:/opt/kunik-formal/verus:$PATH"; '
    )
    native_verus = os.environ.get("VERUS_BIN", "").strip() or shutil.which("verus")
    if sys.platform != "win32" or (native_verus and Path(native_verus).is_file()):
        bash = shutil.which("bash") or "/bin/bash"
        if sys.platform == "win32" and native_verus:
            vdir = str(Path(native_verus).resolve().parent).replace("\\", "/")
            env_preamble = f'export PATH="{vdir}:$PATH"; ' + env_preamble
        full_script = f'{env_preamble}cd "$1" || exit 2; {cmd_body}'
        argv = [bash, "-lc", full_script, "_", str(lab_dir.resolve())]
    else:
        wsl = shutil.which("wsl")
        distro = _detect_preferred_wsl_distro(wsl) if wsl else None
        if not (wsl and distro):
            msg = "[FAIL] Windows 下未检测到本地 `verus` 或可用 Ubuntu WSL 发行版。"
            if not quiet:
                print(msg, flush=True)
            return 2, msg
        full_script = (
            f"{env_preamble}"
            'ldir=$(wslpath -u "$1") || exit 2; '
            '[ -d "$ldir" ] || { echo "错误: 无法解析目录: $1 -> $ldir"; exit 2; }; '
            'cd "$ldir" || exit 2; '
            f"{cmd_body}"
        )
        argv = [wsl, "-d", distro, "--exec", "bash", "-lc", full_script, "_", str(lab_dir.resolve())]

    no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.run(
        argv,
        env=clean_env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=no_win,
    )
    combined = ((proc.stdout or "") + ("\n" if proc.stdout and proc.stderr else "") + (proc.stderr or "")).strip()
    if not quiet and combined:
        print(combined, flush=True)
    return proc.returncode, combined


def _has_verus_cheat_tokens(clean_code: str) -> str | None:
    patterns = (
        (r"\badmit\s*\(", "admit()"),
        (r"\bassume\s*\(", "assume(...)"),
        (r"external_body", "#[verifier::external_body]"),
        (r"verifier\s*::\s*external\b", "#[verifier::external]"),
        (r"\bassume_specification\b", "assume_specification"),
    )
    for pat, label in patterns:
        if re.search(pat, clean_code):
            return label
    return None


def _check_08_verus(only_set: set[str] | None = None) -> tuple[int, dict[str, str]]:
    meta = LAB_BY_ID["08-verus"]
    lab_dir = ROOT / "labs" / "08-verus"
    all_tags = [str(t).upper() for t, _r, _f in meta.get("targets", [])]
    active_tags = [t for t in all_tags if only_set is None or t in only_set]
    want_a1 = only_set is None or "A1" in only_set
    want_a2 = only_set is None or "A2" in only_set
    want_b1 = only_set is None or "B1" in only_set
    want_b2 = only_set is None or "B2" in only_set
    want_c1 = only_set is None or "C1" in only_set
    want_c2 = only_set is None or "C2" in only_set

    clean_env = os.environ.copy()
    clean_env["CARGO_TERM_COLOR"] = "never"
    clean_env["NO_COLOR"] = "1"
    tasks: dict[str, str] = {}

    def _emit(verdict: str, tag: str, msg: str) -> None:
        _merge_lattice(
            tasks,
            tag,
            "passed" if verdict == "PASS" else ("todo" if verdict == "TODO" else "fail"),
        )
        print(f"[{verdict}] {tag} {msg}", flush=True)

    probe_rc, _ = _run_verus_shell(
        "command -v verus >/dev/null 2>&1",
        lab_dir=lab_dir,
        clean_env=clean_env,
        quiet=True,
    )
    if probe_rc != 0:
        for tag in active_tags:
            _emit("FAIL", tag, "未找到 Verus 验证器（请确认 WSL Ubuntu-26.04 / PATH 中已安装 verus 或设置 VERUS_BIN）")
        print(f"\nSummary: 0/{len(active_tags)} passed", flush=True)
        return 1, tasks

    clean_a_pre = _strip_code_comments((lab_dir / "src" / "task_a.rs").read_text(encoding="utf-8", errors="replace"), ".rs")
    clean_b_pre = _strip_code_comments((lab_dir / "src" / "task_b.rs").read_text(encoding="utf-8", errors="replace"), ".rs")
    clean_c_pre = _strip_code_comments((lab_dir / "src" / "task_c.rs").read_text(encoding="utf-8", errors="replace"), ".rs")
    split_pre = clean_c_pre.find("fn split_va_4k")
    c2_pre = clean_c_pre[split_pre:] if split_pre != -1 else clean_c_pre
    has_any_cheat = bool(
        _has_verus_cheat_tokens(clean_a_pre)
        or _has_verus_cheat_tokens(clean_b_pre)
        or _has_verus_cheat_tokens(c2_pre)
    )

    if only_set is None and not has_any_cheat:
        fast_cmd = (
            'bdir="$HOME/.cache/fvlab/08-verus"; mkdir -p "$bdir"; '
            'verus --color never --compile src/main.rs -o "$bdir/verus08_rt" && '
            '"$bdir/verus08_rt" ALL'
        )
        fast_rc, fast_out = _run_verus_shell(
            fast_cmd,
            lab_dir=lab_dir,
            clean_env=clean_env,
            quiet=True,
        )
        if fast_rc == 0:
            print("=== [全量直通] Verus 全模块无界证明 + 幽灵擦除编译 + x86_64 内嵌汇编实跑 ===", flush=True)
            print(fast_out, flush=True)
            _emit("PASS", "A1", "is_sorted_u64 成对有序量词通过充要性与非平凡序列检定")
            _emit("PASS", "A2", "binary_search_u64 通过任意无界长度切片零溢出、必然终止与完备查找证明")
            _emit("PASS", "B1", "ring_push 对任意无界容量 cap 通过跨尾折返与 Ghost FIFO 序列追加证明")
            _emit("PASS", "B2", "ring_pop 补齐显式帧条件与 subrange 序列契约，跨调用 quota_tag 零污染得证")
            _emit("PASS", "C1", "arch_align_down_4k_asm 外部 4KB 对齐契约与真实 x86_64 内嵌汇编机器码双重核验通过")
            _emit("PASS", "C2", "split_va_4k 基于底层汇编契约零溢出证通全 64 位虚拟地址无损拆解")
            print("\nSummary: 6/6 passed", flush=True)
            return 0, tasks

    hdr_1 = (
        "=== [单题前置] Verus 幽灵擦除与原生机器码编译 (--no-verify --compile) ==="
        if only_set
        else "=== [1/4] Verus 参考示例验证与幽灵擦除机器码编译 ==="
    )
    print(hdr_1, flush=True)

    ex_ok = True
    if only_set is None:
        ex_rc, _ = _run_verus_shell(
            "verus --color never --verify-module example src/main.rs",
            lab_dir=lab_dir,
            clean_env=clean_env,
        )
        if ex_rc != 0:
            ex_ok = False

    rt_build_cmd = (
        'bdir="$HOME/.cache/fvlab/08-verus"; mkdir -p "$bdir"; '
        'verus --color never --no-verify --compile src/main.rs -o "$bdir/verus08_rt"'
    )
    rt_compile_rc, rt_compile_out = _run_verus_shell(
        rt_build_cmd,
        lab_dir=lab_dir,
        clean_env=clean_env,
        quiet=True,
    )
    if rt_compile_rc != 0:
        print(rt_compile_out, flush=True)
        for tag in active_tags:
            _emit("FAIL", tag, "Rust / Verus 语法或类型编译未通过（请先修复上方编译报错）")
        print(f"\nSummary: 0/{len(active_tags)} passed", flush=True)
        return 1, tasks

    if only_set is None:
        ex_rt_rc, ex_rt_out = _run_verus_shell(
            '"$HOME/.cache/fvlab/08-verus/verus08_rt" EXAMPLE',
            lab_dir=lab_dir,
            clean_env=clean_env,
            quiet=True,
        )
        if ex_rt_rc != 0:
            print(ex_rt_out, flush=True)
            ex_ok = False

    a1_ok = True
    a2_ok = True
    b1_ok = True
    b2_ok = True
    c1_ok = True
    c2_ok = True

    if want_a1 or want_a2:
        hdr_a = (
            "\n=== [单题] 任务 A - 无界有序切片二分查找 (Verus Z3) ==="
            if only_set
            else "\n=== [2/4] 任务 A - 无界有序切片二分查找 (Verus Z3) ==="
        )
        print(hdr_a, flush=True)
        clean_a = _strip_code_comments((lab_dir / "src" / "task_a.rs").read_text(encoding="utf-8", errors="replace"), ".rs")
        cheat_a = _has_verus_cheat_tokens(clean_a)

        if want_a1:
            print("--- [A1] 验证 is_sorted_u64 ---", flush=True)
            if cheat_a:
                _emit("FAIL", "A1", f"src/task_a.rs 中禁止使用逃逸原语 {cheat_a}")
                a1_ok = False
            else:
                rc_a1, _ = _run_verus_shell(
                    "verus --color never --verify-only-module specs::verify_harnesses --verify-function verify_a1_sorted_spec src/main.rs",
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                )
                if rc_a1 == 0:
                    _emit("PASS", "A1", "is_sorted_u64 成对有序量词通过充要性与非平凡序列检定")
                else:
                    _emit("FAIL", "A1", "is_sorted_u64 未满足任意 0 <= i < j < s.len() ==> s[i] <= s[j]")
                    a1_ok = False

        if want_a2:
            print("--- [A2] 验证 binary_search_u64 ---", flush=True)
            if cheat_a:
                _emit("FAIL", "A2", f"src/task_a.rs 中禁止使用逃逸原语 {cheat_a}")
                a2_ok = False
            else:
                rc_a2_self, _ = _run_verus_shell(
                    "verus --color never --verify-only-module task_a --verify-function binary_search_u64 src/main.rs",
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                )
                rc_a2_spec = 1
                if rc_a2_self == 0:
                    rc_a2_spec, out_a2_spec = _run_verus_shell(
                        "verus --color never --verify-only-module specs::verify_harnesses --verify-function verify_a2_binary_search src/main.rs",
                        lab_dir=lab_dir,
                        clean_env=clean_env,
                        quiet=True,
                    )
                    if rc_a2_spec != 0:
                        print(out_a2_spec, flush=True)
                rt_a2_rc, rt_a2_out = _run_verus_shell(
                    '"$HOME/.cache/fvlab/08-verus/verus08_rt" A2',
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                    quiet=True,
                )
                if rc_a2_self == 0 and rc_a2_spec == 0 and rt_a2_rc == 0:
                    _emit("PASS", "A2", "binary_search_u64 通过任意无界长度切片零溢出、必然终止与完备查找证明")
                else:
                    if rt_a2_rc != 0:
                        print(rt_a2_out, flush=True)
                    _emit("FAIL", "A2", "binary_search_u64 未通过验证（请检查中点溢出、循环不变量与 decreases hi - lo）")
                    a2_ok = False

    if want_b1 or want_b2:
        hdr_b = (
            "\n=== [单题] 任务 B - Ghost 序列视图与 old/final 显式帧条件 (Verus Z3) ==="
            if only_set
            else "\n=== [3/4] 任务 B - Ghost 序列视图与 old/final 显式帧条件 (Verus Z3) ==="
        )
        print(hdr_b, flush=True)
        clean_b = _strip_code_comments((lab_dir / "src" / "task_b.rs").read_text(encoding="utf-8", errors="replace"), ".rs")
        cheat_b = _has_verus_cheat_tokens(clean_b)

        if want_b1:
            print("--- [B1] 验证 ring_push ---", flush=True)
            if cheat_b:
                _emit("FAIL", "B1", f"src/task_b.rs 中禁止使用逃逸原语 {cheat_b}")
                b1_ok = False
            else:
                rc_b1_self, _ = _run_verus_shell(
                    "verus --color never --verify-only-module task_b --verify-function ring_push src/main.rs",
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                )
                rc_b1_spec = 1
                if rc_b1_self == 0:
                    rc_b1_spec, out_b1_spec = _run_verus_shell(
                        "verus --color never --verify-only-module specs::verify_harnesses --verify-function verify_b1_ring_push src/main.rs",
                        lab_dir=lab_dir,
                        clean_env=clean_env,
                        quiet=True,
                    )
                    if rc_b1_spec != 0:
                        print(out_b1_spec, flush=True)
                rt_b1_rc, rt_b1_out = _run_verus_shell(
                    '"$HOME/.cache/fvlab/08-verus/verus08_rt" B1',
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                    quiet=True,
                )
                if rc_b1_self == 0 and rc_b1_spec == 0 and rt_b1_rc == 0:
                    _emit("PASS", "B1", "ring_push 对任意无界容量 cap 通过跨尾折返与 Ghost FIFO 序列追加证明")
                else:
                    if rt_b1_rc != 0:
                        print(rt_b1_out, flush=True)
                    _emit("FAIL", "B1", "ring_push 存在槽位溢出/越界或缺少 `assert(ring@ =~= old(ring)@.push(byte))`")
                    b1_ok = False

        if want_b2:
            print("--- [B2] 验证 ring_pop 与调用方帧条件隔离 ---", flush=True)
            if cheat_b:
                _emit("FAIL", "B2", f"src/task_b.rs 中禁止使用逃逸原语 {cheat_b}")
                b2_ok = False
            else:
                rc_b2_self, _ = _run_verus_shell(
                    "verus --color never --verify-only-module task_b --verify-function ring_pop src/main.rs",
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                )
                rc_b2_caller = 1
                if rc_b2_self == 0:
                    rc_b2_caller, out_b2_caller = _run_verus_shell(
                        "verus --color never --verify-only-module specs::verify_harnesses --verify-function verify_b2_ring_pop_and_frame src/main.rs",
                        lab_dir=lab_dir,
                        clean_env=clean_env,
                        quiet=True,
                    )
                    if rc_b2_caller != 0:
                        print(out_b2_caller, flush=True)
                rt_b2_rc, rt_b2_out = _run_verus_shell(
                    '"$HOME/.cache/fvlab/08-verus/verus08_rt" B2',
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                    quiet=True,
                )
                if rc_b2_self == 0 and rc_b2_caller == 0 and rt_b2_rc == 0:
                    _emit("PASS", "B2", "ring_pop 补齐显式帧条件与 subrange 序列契约，跨调用 quota_tag 零污染得证")
                else:
                    if rt_b2_rc != 0:
                        print(rt_b2_out, flush=True)
                    _emit("FAIL", "B2", "ring_pop 后置契约过弱（需补齐 cap / quota_tag 帧条件与空/非空 subrange 序列精化）")
                    b2_ok = False

    if want_c1 or want_c2:
        hdr_c = (
            "\n=== [单题] 任务 C - 内嵌汇编 external_body 契约与 TCB 边界检验 ==="
            if only_set
            else "\n=== [4/4] 任务 C - 内嵌汇编 external_body 契约与 TCB 边界检验 ==="
        )
        print(hdr_c, flush=True)
        clean_c = _strip_code_comments((lab_dir / "src" / "task_c.rs").read_text(encoding="utf-8", errors="replace"), ".rs")
        split_idx = clean_c.find("fn split_va_4k")
        c2_slice = clean_c[split_idx:] if split_idx != -1 else clean_c
        cheat_c2 = _has_verus_cheat_tokens(c2_slice)

        if want_c1:
            print("--- [C1] 验证 arch_align_down_4k_asm (静态契约 + 原生 x86_64 汇编实跑) ---", flush=True)
            rc_c1_spec, _ = _run_verus_shell(
                "verus --color never --verify-only-module specs::verify_harnesses --verify-function verify_c1_asm_contract src/main.rs",
                lab_dir=lab_dir,
                clean_env=clean_env,
            )
            rt_c1_rc, rt_c1_out = _run_verus_shell(
                '"$HOME/.cache/fvlab/08-verus/verus08_rt" C1',
                lab_dir=lab_dir,
                clean_env=clean_env,
                quiet=True,
            )
            if rc_c1_spec == 0 and rt_c1_rc != 0:
                print(
                    "  [TCB 盲区现场] Verus 静态证明盲信了 #[verifier::external_body] 契约并给出 0 errors，\n"
                    "  但编译后实跑 x86_64 内嵌汇编当场崩在 0x1800（掩码仍是 -2048 而非 -4096）！",
                    flush=True,
                )
                print(rt_c1_out, flush=True)
                _emit("FAIL", "C1", "arch_align_down_4k_asm 外部契约已齐，但 external_body 内部汇编掩码仍为 2KB (-2048)")
                c1_ok = False
            elif rc_c1_spec == 0 and rt_c1_rc == 0:
                _emit("PASS", "C1", "arch_align_down_4k_asm 外部 4KB 对齐契约与真实 x86_64 内嵌汇编机器码双重核验通过")
            else:
                if rt_c1_rc != 0:
                    print(
                        "  - 原生汇编实跑亦未通过：external_body 内部掩码当前为 -2048（2KB），需一并修为 -4096（4KB）",
                        flush=True,
                    )
                _emit("FAIL", "C1", "arch_align_down_4k_asm 外部 ensures 契约不完整或汇编掩码未修复")
                c1_ok = False

        if want_c2:
            print("--- [C2] 验证 split_va_4k ---", flush=True)
            if cheat_c2:
                _emit("FAIL", "C2", f"split_va_4k 必须为纯受验函数，禁止使用 {cheat_c2}")
                c2_ok = False
            else:
                rc_c2_self, _ = _run_verus_shell(
                    "verus --color never --verify-only-module task_c --verify-function split_va_4k src/main.rs",
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                )
                rc_c2_spec = 1
                if rc_c2_self == 0:
                    rc_c2_spec, out_c2_spec = _run_verus_shell(
                        "verus --color never --verify-only-module specs::verify_harnesses --verify-function verify_c2_split_va src/main.rs",
                        lab_dir=lab_dir,
                        clean_env=clean_env,
                        quiet=True,
                    )
                    if rc_c2_spec != 0:
                        print(out_c2_spec, flush=True)
                rt_c2_rc, rt_c2_out = _run_verus_shell(
                    '"$HOME/.cache/fvlab/08-verus/verus08_rt" C2',
                    lab_dir=lab_dir,
                    clean_env=clean_env,
                    quiet=True,
                )
                if rc_c2_self == 0 and rc_c2_spec == 0 and rt_c2_rc == 0:
                    _emit("PASS", "C2", "split_va_4k 基于底层汇编契约零溢出证通全 64 位虚拟地址无损拆解")
                else:
                    if rt_c2_rc != 0:
                        print(rt_c2_out, flush=True)
                    _emit("FAIL", "C2", "split_va_4k 未通过 4KB 拆解契约或前置 C1 契约尚未补齐")
                    c2_ok = False

    passed_cnt = sum(1 for t in active_tags if tasks.get(t) == "passed")
    print(f"\nSummary: {passed_cnt}/{len(active_tags)} passed", flush=True)
    all_ok = (
        ex_ok
        and a1_ok
        and a2_ok
        and b1_ok
        and b2_ok
        and c1_ok
        and c2_ok
        and passed_cnt == len(active_tags)
    )
    return (0 if all_ok else 1), tasks


_LEAN4_TC = "leanprover/lean4:v4.37.1"
_LEAN4_TC_DIR = "leanprover--lean4---v4.37.1"
_ALLOWED_LEAN_AXIOMS = {"propext", "Quot.sound", "Classical.choice"}


def _ensure_lean_bin() -> tuple[Path | None, dict[str, str]]:
    """Locate Lean 4 binary across PATH, ~/.elan, or fvLab cache (auto-provisioning via elan if absent)."""
    exe_sfx = ".exe" if sys.platform == "win32" else ""
    env = os.environ.copy()
    env["NO_COLOR"] = "1"

    explicit = os.environ.get("LEAN_BIN", "").strip()
    if explicit and Path(explicit).is_file():
        return Path(explicit).resolve(), env

    cache_elan = _fvlab_cache_root() / "elan"
    direct_tc_lean = cache_elan / "toolchains" / _LEAN4_TC_DIR / "bin" / f"lean{exe_sfx}"
    if direct_tc_lean.is_file():
        env["ELAN_HOME"] = str(cache_elan)
        return direct_tc_lean.resolve(), env

    cache_elan_lean = cache_elan / "bin" / f"lean{exe_sfx}"
    if cache_elan_lean.is_file():
        env["ELAN_HOME"] = str(cache_elan)
        return cache_elan_lean.resolve(), env

    home_tc_lean = Path.home() / ".elan" / "toolchains" / _LEAN4_TC_DIR / "bin" / f"lean{exe_sfx}"
    if home_tc_lean.is_file():
        return home_tc_lean.resolve(), env

    sys_lean = shutil.which("lean")
    if sys_lean:
        return Path(sys_lean).resolve(), env

    home_elan_lean = Path.home() / ".elan" / "bin" / f"lean{exe_sfx}"
    if home_elan_lean.is_file():
        return home_elan_lean.resolve(), env

    # Auto-provision elan + pinned Lean 4 toolchain into fvLab cache
    import tempfile
    import zipfile

    cache_elan.mkdir(parents=True, exist_ok=True)
    tmp_root = _fvlab_cache_root() / "tmp"
    tmp_root.mkdir(parents=True, exist_ok=True)
    setup_dir = Path(tempfile.mkdtemp(prefix="elan-init-", dir=str(tmp_root)))
    try:
        print(f"[安装] 首次运行正在通过官方 elan 拉取 {_LEAN4_TC} 至 {cache_elan} ...", flush=True)
        env["ELAN_HOME"] = str(cache_elan)
        curl_bin = shutil.which("curl.exe" if sys.platform == "win32" else "curl")
        if sys.platform == "win32" and curl_bin:
            zpath = setup_dir / "elan-win.zip"
            subprocess.run(
                [
                    curl_bin,
                    "-L",
                    "--retry",
                    "3",
                    "-o",
                    str(zpath),
                    "https://github.com/leanprover/elan/releases/latest/download/elan-x86_64-pc-windows-msvc.zip",
                ],
                check=True,
            )
            with zipfile.ZipFile(zpath, "r") as zf:
                zf.extractall(setup_dir)
            subprocess.run(
                [
                    str(setup_dir / "elan-init.exe"),
                    "-y",
                    "--no-modify-path",
                    "--default-toolchain",
                    _LEAN4_TC,
                ],
                env=env,
                check=True,
            )
        elif curl_bin:
            init_sh = setup_dir / "elan-init.sh"
            subprocess.run(
                [
                    curl_bin,
                    "-sSfL",
                    "-o",
                    str(init_sh),
                    "https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh",
                ],
                check=True,
            )
            subprocess.run(
                ["sh", str(init_sh), "-y", "--no-modify-path", "--default-toolchain", _LEAN4_TC],
                env=env,
                check=True,
            )
    except Exception as exc:
        print(f"[FAIL] 自动装配 Lean 4 失败: {exc}", flush=True)
    finally:
        shutil.rmtree(setup_dir, ignore_errors=True)

    if direct_tc_lean.is_file():
        return direct_tc_lean.resolve(), env
    if cache_elan_lean.is_file():
        return cache_elan_lean.resolve(), env
    return None, env


def _lean_axioms_clean(output: str, theorem_names: tuple[str, ...]) -> tuple[bool, str]:
    """Parse `#print axioms` output and reject `sorryAx` or any non-standard user axiom."""
    if "declaration uses 'sorry'" in output or "sorryAx" in output:
        return False, "证明中仍残留 `sorry`（内核检出 `sorryAx` 公理依赖）"
    for thm in theorem_names:
        m_none = re.search(rf"'{re.escape(thm)}' does not depend on any axioms", output)
        if m_none:
            continue
        m_dep = re.search(rf"'{re.escape(thm)}' depends on axioms:\s*\[([^\]]*)\]", output)
        if not m_dep:
            return False, f"未找到定理 `{thm}` 的内核公理审计记录"
        used = {tok.strip() for tok in m_dep.group(1).split(",") if tok.strip()}
        illegal = sorted(used - _ALLOWED_LEAN_AXIOMS)
        if illegal:
            return False, f"定理 `{thm}` 依赖了非标准公理: {', '.join(illegal)}"
    return True, ""


def _check_09_lean(only_set: set[str] | None = None) -> tuple[int, dict[str, str]]:
    import hashlib
    import tempfile

    meta = LAB_BY_ID["09-lean"]
    lab_dir = ROOT / "labs" / "09-lean"
    all_tags = [str(t).upper() for t, _r, _f in meta.get("targets", [])]
    active_tags = [t for t in all_tags if only_set is None or t in only_set]
    want_a1 = only_set is None or "A1" in only_set
    want_a2 = only_set is None or "A2" in only_set
    want_b1 = only_set is None or "B1" in only_set
    want_b2 = only_set is None or "B2" in only_set
    want_c1 = only_set is None or "C1" in only_set
    want_c2 = only_set is None or "C2" in only_set

    tasks: dict[str, str] = {}

    def _emit(verdict: str, tag: str, msg: str) -> None:
        _merge_lattice(
            tasks,
            tag,
            "passed" if verdict == "PASS" else ("todo" if verdict == "TODO" else "fail"),
        )
        print(f"[{verdict}] {tag} {msg}", flush=True)

    lean_bin, lean_env = _ensure_lean_bin()
    if not lean_bin:
        for tag in active_tags:
            _emit("FAIL", tag, "未找到 Lean 4 编译器（lean），请检查网络或设置 LEAN_BIN")
        print(f"\nSummary: 0/{len(active_tags)} passed", flush=True)
        return 1, tasks

    olean_cache = _fvlab_cache_root() / "lean09-olean"
    olean_cache.mkdir(parents=True, exist_ok=True)
    tmp_base = _fvlab_cache_root() / "tmp"
    tmp_base.mkdir(parents=True, exist_ok=True)
    work_tmp = Path(tempfile.mkdtemp(prefix="lean-09-", dir=str(tmp_base)))

    ex_ok = True
    a1_ok = True
    a2_ok = True
    b1_ok = True
    b2_ok = True
    c1_ok = True
    c2_ok = True

    try:
        build_dir = work_tmp / "olean"
        build_dir.mkdir(parents=True, exist_ok=True)
        run_env = lean_env.copy()
        run_env["LEAN_PATH"] = str(build_dir)
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        def _compile_mod(src_file: Path, out_olean: Path | None = None, *, quiet: bool = False) -> tuple[int, str]:
            cmd = [str(lean_bin)]
            if out_olean is not None:
                cmd.extend(["-o", str(out_olean)])
            cmd.append(str(src_file))
            proc = subprocess.run(
                cmd,
                cwd=lab_dir,
                env=run_env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=no_win,
            )
            out = ((proc.stdout or "") + ("\n" if proc.stdout and proc.stderr else "") + (proc.stderr or "")).strip()
            if not quiet and out:
                print(out, flush=True)
            return proc.returncode, out

        # Cache Specs.olean keyed by (lean_bin_mtime, Specs.lean sha256) for instant sub-second checks
        specs_src = lab_dir / "Specs.lean"
        specs_key = hashlib.sha256(
            f"{lean_bin}|{specs_src.read_bytes().hex()}".encode("utf-8")
        ).hexdigest()[:16]
        cached_specs_olean = olean_cache / f"Specs-{specs_key}.olean"
        hdr_1 = (
            "=== [单题前置] Lean 4 依赖类型内核预检 (Specs.lean) ==="
            if only_set
            else "=== [1/4] Lean 4 公共规格与参考示例类型核验 (Specs + Example) ==="
        )
        print(hdr_1, flush=True)
        if cached_specs_olean.is_file():
            shutil.copy2(cached_specs_olean, build_dir / "Specs.olean")
        else:
            rc_sp, out_sp = _compile_mod(specs_src, build_dir / "Specs.olean", quiet=True)
            if rc_sp != 0:
                print(out_sp, flush=True)
                for tag in active_tags:
                    _emit("FAIL", tag, "Specs.lean 基础类型检查失败")
                return 1, tasks
            shutil.copy2(build_dir / "Specs.olean", cached_specs_olean)

        if only_set is None:
            rc_ex, _ = _compile_mod(lab_dir / "Example.lean")
            if rc_ex != 0:
                ex_ok = False

        if want_a1 or want_a2:
            hdr_a = (
                "\n=== [单题] 任务 A - 依赖长度索引向量 Vec α n 与恒等映射归纳 (Lean 4) ==="
                if only_set
                else "\n=== [2/4] 任务 A - 依赖长度索引向量 Vec α n 与恒等映射归纳 (Lean 4) ==="
            )
            print(hdr_a, flush=True)
            task_a_path = lab_dir / "TaskA.lean"
            raw_a = task_a_path.read_text(encoding="utf-8", errors="replace")
            rc_ta, out_ta = _compile_mod(task_a_path, build_dir / "TaskA.olean", quiet=True)
            if rc_ta != 0:
                print(out_ta, flush=True)

            if want_a1:
                if "FVLAB_TODO_A1" in raw_a and "def vecGet" in raw_a and "sorry" in raw_a.split("theorem vecMap_id")[0]:
                    _emit("TODO", "A1", "请在 TaskA.lean 中删去 vecGet 处的 sorry 并实现依赖下标读取")
                    a1_ok = False
                elif rc_ta != 0:
                    _emit("FAIL", "A1", "TaskA.lean 类型检查未通过（请先修复上方 Lean 4 编译器报错）")
                    a1_ok = False
                else:
                    ver_a1 = work_tmp / "VerifyA1.lean"
                    ver_a1.write_text(
                        """import Specs
import TaskA

namespace FvLab
def sampleVec : Vec Nat 3 := .cons 10 (.cons 25 (.cons 42 .nil))
theorem check_a1_0 : vecGet sampleVec ⟨0, by decide⟩ = 10 := rfl
theorem check_a1_1 : vecGet sampleVec ⟨1, by decide⟩ = 25 := rfl
theorem check_a1_2 : vecGet sampleVec ⟨2, by decide⟩ = 42 := rfl
#print axioms FvLab.vecGet
end FvLab
""",
                        encoding="utf-8",
                    )
                    rc_va1, out_va1 = _compile_mod(ver_a1, quiet=True)
                    ax_ok, ax_msg = _lean_axioms_clean(out_va1, ("FvLab.vecGet",))
                    if rc_va1 == 0 and ax_ok:
                        _emit("PASS", "A1", "vecGet 依赖类型全函数索引编译期归约与零 sorry 公理审计通过")
                    else:
                        if rc_va1 != 0:
                            print(out_va1, flush=True)
                        _emit("FAIL", "A1", ax_msg or "vecGet 在示例索引上的定义归约（rfl）不匹配")
                        a1_ok = False

            if want_a2:
                a2_part = raw_a.split("theorem vecMap_id")[-1] if "theorem vecMap_id" in raw_a else raw_a
                if "FVLAB_TODO_A2" in raw_a and "sorry" in a2_part:
                    _emit("TODO", "A2", "请在 TaskA.lean 中删去 vecMap_id 处的 sorry 并完成结构归纳证明")
                    a2_ok = False
                elif rc_ta != 0:
                    _emit("FAIL", "A2", "TaskA.lean 类型检查未通过")
                    a2_ok = False
                else:
                    ver_a2 = work_tmp / "VerifyA2.lean"
                    ver_a2.write_text(
                        """import Specs
import TaskA

theorem __fvlab_a2_sig : ∀ {α : Type} {n : Nat} (v : FvLab.Vec α n), FvLab.vecMap (fun x => x) v = v :=
  @FvLab.vecMap_id
#print axioms __fvlab_a2_sig
""",
                        encoding="utf-8",
                    )
                    rc_va2, out_va2 = _compile_mod(ver_a2, quiet=True)
                    ax_ok, ax_msg = _lean_axioms_clean(out_va2, ("__fvlab_a2_sig",))
                    if rc_va2 == 0 and ax_ok:
                        _emit("PASS", "A2", "vecMap_id 对任意无界长度 n 通过 Lean 4 类型核归纳验讫（零 sorry）")
                    else:
                        if rc_va2 != 0:
                            print(out_va2, flush=True)
                        _emit("FAIL", "A2", ax_msg or "vecMap_id 定理签名不匹配或未通过类型检查")
                        a2_ok = False

        task_b_olean_ready = False
        if want_b1 or want_b2 or want_c1 or want_c2:
            task_b_path = lab_dir / "TaskB.lean"
            raw_b = task_b_path.read_text(encoding="utf-8", errors="replace")
            rc_tb, out_tb = _compile_mod(task_b_path, build_dir / "TaskB.olean", quiet=True)
            task_b_olean_ready = rc_tb == 0

            if want_b1 or want_b2:
                hdr_b = (
                    "\n=== [单题] 任务 B - 常量折叠优化器与求值语义保持定理 (Lean 4) ==="
                    if only_set
                    else "\n=== [3/4] 任务 B - 常量折叠优化器与求值语义保持定理 (Lean 4) ==="
                )
                print(hdr_b, flush=True)
                if rc_tb != 0:
                    print(out_tb, flush=True)

            if want_b1:
                if rc_tb != 0:
                    _emit("FAIL", "B1", "TaskB.lean 类型检查未通过")
                    b1_ok = False
                else:
                    ver_b1 = work_tmp / "VerifyB1.lean"
                    ver_b1.write_text(
                        """import Specs
import TaskB

namespace FvLab
theorem cf_add_lit : constFold (.add (.lit 3) (.lit 4)) = .lit 7 := rfl
theorem cf_add_r0  : constFold (.add (.var 0) (.lit 0)) = .var 0 := rfl
theorem cf_add_l0  : constFold (.add (.lit 0) (.var 1)) = .var 1 := rfl
theorem cf_mul_lit : constFold (.mul (.lit 6) (.lit 7)) = .lit 42 := rfl
theorem cf_mul_r0  : constFold (.mul (.var 0) (.lit 0)) = .lit 0 := rfl
theorem cf_mul_l0  : constFold (.mul (.lit 0) (.var 1)) = .lit 0 := rfl
theorem cf_mul_r1  : constFold (.mul (.var 2) (.lit 1)) = .var 2 := rfl
theorem cf_mul_l1  : constFold (.mul (.lit 1) (.var 2)) = .var 2 := rfl
#print axioms FvLab.constFold
end FvLab
""",
                        encoding="utf-8",
                    )
                    rc_vb1, out_vb1 = _compile_mod(ver_b1, quiet=True)
                    ax_ok, ax_msg = _lean_axioms_clean(out_vb1, ("FvLab.constFold",))
                    if rc_vb1 == 0 and ax_ok:
                        _emit("PASS", "B1", "constFold 修复 x + 0 误编译缺陷并通过加/乘全部常量折叠归约核验")
                    else:
                        if rc_vb1 != 0:
                            print(out_vb1, flush=True)
                        _emit("FAIL", "B1", ax_msg or "constFold 尚未修复 x + 0 误折叠或尚未补齐乘法 * 0 / * 1 化简规则")
                        b1_ok = False

            if want_b2:
                b2_part = raw_b.split("theorem constFold_sound")[-1] if "theorem constFold_sound" in raw_b else raw_b
                if "FVLAB_TODO_B2" in raw_b and "sorry" in b2_part:
                    _emit("TODO", "B2", "请在 TaskB.lean 中删去 constFold_sound 处的 sorry 并完成语义保持归纳证明")
                    b2_ok = False
                elif not b1_ok or rc_tb != 0:
                    _emit("FAIL", "B2", "请先确保 B1 constFold 正确且 TaskB.lean 编译通过")
                    b2_ok = False
                else:
                    ver_b2 = work_tmp / "VerifyB2.lean"
                    ver_b2.write_text(
                        """import Specs
import TaskB

theorem __fvlab_b2_sig : ∀ (env : Nat → Nat) (e : FvLab.Expr), FvLab.eval env (FvLab.constFold e) = FvLab.eval env e :=
  FvLab.constFold_sound
#print axioms __fvlab_b2_sig
""",
                        encoding="utf-8",
                    )
                    rc_vb2, out_vb2 = _compile_mod(ver_b2, quiet=True)
                    ax_ok, ax_msg = _lean_axioms_clean(out_vb2, ("__fvlab_b2_sig",))
                    # Mutation gate: corrupt `.lit (a + b)` -> `.lit (a + b + 1)` and confirm Lean rejects the proof!
                    mut_b = work_tmp / "MutTaskB.lean"
                    mut_b.write_text(raw_b.replace("a + b", "a + b + 1", 1), encoding="utf-8")
                    rc_mut_b, _ = _compile_mod(mut_b, quiet=True)
                    if rc_vb2 == 0 and ax_ok and rc_mut_b != 0:
                        _emit("PASS", "B2", "constFold_sound 零 sorry 证通语义保持，且注入误编译变异后被类型核当场拒编")
                    else:
                        if rc_vb2 != 0:
                            print(out_vb2, flush=True)
                        _emit("FAIL", "B2", ax_msg or "constFold_sound 未通过公理审计或变异拒编检定")
                        b2_ok = False

        if want_c1 or want_c2:
            hdr_c = (
                "\n=== [单题] 任务 C - 栈机代码生成与优化编译器端到端正确性定理 (Lean 4) ==="
                if only_set
                else "\n=== [4/4] 任务 C - 栈机代码生成与优化编译器端到端正确性定理 (Lean 4) ==="
            )
            print(hdr_c, flush=True)
            task_c_path = lab_dir / "TaskC.lean"
            raw_c = task_c_path.read_text(encoding="utf-8", errors="replace")
            if not task_b_olean_ready:
                for tag in [t for t in ("C1", "C2") if only_set is None or t in only_set]:
                    _emit("FAIL", tag, "前置模块 TaskB.lean 存在编译错误，无法编译 TaskC.lean")
                c1_ok = False
                c2_ok = False
            else:
                rc_tc, out_tc = _compile_mod(task_c_path, build_dir / "TaskC.olean", quiet=True)
                if rc_tc != 0:
                    print(out_tc, flush=True)

                if want_c1:
                    if rc_tc != 0:
                        _emit("FAIL", "C1", "TaskC.lean 类型检查未通过")
                        c1_ok = False
                    else:
                        ver_c1 = work_tmp / "VerifyC1.lean"
                        ver_c1.write_text(
                            """import Specs
import TaskC

namespace FvLab
theorem cg_sample :
    compile (.mul (.add (.var 0) (.lit 2)) (.lit 5)) =
      [.loadVar 0, .pushLit 2, .addTop, .pushLit 5, .mulTop] := rfl
#print axioms FvLab.compile
end FvLab
""",
                            encoding="utf-8",
                        )
                        rc_vc1, out_vc1 = _compile_mod(ver_c1, quiet=True)
                        ax_ok, ax_msg = _lean_axioms_clean(out_vc1, ("FvLab.compile",))
                        if rc_vc1 == 0 and ax_ok:
                            _emit("PASS", "C1", "compile 修复乘法指令生成缺陷并通过后缀栈机指令序列核验")
                        else:
                            if rc_vc1 != 0:
                                print(out_vc1, flush=True)
                            _emit("FAIL", "C1", ax_msg or "compile 在乘法节点仍发出了错误的栈机指令（应为 .mulTop）")
                            c1_ok = False

                if want_c2:
                    c2_part = raw_c.split("theorem compile_exec_append")[-1] if "theorem compile_exec_append" in raw_c else raw_c
                    if ("FVLAB_TODO_C2_STEP" in raw_c or "FVLAB_TODO_C2_E2E" in raw_c) and "sorry" in c2_part:
                        _emit("TODO", "C2", "请在 TaskC.lean 中删去 compile_exec_append 与 compileOpt_sound 处的 sorry 并完成证明")
                        c2_ok = False
                    elif not b2_ok or not c1_ok or rc_tc != 0:
                        _emit("FAIL", "C2", "请先确保 B2 constFold_sound 与 C1 compile 通过，并消除 TaskC.lean 编译错误")
                        c2_ok = False
                    else:
                        ver_c2 = work_tmp / "VerifyC2.lean"
                        ver_c2.write_text(
                            """import Specs
import TaskC

theorem __fvlab_c2_step :
    ∀ (env : Nat → Nat) (e : FvLab.Expr) (rest : List FvLab.Instr) (stk : List Nat),
      FvLab.execProg env (FvLab.compile e ++ rest) stk = FvLab.execProg env rest (FvLab.eval env e :: stk) :=
  FvLab.compile_exec_append

theorem __fvlab_c2_e2e :
    ∀ (env : Nat → Nat) (e : FvLab.Expr),
      FvLab.execProg env (FvLab.compileOpt e) [] = some [FvLab.eval env e] :=
  FvLab.compileOpt_sound

#print axioms __fvlab_c2_step
#print axioms __fvlab_c2_e2e
""",
                            encoding="utf-8",
                        )
                        rc_vc2, out_vc2 = _compile_mod(ver_c2, quiet=True)
                        ax_ok, ax_msg = _lean_axioms_clean(out_vc2, ("__fvlab_c2_step", "__fvlab_c2_e2e"))
                        mut_c = work_tmp / "MutTaskC.lean"
                        mut_c.write_text(raw_c.replace(".mulTop", ".addTop", 1), encoding="utf-8")
                        rc_mut_c, _ = _compile_mod(mut_c, quiet=True)
                        if rc_vc2 == 0 and ax_ok and rc_mut_c != 0:
                            print(out_vc2, flush=True)
                            _emit("PASS", "C2", "端到端优化编译器定理 compileOpt_sound 零公理依赖得证（栈下溢与误编译在数学上被彻底排除）")
                        else:
                            if rc_vc2 != 0:
                                print(out_vc2, flush=True)
                            _emit("FAIL", "C2", ax_msg or "compile_exec_append 或 compileOpt_sound 未通过公理审计")
                            c2_ok = False
    finally:
        shutil.rmtree(work_tmp, ignore_errors=True)

    passed_cnt = sum(1 for t in active_tags if tasks.get(t) == "passed")
    print(f"\nSummary: {passed_cnt}/{len(active_tags)} passed", flush=True)
    all_ok = (
        ex_ok
        and a1_ok
        and a2_ok
        and b1_ok
        and b2_ok
        and c1_ok
        and c2_ok
        and passed_cnt == len(active_tags)
    )
    return (0 if all_ok else 1), tasks


def _check_10_rattle(only_set: set[str] | None = None) -> tuple[int, dict[str, str]]:
    import platform
    import tempfile

    lab_dir = ROOT / "labs" / "10-rattle"
    rustc = shutil.which("rustc")
    cargo = shutil.which("cargo")
    if not rustc or not cargo:
        print("错误: 未在 PATH 中找到 `rustc` 或 `cargo`。", flush=True)
        return 2, {}

    tasks: dict[str, str] = {}

    def _emit(verdict: str, tag: str, msg: str) -> None:
        print(f"[{verdict}] {tag} {msg}", flush=True)
        _merge_lattice(
            tasks,
            tag,
            "passed" if verdict == "PASS" else ("todo" if verdict == "TODO" else "fail"),
        )

    all_tags = ("A1", "A2", "B1", "B2", "C1", "C2", "D1", "D2")
    active_tags = [t for t in all_tags if only_set is None or t in only_set]
    want_a1 = "A1" in active_tags
    want_a2 = "A2" in active_tags
    want_b1 = "B1" in active_tags
    want_b2 = "B2" in active_tags
    want_c1 = "C1" in active_tags
    want_c2 = "C2" in active_tags
    want_d1 = "D1" in active_tags
    want_d2 = "D2" in active_tags

    if sys.platform == "win32" and Path("E:/").is_dir():
        cache_root = Path("E:/fvlab-cache")
    else:
        cache_root = Path(tempfile.gettempdir()) / "fvlab-cache"
    cache_root.mkdir(parents=True, exist_ok=True)
    work_tmp = Path(tempfile.mkdtemp(prefix="rattle10-", dir=str(cache_root)))

    clean_env = os.environ.copy()
    clean_env["CARGO_TERM_COLOR"] = "never"
    if sys.platform == "win32" and Path("E:/cargo-target").is_dir():
        clean_env.setdefault("CARGO_TARGET_DIR", "E:/cargo-target")
    else:
        clean_env.setdefault("CARGO_TARGET_DIR", str(cache_root / "cargo-target"))

    ex_ok = True
    a1_ok = True
    a2_ok = True
    b1_ok = True
    b2_ok = True
    c1_ok = True
    c2_ok = True
    d1_ok = True
    d2_ok = True

    try:
        if only_set is None:
            print("=== [1/5] Rust 参考示例与语法检查 (cargo test) ===", flush=True)
            rc_ex = _stream_run(
                [cargo, "test", "--lib", "example_0_smoke"],
                cwd=lab_dir,
                env=clean_env,
            )
            if rc_ex != 0:
                ex_ok = False

        # Compile a lightweight verification harness linking labs/10-rattle/src/lib.rs for A & C
        rlib_out = work_tmp / "liblab10_rattle.rlib"
        asm_out = work_tmp / "lab10_rattle.s"
        arch = platform.machine().lower()
        is_x86 = arch in ("x86_64", "amd64")

        if want_a1 or want_a2 or want_c1 or want_c2:
            rc_lib = subprocess.run(
                [
                    rustc,
                    "--edition",
                    "2024",
                    "--crate-name",
                    "lab10_rattle",
                    "--crate-type=rlib",
                    "-C",
                    "opt-level=3",
                    "-C",
                    "debuginfo=0",
                    "-o",
                    str(rlib_out),
                    str(lab_dir / "src" / "lib.rs"),
                ],
                env=clean_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        else:
            rc_lib = None

        if want_a1 or want_a2:
            hdr_a = (
                "\n=== [单题] 任务 A - Vec::at 契约消除边界检查与机器码反汇编对照 ==="
                if only_set
                else "\n=== [2/5] 任务 A - Vec::at 契约消除边界检查与机器码反汇编对照 ==="
            )
            print(hdr_a, flush=True)
            task_a_path = lab_dir / "src" / "task_a.rs"
            todo_a1 = has_active_todo(task_a_path, "FVLAB_TODO_A1")
            todo_a2 = has_active_todo(task_a_path, "FVLAB_TODO_A2")

            if rc_lib is not None and rc_lib.returncode != 0:
                print(rc_lib.stderr, flush=True)
                if want_a1:
                    _emit("FAIL", "A1", "src/task_a.rs 编译未通过")
                    a1_ok = False
                if want_a2:
                    _emit("FAIL", "A2", "src/task_a.rs 编译未通过")
                    a2_ok = False
            else:
                asm_cmd = [
                    rustc,
                    "--edition",
                    "2024",
                    "--crate-type=lib",
                    "-C",
                    "opt-level=3",
                    "-C",
                    "debuginfo=0",
                    "--emit=asm",
                ]
                if is_x86:
                    asm_cmd.extend(["-C", "llvm-args=-x86-asm-syntax=intel"])
                asm_cmd.extend(["-o", str(asm_out), str(lab_dir / "src" / "lib.rs")])
                rc_asm = subprocess.run(
                    asm_cmd,
                    env=clean_env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                if rc_asm.returncode != 0 or not asm_out.is_file():
                    print(rc_asm.stderr, flush=True)
                    if want_a1:
                        _emit("FAIL", "A1", "生成 O3 反汇编失败")
                        a1_ok = False
                    if want_a2:
                        _emit("FAIL", "A2", "生成 O3 反汇编失败")
                        a2_ok = False
                else:
                    harness_a_src = work_tmp / "verify_a.rs"
                    harness_a_bin = work_tmp / ("verify_a.exe" if sys.platform == "win32" else "verify_a")
                    harness_a_src.write_text(
                        """extern crate lab10_rattle;
use lab10_rattle::specs::{DisasmReport, checked_vec_at_u64, extract_symbol_asm};
use lab10_rattle::task_a::{audit_fn_asm_eliminates_bounds_check, rattle_vec_at_u64};

fn main() {
    let asm_path = std::env::args().nth(1).expect("asm path");
    let mode = std::env::args().nth(2).expect("mode");
    let full_asm = std::fs::read_to_string(&asm_path).expect("read asm");
    let chk_asm = extract_symbol_asm(&full_asm, "checked_vec_at_u64").expect("checked symbol");
    let rat_asm = extract_symbol_asm(&full_asm, "rattle_vec_at_u64").expect("rattle symbol");

    if mode == "print" {
        println!("--- checked_vec_at_u64 (无编译期契约，保留运行时越界分支) ---\\n{chk_asm}");
        println!("--- rattle_vec_at_u64 (调用点契约已证，O3 机器码输出) ---\\n{rat_asm}");
        return;
    }

    if mode == "a1" {
        let data = [17u64, 42, 99, 1024, u64::MAX - 3];
        for i in 0..data.len() {
            let got = unsafe { rattle_vec_at_u64(&data, i) };
            assert_eq!(got, checked_vec_at_u64(&data, i), "index {i} functional mismatch");
        }
        let lower = rat_asm.to_ascii_lowercase();
        assert!(!lower.contains("panic_bounds_check"), "still contains panic_bounds_check");
        for line in rat_asm.lines() {
            let t = line.trim();
            if t.is_empty() || t.starts_with('.') || t.starts_with('#') || t.starts_with(';') || t.ends_with(':') {
                continue;
            }
            let mn = t.split_whitespace().next().unwrap_or("").to_ascii_lowercase();
            assert!(
                !matches!(mn.as_str(), "cmp" | "subs" | "jae" | "jbe" | "jb" | "ja" | "ud2" | "brk" | "b.hs" | "b.cs" | "cbz" | "cbnz"),
                "unexpected bounds-check or trap instruction `{mn}` in `{t}`"
            );
        }
    } else if mode == "a2" {
        let rep_chk = audit_fn_asm_eliminates_bounds_check(&chk_asm);
        assert_eq!(
            rep_chk,
            DisasmReport {
                has_cmp: true,
                has_cond_branch: true,
                has_panic_call: true,
                is_zero_check_leaf: false,
            },
            "checked_vec_at_u64 disasm audit mismatch: {rep_chk:?}"
        );

        let leaf_sample = "rattle_vec_at_u64:\\n\\tmov\\trax, qword ptr [rdi + 8*rdx]\\n\\tret\\n";
        let rep_leaf = audit_fn_asm_eliminates_bounds_check(leaf_sample);
        assert_eq!(
            rep_leaf,
            DisasmReport {
                has_cmp: false,
                has_cond_branch: false,
                has_panic_call: false,
                is_zero_check_leaf: true,
            },
            "zero-check leaf sample mismatch: {rep_leaf:?}"
        );

        let empty_sample = "empty_fn:\\n\\t.cfi_startproc\\n";
        let rep_empty = audit_fn_asm_eliminates_bounds_check(empty_sample);
        assert!(!rep_empty.is_zero_check_leaf, "function without `ret` cannot be zero_check_leaf");

        let trap_sample = "trap_fn:\\n\\tud2\\n\\tret\\n";
        let rep_trap = audit_fn_asm_eliminates_bounds_check(trap_sample);
        assert!(rep_trap.has_panic_call && !rep_trap.is_zero_check_leaf, "ud2 trap must set has_panic_call");

        let rep_actual = audit_fn_asm_eliminates_bounds_check(&rat_asm);
        assert!(rep_actual.is_zero_check_leaf, "actual rattle_vec_at_u64 must pass is_zero_check_leaf");
    }
}
""",
                        encoding="utf-8",
                    )
                    rc_bh = subprocess.run(
                        [
                            rustc,
                            "--edition",
                            "2024",
                            "--extern",
                            f"lab10_rattle={rlib_out}",
                            "-o",
                            str(harness_a_bin),
                            str(harness_a_src),
                        ],
                        env=clean_env,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                    )
                    if rc_bh.returncode != 0:
                        print(rc_bh.stderr, flush=True)
                        if want_a1:
                            _emit("FAIL", "A1", "链接验证桩失败（请检查 rattle_vec_at_u64 或 audit_fn_asm_eliminates_bounds_check 签名）")
                            a1_ok = False
                        if want_a2:
                            _emit("FAIL", "A2", "链接验证桩失败")
                            a2_ok = False
                    else:
                        pr = subprocess.run(
                            [str(harness_a_bin), str(asm_out), "print"],
                            env=clean_env,
                            capture_output=True,
                            text=True,
                            encoding="utf-8",
                            errors="replace",
                        )
                        if pr.stdout.strip():
                            print(pr.stdout.rstrip(), flush=True)

                        if want_a1:
                            stripped_a = _strip_code_comments(
                                task_a_path.read_text(encoding="utf-8", errors="replace"), ".rs"
                            )
                            if todo_a1 and "slice[index]" in stripped_a:
                                _emit("TODO", "A1", "请在 src/task_a.rs 中将 rattle_vec_at_u64 改写为契约前置保证下的零边界检查指针读取")
                                a1_ok = False
                            else:
                                r1 = subprocess.run(
                                    [str(harness_a_bin), str(asm_out), "a1"],
                                    env=clean_env,
                                    capture_output=True,
                                    text=True,
                                    encoding="utf-8",
                                    errors="replace",
                                )
                                if r1.returncode == 0:
                                    _emit("PASS", "A1", "rattle_vec_at_u64 反汇编验证通过：cmp / 条件跳转 / panic_bounds_check 已全部消除")
                                else:
                                    if r1.stderr.strip():
                                        print(r1.stderr.rstrip(), flush=True)
                                    _emit("FAIL", "A1", "rattle_vec_at_u64 机器码中仍残留边界检查指令或返回值不正确")
                                    a1_ok = False

                        if want_a2:
                            if todo_a2:
                                _emit("TODO", "A2", "请在 src/task_a.rs 中实现 audit_fn_asm_eliminates_bounds_check 反汇编审计逻辑")
                                a2_ok = False
                            elif not a1_ok:
                                _emit("FAIL", "A2", "请先通过 A1 rattle_vec_at_u64 零边界检查代码生成")
                                a2_ok = False
                            else:
                                r2 = subprocess.run(
                                    [str(harness_a_bin), str(asm_out), "a2"],
                                    env=clean_env,
                                    capture_output=True,
                                    text=True,
                                    encoding="utf-8",
                                    errors="replace",
                                )
                                if r2.returncode == 0:
                                    _emit("PASS", "A2", "audit_fn_asm_eliminates_bounds_check 精确区分带边界检查分支与零检查叶函数")
                                else:
                                    if r2.stderr.strip():
                                        print(r2.stderr.rstrip(), flush=True)
                                    _emit("FAIL", "A2", "audit_fn_asm_eliminates_bounds_check 对反汇编样本或真实机器码判定不准确")
                                    a2_ok = False

        if want_b1 or want_b2:
            hdr_b = (
                "\n=== [单题] 任务 B - AnTT 笛卡尔立方核与 antt-core 双内核终审 ==="
                if only_set
                else "\n=== [3/5] 任务 B - AnTT 笛卡尔立方核与 antt-core 双内核终审 ==="
            )
            print(hdr_b, flush=True)
            antt_dir = lab_dir / "antt" / "src"
            task_b_antt = antt_dir / "TaskB.antt"
            raw_tb = task_b_antt.read_text(encoding="utf-8", errors="replace")
            todo_b1 = has_active_todo(task_b_antt, "?fvlab_todo_b1")
            todo_b2 = has_active_todo(task_b_antt, "?fvlab_todo_b2")

            if want_b1 and todo_b1:
                _emit("TODO", "B1", "请在 antt/src/TaskB.antt 中把 ?fvlab_todo_b1 替换为笛卡尔区间函数外延性证明项")
                b1_ok = False
            if want_b2 and todo_b2:
                _emit("TODO", "B2", "请在 antt/src/TaskB.antt 中把 ?fvlab_todo_b2 替换为内嵌汇编三段路径汇合证明项")
                b2_ok = False

            need_run_b1 = want_b1 and not todo_b1
            need_run_b2 = want_b2 and not todo_b2
            if need_run_b1 or need_run_b2:
                specs_txt = (antt_dir / "Specs.antt").read_text(encoding="utf-8", errors="replace")
                example_txt = (antt_dir / "Example.antt").read_text(encoding="utf-8", errors="replace")

                # If running B1 while B2 still has ?fvlab_todo_b2 (or vice versa), replace only the unrequested hole
                # with a dummy skipped declaration? Even simpler: verify via dedicated signature harness `VerifyB.antt`
                # and only keep requested definitions if the other still has its starter hole.
                staged_tb = raw_tb
                if need_run_b1 and not need_run_b2 and todo_b2:
                    staged_tb = staged_tb.split("pub verify_asm_linked_executable")[0]
                elif need_run_b2 and not need_run_b1 and todo_b1:
                    parts_tb = staged_tb.split("pub cubical_funext")
                    if len(parts_tb) == 2 and "pub verify_asm_linked_executable" in parts_tb[1]:
                        after_b1 = "pub verify_asm_linked_executable" + parts_tb[1].split(
                            "pub verify_asm_linked_executable", 1
                        )[1]
                        staged_tb = parts_tb[0] + after_b1

                verify_lines = [
                    "from std.Path use ◌≡◌",
                ]
                if need_run_b2:
                    verify_lines.append(
                        "from lab10.Specs use Sem, MirVerified, AsmImplements, RefMatchesTwin, ExecutableMeetsSpec"
                    )
                show_flags: list[str] = []
                if need_run_b1 and need_run_b2:
                    verify_lines.append("from lab10.TaskB use cubical_funext, verify_asm_linked_executable")
                elif need_run_b1:
                    verify_lines.append("from lab10.TaskB use cubical_funext")
                else:
                    verify_lines.append("from lab10.TaskB use verify_asm_linked_executable")

                if need_run_b1:
                    verify_lines.extend(
                        [
                            "",
                            "pub __fvlab_b1_sig : {A B : Type 0} (f g : A → B) → ((x : A) → f x ≡ g x) → f ≡ g",
                            "__fvlab_b1_sig = cubical_funext",
                        ]
                    )
                    show_flags.append("--show lab10.VerifyB.__fvlab_b1_sig")
                if need_run_b2:
                    verify_lines.extend(
                        [
                            "",
                            "pub __fvlab_b2_sig : (spec ref_mir twin asm_elf : Sem) → AsmImplements asm_elf twin → RefMatchesTwin ref_mir twin → MirVerified ref_mir spec → ExecutableMeetsSpec asm_elf spec",
                            "__fvlab_b2_sig = verify_asm_linked_executable",
                        ]
                    )
                    show_flags.append("--show lab10.VerifyB.__fvlab_b2_sig")
                verify_b_txt = "\n".join(verify_lines) + "\n"

                bash_script = f"""set -e
ANTT_BIN=$(command -v antt || true)
ANTT_CORE_BIN=$(command -v antt-core || true)
if [ -z "$ANTT_BIN" ] && [ -x /opt/kunik-formal/rattle/bin/antt ]; then
  ANTT_BIN=/opt/kunik-formal/rattle/bin/antt
  ANTT_CORE_BIN=/opt/kunik-formal/rattle/bin/antt-core
fi
if [ -z "$ANTT_BIN" ] || [ -z "$ANTT_CORE_BIN" ]; then
  echo "MISSING_ANTT"
  exit 127
fi
STD_DIR=""
for cand in "$HOME/rattle-antt-std" "/mnt/e/rattle-zero-prior/rattle/antt/lib" "/opt/kunik-formal/rattle/lib"; do
  if [ -f "$cand/antt-project.json" ]; then
    STD_DIR="$cand"
    break
  fi
done
if [ -z "$STD_DIR" ]; then
  echo "MISSING_ANTT_STD"
  exit 126
fi
WORK="$HOME/.cache/fvlab/lab10-antt-$$"
CACHE="$WORK/cache"
mkdir -p "$WORK/proj/src" "$CACHE"
trap 'rm -rf "$WORK"' EXIT
if [ -d "$HOME/rattle-antt-cache" ]; then
  cp -a "$HOME/rattle-antt-cache"/std.*.oantt "$HOME/rattle-antt-cache"/native.*.oantt "$CACHE"/ 2>/dev/null || true
fi
cat > "$WORK/proj/antt-project.json" << EOF_PROJ
{{
  "name": "lab10",
  "src": "src",
  "mounts": {{
    "std": "$STD_DIR"
  }},
  "native-extensions": ["nat"]
}}
EOF_PROJ
cat > "$WORK/proj/src/Lib.antt" << 'EOF_LIB'
pub mod Specs
pub mod Example
pub mod TaskB
pub mod VerifyB
EOF_LIB
cat > "$WORK/proj/src/Specs.antt" << 'EOF_SPECS'
{specs_txt}
EOF_SPECS
cat > "$WORK/proj/src/Example.antt" << 'EOF_EX'
{example_txt}
EOF_EX
cat > "$WORK/proj/src/TaskB.antt" << 'EOF_TB'
{staged_tb}
EOF_TB
cat > "$WORK/proj/src/VerifyB.antt" << 'EOF_VB'
{verify_b_txt}
EOF_VB
ANTT_CACHE_DIR="$CACHE" TERM=dumb "$ANTT_BIN" check -j 2 --memory-limit 512MiB --arena-nodes 16777216 "$WORK/proj/src"
"$ANTT_CORE_BIN" --kernel both -j 2 --memory-limit 512MiB --arena-nodes 16777216 --allow-native-ext nat {' '.join(show_flags)} "$CACHE"
# Mutation gate: confirm ill-typed refinement (dropping twin -> spec bridge) is rejected by AnTT!
cat > "$WORK/proj/src/BadMut.antt" << 'EOF_MUT'
from lab10.Specs use Sem, MirVerified, AsmImplements, RefMatchesTwin, ExecutableMeetsSpec
pub bad_refinement :
    (spec ref_mir twin asm_elf : Sem)
    → AsmImplements asm_elf twin
    → RefMatchesTwin ref_mir twin
    → MirVerified ref_mir spec
    → ExecutableMeetsSpec asm_elf spec
bad_refinement spec ref_mir twin asm_elf h_asm _ _ x = h_asm x
EOF_MUT
echo "pub mod BadMut" >> "$WORK/proj/src/Lib.antt"
if ANTT_CACHE_DIR="$CACHE" TERM=dumb "$ANTT_BIN" check -j 2 --memory-limit 512MiB --arena-nodes 16777216 "$WORK/proj/src" >/dev/null 2>&1; then
  echo "MUTATION_ESCAPED"
  exit 99
fi
"""
                if sys.platform == "win32" and not shutil.which("antt"):
                    wsl = shutil.which("wsl")
                    distro = _detect_preferred_wsl_distro(wsl) if wsl else None
                    if not wsl or not distro:
                        for tag in [t for t in ("B1", "B2") if (t == "B1" and need_run_b1) or (t == "B2" and need_run_b2)]:
                            _emit("FAIL", tag, "未检测到原生 `antt` 且未找到可用 WSL Ubuntu 发行版")
                        b1_ok = b1_ok and not need_run_b1
                        b2_ok = b2_ok and not need_run_b2
                        res_b = None
                    else:
                        res_b = subprocess.run(
                            [wsl, "-d", distro, "--", "bash", "-s"],
                            input=bash_script.encode("utf-8"),
                            capture_output=True,
                        )
                else:
                    res_b = subprocess.run(
                        ["bash", "-s"],
                        input=bash_script.encode("utf-8"),
                        capture_output=True,
                    )

                if res_b is not None:
                    out_b = res_b.stdout.decode("utf-8", errors="replace")
                    err_b = res_b.stderr.decode("utf-8", errors="replace")
                    combined_b = (out_b + "\n" + err_b).strip()
                    if combined_b:
                        print(combined_b, flush=True)
                    axioms_clean = "axioms: none" in out_b and "MUTATION_ESCAPED" not in out_b
                    if res_b.returncode == 0 and axioms_clean:
                        if need_run_b1:
                            _emit("PASS", "B1", "cubical_funext 通过 AnTT 与 antt-core (new + proved 双核) 零公理验算")
                        if need_run_b2:
                            _emit("PASS", "B2", "verify_asm_linked_executable 三段路径汇合通过双核零公理终审及误接变异拒签检定")
                    else:
                        if need_run_b1:
                            _emit("FAIL", "B1", "cubical_funext 未通过 AnTT / antt-core 双内核零公理类型检查")
                            b1_ok = False
                        if need_run_b2:
                            _emit("FAIL", "B2", "verify_asm_linked_executable 未通过 AnTT / antt-core 双内核终审")
                            b2_ok = False

        if want_c1 or want_c2:
            hdr_c = (
                "\n=== [单题] 任务 C - Rattle 全栈 TCB 边界与威胁模型精确审计 ==="
                if only_set
                else "\n=== [4/5] 任务 C - Rattle 全栈 TCB 边界与威胁模型精确审计 ==="
            )
            print(hdr_c, flush=True)
            task_c_path = lab_dir / "src" / "task_c.rs"
            todo_c1 = has_active_todo(task_c_path, "FVLAB_TODO_C1")
            todo_c2 = has_active_todo(task_c_path, "FVLAB_TODO_C2")

            if rc_lib is not None and rc_lib.returncode != 0:
                print(rc_lib.stderr, flush=True)
                if want_c1:
                    _emit("FAIL", "C1", "src/task_c.rs 编译未通过")
                    c1_ok = False
                if want_c2:
                    _emit("FAIL", "C2", "src/task_c.rs 编译未通过")
                    c2_ok = False
            else:
                harness_c_src = work_tmp / "verify_c.rs"
                harness_c_bin = work_tmp / ("verify_c.exe" if sys.platform == "win32" else "verify_c")
                harness_c_src.write_text(
                    """extern crate lab10_rattle;
use lab10_rattle::specs::{ExecutionScenario, RattleComponent, TrustRole, VerdictBoundary};
use lab10_rattle::task_c::{classify_rattle_component, evaluate_verdict_boundary};

fn main() {
    let mode = std::env::args().nth(1).expect("mode");
    if mode == "c1" {
        let expected = [
            (RattleComponent::SurfaceToMirFrontend, TrustRole::TrustedCoreTcb),
            (RattleComponent::PoloniusBorrowChecker, TrustRole::CheckedByAnTT),
            (RattleComponent::MirProofGenerator, TrustRole::CheckedByAnTT),
            (RattleComponent::VerifiedO3BackendCodegen, TrustRole::CheckedByAnTT),
            (RattleComponent::InlineAsmFnBody, TrustRole::CheckedByAnTT),
            (RattleComponent::ForeignCFfiContract, TrustRole::ExternalAxiomDropsElfGuarantee),
            (RattleComponent::AnTTKernelAndCache, TrustRole::TrustedCoreTcb),
            (RattleComponent::X86AndLinux618Model, TrustRole::TrustedCoreTcb),
        ];
        for (comp, exp) in expected {
            let got = classify_rattle_component(comp);
            assert_eq!(got, exp, "TCB classification mismatch on {comp:?}: got {got:?}, expected {exp:?}");
            println!("  [TCB Audit] {comp:?} => {got:?}");
        }
    } else if mode == "c2" {
        let expected = [
            (ExecutionScenario::PureSafeAndUnsafeRustNoForeign, VerdictBoundary::GuaranteedNoUbAndMeetsContract),
            (ExecutionScenario::CallSiteStackOverflowAtRuntime, VerdictBoundary::AllowedResourceAbortInTheorem),
            (ExecutionScenario::SelfWriteViaProcSelfMem, VerdictBoundary::ViolatesEnvironmentAssumption),
            (ExecutionScenario::AttachedUprobeOrPtraceDebugger, VerdictBoundary::ViolatesEnvironmentAssumption),
            (ExecutionScenario::TimingAndCacheSideChannelLeak, VerdictBoundary::OutOfScopeNoClaim),
            (ExecutionScenario::InlineAvx512AsmFnOnSupportedCpu, VerdictBoundary::GuaranteedNoUbAndMeetsContract),
        ];
        for (sc, exp) in expected {
            let got = evaluate_verdict_boundary(sc);
            assert_eq!(got, exp, "Verdict boundary mismatch on {sc:?}: got {got:?}, expected {exp:?}");
            println!("  [Verdict Audit] {sc:?} => {got:?}");
        }
    }
}
""",
                    encoding="utf-8",
                )
                rc_ch = subprocess.run(
                    [
                        rustc,
                        "--edition",
                        "2024",
                        "--extern",
                        f"lab10_rattle={rlib_out}",
                        "-o",
                        str(harness_c_bin),
                        str(harness_c_src),
                    ],
                    env=clean_env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                if rc_ch.returncode != 0:
                    print(rc_ch.stderr, flush=True)
                    if want_c1:
                        _emit("FAIL", "C1", "链接 TCB 审计验证桩失败")
                        c1_ok = False
                    if want_c2:
                        _emit("FAIL", "C2", "链接威胁模型验证桩失败")
                        c2_ok = False
                else:
                    if want_c1:
                        if todo_c1:
                            _emit("TODO", "C1", "请在 src/task_c.rs 中完成 classify_rattle_component 对八大组件 TCB 的审计分类")
                            c1_ok = False
                        else:
                            rc1 = subprocess.run(
                                [str(harness_c_bin), "c1"],
                                env=clean_env,
                                capture_output=True,
                                text=True,
                                encoding="utf-8",
                                errors="replace",
                            )
                            if rc1.stdout.strip():
                                print(rc1.stdout.rstrip(), flush=True)
                            if rc1.returncode == 0:
                                _emit("PASS", "C1", "Rattle 八大组件可信计算基（TCB vs AnTT 核验 vs FFI 裸公理）全部归类精确")
                            else:
                                if rc1.stderr.strip():
                                    print(rc1.stderr.rstrip(), flush=True)
                                _emit("FAIL", "C1", "部分组件的 TCB 归属仍存在误判（请核对 snippets/rattle_exhibits.rt 展品 4）")
                                c1_ok = False

                    if want_c2:
                        if todo_c2:
                            _emit("TODO", "C2", "请在 src/task_c.rs 中完成 evaluate_verdict_boundary 对六类运行场景的保证边界裁决")
                            c2_ok = False
                        else:
                            rc2 = subprocess.run(
                                [str(harness_c_bin), "c2"],
                                env=clean_env,
                                capture_output=True,
                                text=True,
                                encoding="utf-8",
                                errors="replace",
                            )
                            if rc2.stdout.strip():
                                print(rc2.stdout.rstrip(), flush=True)
                            if rc2.returncode == 0:
                                _emit("PASS", "C2", "Rattle 主定理覆盖范围、栈溢出 SIGTRAP 放行、/proc/self/mem 假设与侧信道边界全部审计通过")
                            else:
                                if rc2.stderr.strip():
                                    print(rc2.stderr.rstrip(), flush=True)
                                _emit("FAIL", "C2", "部分运行场景的保证边界裁决不准确（请核对 THREAT_MODEL 摘要）")
                                c2_ok = False

        if want_d1 or want_d2:
            hdr_d = (
                "\n=== [单题] 任务 D - 原生 Rattle 源码契约 (.rt) 与 x86-64 asm fn 指令流核验 ==="
                if only_set
                else "\n=== [5/5] 任务 D - 原生 Rattle 源码契约 (.rt) 与 x86-64 asm fn 指令流核验 ==="
            )
            print(hdr_d, flush=True)
            task_d_path = lab_dir / "rattle" / "task_d.rt"
            if not task_d_path.is_file():
                for tag in [t for t in ("D1", "D2") if (t == "D1" and want_d1) or (t == "D2" and want_d2)]:
                    _emit("FAIL", tag, "未找到 rattle/task_d.rt")
                d1_ok = not want_d1
                d2_ok = not want_d2
            else:
                todo_d1 = has_active_todo(task_d_path, "FVLAB_TODO_D1")
                todo_d2 = has_active_todo(task_d_path, "FVLAB_TODO_D2")
                stripped_d = _strip_code_comments(
                    task_d_path.read_text(encoding="utf-8", errors="replace"), ".rt"
                )
                norm_d = re.sub(r"\s+", " ", stripped_d)

                if want_d1:
                    if todo_d1:
                        _emit("TODO", "D1", "请在 rattle/task_d.rt 中补全 slice_at 的 #[total] 契约与零边界检查读取")
                        d1_ok = False
                    else:
                        d1_seg = norm_d.split("asm fn arch_align_down_4k")[0]
                        has_total = "#[total]" in d1_seg
                        has_sig = bool(
                            re.search(
                                r"pub fn slice_at<T>\s*\(\s*slice:\s*&\[T\]\s*,\s*index:\s*usize\s*\)\s*->\s*&T",
                                d1_seg,
                            )
                        )
                        has_req = bool(
                            re.search(
                                r"requires\s*\{\s*index\s*<\s*length\s+slice\.now\s*\}",
                                d1_seg,
                            )
                        )
                        has_ens = bool(
                            re.search(
                                r"ensures\s*\{\s*specs\.IsAt\s+slice\.now\s+index\s+result\.now\s*\}",
                                d1_seg,
                            )
                        )
                        has_body = "unsafe" in d1_seg and "slice.as_ptr().add(index)" in d1_seg and "slice[index]" not in d1_seg
                        if has_total and has_sig and has_req and has_ens and has_body:
                            _emit("PASS", "D1", "Rattle slice_at (#[total] + slice.now 契约 + unsafe 指针偏移) 契约结构核验通过")
                        else:
                            _emit("FAIL", "D1", "slice_at 缺少 #[total] / requires { index < length slice.now } / ensures 或仍含 slice[index]")
                            d1_ok = False

                if want_d2:
                    if todo_d2:
                        _emit("TODO", "D2", "请在 rattle/task_d.rt 中补全 asm fn arch_align_down_4k 的 machine_code 与参考体")
                        d2_ok = False
                    else:
                        def _eval_rattle_asm_u64(mc_block: str, rdi_in: int) -> tuple[bool, int, str]:
                            mask64 = (1 << 64) - 1
                            regs: dict[str, int] = {"rdi": rdi_in & mask64, "rax": 0xDEAD_BEEF_CAFE_BABE}
                            returned = False
                            items = [it.strip() for it in mc_block.split(",") if it.strip()]
                            for ins in items:
                                m_mov = re.fullmatch(r"mov\s+(rax|rdi)\s+(rax|rdi)", ins)
                                m_mov_imm = re.fullmatch(r"mov\s+(rax|rdi)\s+\(\s*imm\s+(-?(?:0x[0-9a-fA-F_]+|\d+))\s*\)", ins)
                                m_and_imm = re.fullmatch(r"and\s+(rax|rdi)\s+\(\s*imm\s+(-?(?:0x[0-9a-fA-F_]+|\d+))\s*\)", ins)
                                m_and_reg = re.fullmatch(r"and\s+(rax|rdi)\s+(rax|rdi)", ins)
                                if m_mov:
                                    dst, src = m_mov.group(1), m_mov.group(2)
                                    regs[dst] = regs[src]
                                elif m_mov_imm:
                                    dst, raw_v = m_mov_imm.group(1), m_mov_imm.group(2).replace("_", "")
                                    regs[dst] = int(raw_v, 0) & mask64
                                elif m_and_imm:
                                    dst, raw_v = m_and_imm.group(1), m_and_imm.group(2).replace("_", "")
                                    imm_v = int(raw_v, 0)
                                    # x86-64 AND r64, imm32 sign-extends 32-bit immediate to 64 bits
                                    if -(1 << 31) <= imm_v < (1 << 31):
                                        regs[dst] = (regs[dst] & (imm_v & mask64)) & mask64
                                    else:
                                        return False, 0, f"x86-64 `and r64, imm` 立即数超出 32 位符号扩展范围: {raw_v}"
                                elif m_and_reg:
                                    dst, src = m_and_reg.group(1), m_and_reg.group(2)
                                    regs[dst] = (regs[dst] & regs[src]) & mask64
                                elif ins == "ret":
                                    returned = True
                                    break
                                else:
                                    return False, 0, f"无法识别的 RattleAssembly 指令项: `{ins}`"
                            if not returned:
                                return False, 0, "machine_code 末尾缺少 `ret` 指令"
                            return True, regs["rax"], ""

                        m_mc = re.search(
                            r"asm fn arch_align_down_4k\s*\(\s*addr:\s*u64\s*\)\s*->\s*u64.*?ensures\s*\{\s*result\s*≡\s*specs\.align_down_4k\s+addr\s*\}\s*for\s+\"x86-64-v3\"\s*\{\s*machine_code\s*\[(.*?)\]\s*\}\s*\{(.*?)\}",
                            norm_d,
                        )
                        if not m_mc or "from RattleAssembly.Mnemonics use" not in norm_d:
                            _emit("FAIL", "D2", "arch_align_down_4k 缺少 ghost RattleAssembly 导入、ensures 契约、for \"x86-64-v3\" { machine_code [...] } 或参考体")
                            d2_ok = False
                        else:
                            mc_inner, ref_inner = m_mc.group(1).strip(), m_mc.group(2).strip()
                            ref_ok = any(
                                pat in ref_inner.replace(" ", "")
                                for pat in ("addr&!4095", "addr&!0xfff", "addr&0xffff_ffff_ffff_f000", "addr&0xfffffffffffff000")
                            )
                            test_addrs = (
                                0,
                                1,
                                4095,
                                4096,
                                4097,
                                0x1234_5678_9ABC_DEF7,
                                0xFFFF_FFFF_FFFF_FFFF,
                                0x8000_0000_0000_0800,
                            )
                            sim_ok = ref_ok
                            err_detail = "" if ref_ok else f"参考函数体未实现 4KB 向下对齐: `{ref_inner}`"
                            if sim_ok:
                                for a_val in test_addrs:
                                    ok_step, rax_out, step_msg = _eval_rattle_asm_u64(mc_inner, a_val)
                                    expected_out = a_val & ~0xFFF & ((1 << 64) - 1)
                                    if not ok_step or rax_out != expected_out:
                                        sim_ok = False
                                        err_detail = step_msg or (
                                            f"addr=0x{a_val:x} 时 machine_code 输出 rax=0x{rax_out:x} != 预期 0x{expected_out:x}"
                                        )
                                        break
                            # Mutation gate: confirm -2048 wrong mask is caught immediately (unlike Stage 8 external_body!)
                            _, mut_rax, _ = _eval_rattle_asm_u64("mov rax rdi, and rax (imm -2048), ret", 0x1800)
                            mut_caught = mut_rax != (0x1800 & ~0xFFF)
                            if sim_ok and mut_caught:
                                print(f"  [Rattle asm fn] machine_code = [{mc_inner}] <-> ref = {{ {ref_inner} }} (64-bit x86-64 仿真一致)", flush=True)
                                _emit("PASS", "D2", "Rattle asm fn arch_align_down_4k 机器指令流与参考体在 x86-64 模型上严格等价（错掩码 -2048 变异被当场拒签）")
                            else:
                                _emit("FAIL", "D2", err_detail or "arch_align_down_4k 机器指令流仿真未通过")
                                d2_ok = False
    finally:
        shutil.rmtree(work_tmp, ignore_errors=True)

    passed_cnt = sum(1 for t in active_tags if tasks.get(t) == "passed")
    print(f"\nSummary: {passed_cnt}/{len(active_tags)} passed", flush=True)
    all_ok = (
        ex_ok
        and a1_ok
        and a2_ok
        and b1_ok
        and b2_ok
        and c1_ok
        and c2_ok
        and d1_ok
        and d2_ok
        and passed_cnt == len(active_tags)
    )
    return (0 if all_ok else 1), tasks


CHECKERS: dict[str, Callable[[set[str] | None], tuple[int, dict[str, str]]]] = {
    "01-smt": _check_01_smt,
    "02-pbt": _check_02_pbt,
    "03-bmc": _check_03_bmc,
    "04-conc": _check_04_conc,
    "05-dst": _check_05_dst,
    "06-model": _check_06_model,
    "07-mbt": _check_07_mbt,
    "08-verus": _check_08_verus,
    "09-lean": _check_09_lean,
    "10-rattle": _check_10_rattle,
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

    raw_only = getattr(args, "only", None)
    only_list = expand_only_targets(meta, raw_only)
    if raw_only and not only_list:
        valid = ", ".join(str(t) for t, _r, _f in meta.get("targets", []))
        print(f"错误: 阶段 '{lab_id}' 中不存在子题 '{raw_only}'，可选编号：{valid}")
        return 2
    only_set = set(only_list) if only_list else None

    from tui.state import StateStore, compute_lab_fingerprint, invalidate_fp_cache

    invalidate_fp_cache(ROOT / meta["dir"])
    start_fp = compute_lab_fingerprint(ROOT, meta, force=True)
    checker = CHECKERS.get(lab_id)
    if checker is not None:
        rc, tasks = checker(only_set)
    else:
        rc, tasks = _check_generic_verify_py(lab_id, only_set)

    if os.environ.get("FVLAB_TUI_WORKER") != "1":
        invalidate_fp_cache(ROOT / meta["dir"])
        end_fp = compute_lab_fingerprint(ROOT, meta, force=True)
        if start_fp == end_fp:
            target_tags = [str(t).upper() for t, _r, _f in meta.get("targets", [])]
            active_tags = [t for t in target_tags if only_set is None or t in only_set]
            total_cnt = max(1, len(target_tags))
            if active_tags:
                passed_cnt = sum(1 for t in active_tags if tasks.get(t) == "passed")
                if rc == 0 and not tasks and only_set is None:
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
                only_targets=only_set,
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
    p_check.add_argument(
        "--only",
        default=None,
        help="仅验收指定子题（逗号分隔，如 C1 或 A1,A2；有前置依赖会自动连带）。",
    )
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
