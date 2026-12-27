//! 任务 C：使用 `#[verifier::external_body]` 封装 `core::arch::asm!` 内嵌汇编原语，并实测它的 TCB 信任盲区。
//! 本文件需完成：arch_align_down_4k_asm（C1）、split_va_4k（C2）。

use vstd::prelude::*;

verus! {

/// C1: 补全 4KB 页向下对齐内嵌汇编原语的外部信任契约，并修复汇编指令中的掩码缺陷！
///
/// 核心架构事实（为什么 Verus 遇到 `asm!` 必须打 `#[verifier::external_body]`？）：
/// `Verus` 工作在 Rust 中高层（HIR/VIR → Z3），完全不具备 x86_64 / AArch64 机器指令集语义模型。
/// 遇到内核里的页表对齐、TLB 刷新、`rdtsc` 或端口 I/O 内嵌汇编时，工程标准做法是用 `#[verifier::external_body]`
/// 把汇编隔离在极小包装函数内：Verus **跳过该函数的函数体不予检查**，直接无条件采信你写在头顶的 `ensures`！
///
/// 亲眼见证 TCB 盲区：
/// 1. 下面初始代码的 `ensures` 过弱（缺 `addr - aligned < 4096` 与 `aligned % 4096 == 0`）；
/// 2. 更致命的是，函数体里的 x86_64 汇编故意写成了错误掩码 `"and {out}, -2048"`（按 2KB 对齐而非 4KB 的 `-4096`）！
///    哪怕你只修好头顶的 `ensures` 而不修汇编指令，**Verus 依然会打出 `0 errors` 绿灯**——因为 `external_body` 属于你手工背书的 TCB！
///    只有当 `verus --compile` 编译出真实 ELF 二进制实跑 `0x1800` 时，错误的 `-2048` 掩码才会被当场抓获（这也正是阶段 10 `Rattle` 引入 `x86-model` 直接证明 `asm fn` 的根本动因）。
#[verifier::external_body]
pub fn arch_align_down_4k_asm(addr: usize) -> (aligned: usize)
    ensures
        // BUG 1: 外部契约过弱，请补齐 `addr - aligned < 4096` 与 `aligned % 4096 == 0`
        aligned <= addr,
        addr - aligned < 4096,
        aligned % 4096 == 0,
{
    #[cfg(target_arch = "x86_64")]
    {
        let out: usize;
        // BUG 2 (TCB 内部汇编缺陷): -2048 只清除了低 11 位（2KB 对齐），4KB 页对齐掩码应为 -4096！
        unsafe {
            core::arch::asm!(
                "and {out}, -4096", // "and {out}, -2048",
                out = inout(reg) addr => out,
                options(pure, nomem, nostack),
            );
        }
        out
    }
    #[cfg(not(target_arch = "x86_64"))]
    {
        addr & !4095usize // !2047usize
    }
}

/// C2: 基于上方已界定契约的底层汇编原语，实现纯安全虚拟地址拆解函数 `split_va_4k`（严禁在此函数使用 `external_body` / `assume` / `admit`）。
///
/// 要求：
/// 1. 补齐 `ensures` 契约，证明返回的 `(page_base, page_off)` 满足：
///    - `parts.0 % 4096 == 0`（页基址 4KB 对齐）；
///    - `parts.1 < 4096`（页内偏移严格小于 4096）；
///    - `parts.0 + parts.1 == va`（基址加偏移零溢出无损还原原虚拟地址）；
/// 2. 调用 `let base = arch_align_down_4k_asm(va);` 计算页基址与页内偏移并返回 `(base, off)`。
pub fn split_va_4k(va: usize) -> (parts: (usize, usize))
    ensures
        // BUG: 请补全上方三条后置契约，并在下方调用 arch_align_down_4k_asm 完成无溢出拆解
        // parts.0 <= va,
        parts.0 % 4096 == 0,
        parts.1 < 4096,
        parts.0 + parts.1 == va,
{
    // (0, 0)
    let base = arch_align_down_4k_asm(va);
    let off = va - base;
    (base, off)

    // ===== HB 01 BEGIN =====
    // HB Hint（调用 Verus 独立非线性算术子求解器 `by (nonlinear_arith)` 进一步证出 `off == va % 4096` 欧几里得余数唯一性；
    // 注意 `by (nonlinear_arith)` 为防全局公式爆炸默认隔离上下文，必须用 `requires` 显式喂入所需局部事实）：
    // let base = arch_align_down_4k_asm(va);
    // let off = va - base;
    // proof {
    //     assert(off == va % 4096) by (nonlinear_arith)
    //         requires
    //             base <= va,
    //             va - base < 4096,
    //             base % 4096 == 0,
    //             off == va - base;
    // }
    // (base, off)
    // ===== HB 01 END =====
}

} // verus!
