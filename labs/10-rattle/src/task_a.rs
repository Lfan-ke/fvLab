//! 任务 A（文件 `src/task_a.rs`）：请依次补充下面 2 个函数 —— A1 `rattle_vec_at_u64`、A2 `audit_fn_asm_eliminates_bounds_check`。
//!
//! 背景对照（先看 `snippets/rattle_exhibits.rt` 中 `Rattle` 标准库 `Vec::at` 原文）：
//! 在 `Rattle` 中，`Vec::at` 通过前置契约 `requires { index < length self.now }` 将越界检查前移至编译期 `AnTT` 证明，
//! 函数体内部直接执行无边界检查的裸指针偏移 `unsafe { &*self.buffer.as_ptr().add(index) }`，
//! 经自验证 O3 后端编译后彻底消除机器码中的 `cmp` + `jae` + `panic_bounds_check` 分支。

use crate::example::example_0_parse_mnemonic;
use crate::specs::DisasmReport;

/// A1：实现契约前置保证下的零边界检查元素读取 `rattle_vec_at_u64`。
///
/// 调用契约（Precondition）：调用方已在编译期证明 `index < slice.len()`。
/// 当前初始代码仍写成了普通安全切片下标 `slice[index]`，导致 `rustc -C opt-level=3` 产出的机器码中
/// 依然残留 `cmp`、条件跳转与 `panic_bounds_check` 恐慌冷路径。
/// 请对照 `snippets/rattle_exhibits.rt` 中的 `Vec::at`，将其改写为基于 `slice.as_ptr().add(index)` 的零分支读取。
///
/// Safety: 调用方必须保证 `index < slice.len()`。
#[unsafe(no_mangle)]
pub unsafe fn rattle_vec_at_u64(slice: &[u64], index: usize) -> u64 {
    // let _ = "FVLAB_TODO_A1";
    // slice[index]
    unsafe { *slice.as_ptr().add(index) }
}

/// A2：审计单个函数的真实反汇编代码块 `fn_asm`，判定其是否已彻底消除运行时边界检查分支。
///
/// 给定 `extract_symbol_asm` 提取出的单函数汇编文本 `fn_asm`，请逐行扫描（可复用 `example_0_parse_mnemonic`
/// 跳过伪指令、注释与标号行），填写并返回 `DisasmReport`：
/// 1. `has_cmp`：存在比较指令助记符（x86-64 的 `"cmp"` 或 AArch64 的 `"subs"`）；
/// 2. `has_cond_branch`：存在条件分支助记符（x86-64 的 `"jae"` / `"jbe"` / `"jb"` / `"ja"` / `"je"` / `"jne"` /
///    `"jg"` / `"jl"` / `"jge"` / `"jle"`，或 AArch64 的 `"b.hs"` / `"b.cs"` / `"b.lo"` / `"cbz"` / `"cbnz"`）；
/// 3. `has_panic_call`：原始代码行包含 `"panic_bounds_check"`，或助记符为陷阱指令 `"ud2"` / `"brk"`；
/// 4. `is_zero_check_leaf`：以上三项全为 `false`，且函数体内至少出现过一条返回指令（助记符 `"ret"`）。
pub fn audit_fn_asm_eliminates_bounds_check(fn_asm: &str) -> DisasmReport {
    // let _ = (fn_asm, example_0_parse_mnemonic as fn(&str) -> Option<&str>, "FVLAB_TODO_A2");
    // DisasmReport {
    //     has_cmp: false,
    //     has_cond_branch: false,
    //     has_panic_call: false,
    //     is_zero_check_leaf: false,
    // }
    let mut has_cmp = false;
    let mut has_cond_branch = false;
    let mut has_panic_call = false;
    let mut has_ret = false;

    for line in fn_asm.lines() {
        if line.contains("panic_bounds_check") {
            has_panic_call = true;
        }
        let Some(mnemonic) = example_0_parse_mnemonic(line) else {
            continue;
        };
        match mnemonic {
            "cmp" | "subs" => has_cmp = true,
            "jae" | "jbe" | "jb" | "ja" | "je" | "jne" | "jg" | "jl" | "jge" | "jle"
            | "b.hs" | "b.cs" | "b.lo" | "cbz" | "cbnz" => has_cond_branch = true,
            "ud2" | "brk" => has_panic_call = true,
            "ret" => has_ret = true,
            _ => {}
        }
    }

    let is_zero_check_leaf = !has_cmp && !has_cond_branch && !has_panic_call && has_ret;
    DisasmReport {
        has_cmp,
        has_cond_branch,
        has_panic_call,
        is_zero_check_leaf,
    }
}
