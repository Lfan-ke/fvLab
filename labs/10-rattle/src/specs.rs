//! 只读公共规格与基线参照定义（请勿修改本文件）。

/// 常规带运行时边界检查的切片读取基线：
/// 由于调用方没有静态契约保证 `index < slice.len()`，编译器必须在机器码层发射
/// 比较指令（`cmp`）、条件跳转（`jae` / `b.hs`）与越界恐慌分支（`panic_bounds_check`）。
#[unsafe(no_mangle)]
pub fn checked_vec_at_u64(slice: &[u64], index: usize) -> u64 {
    slice[index]
}

/// 单函数反汇编指令审计报告。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct DisasmReport {
    /// 函数体内是否仍包含比较指令（如 `cmp` / `subs`）。
    pub has_cmp: bool,
    /// 函数体内是否仍包含条件跳转分支（如 `jae` / `jbe` / `jb` / `b.hs` / `cbz`）。
    pub has_cond_branch: bool,
    /// 函数体内是否仍包含越界恐慌调用或陷阱指令（如 `panic_bounds_check` / `ud2` / `brk`）。
    pub has_panic_call: bool,
    /// 是否已彻底消除边界检查分支，退化为无条件访存 + 返回的零分支叶函数。
    pub is_zero_check_leaf: bool,
}

/// Rattle 全栈编译与证明架构中的八类核心组件（源自 `rattle/docs/THREAT_MODEL.md` 与 `antt/docs/overview.md`）。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RattleComponent {
    /// 表层类 Rust 语法与契约降至 MIR 的前端（表层语言无形式化语义）。
    SurfaceToMirFrontend,
    /// 基于 Polonius 的借用检查器（自动消解常规所有权与无别名义务，输出证明项）。
    PoloniusBorrowChecker,
    /// MIR 分离逻辑验证条件与策略证明项生成器（产出待核验的 AnTT 项）。
    MirProofGenerator,
    /// 附带 `IsBuiltFrom` / `IsCompiledFrom` 精化定理的自验证 O3 后端代码生成器。
    VerifiedO3BackendCodegen,
    /// `zlib` 等模块中在 `x86-model` 上证明 `Implements` 的手写 `asm fn` 内嵌汇编体。
    InlineAsmFnBody,
    /// 外部 C 语言 FFI 函数契约声明（`extern "C"` foreign code）。
    ForeignCFfiContract,
    /// `AnTT` 类型检查核、繁饰器（Elaborator）与 `.oantt` 磁盘缓存。
    AnTTKernelAndCache,
    /// `x86-model` 处理器模型与 `Linux 6.18` 用户态进程语义模型。
    X86AndLinux618Model,
}

impl RattleComponent {
    pub const ALL: [Self; 8] = [
        Self::SurfaceToMirFrontend,
        Self::PoloniusBorrowChecker,
        Self::MirProofGenerator,
        Self::VerifiedO3BackendCodegen,
        Self::InlineAsmFnBody,
        Self::ForeignCFfiContract,
        Self::AnTTKernelAndCache,
        Self::X86AndLinux618Model,
    ];
}

/// 组件在 Rattle 可信计算基（TCB）中的信任角色分类。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum TrustRole {
    /// 不属于 TCB：其产出的证明项或代码精化关系均由 `AnTT` 内核在编译期严格验算，实现错误会被当场拒编。
    CheckedByAnTT,
    /// 属于核心 TCB：未经更高层机器证明覆盖（或仅靠真机测试对拍），此处存在缺陷可能导致伪命题静默通过。
    TrustedCoreTcb,
    /// 外部未证公理并使可执行文件级主定理失效：每条契约退化为 `verdict.axioms` 中的裸公理，且证明仅止步于 MIR。
    ExternalAxiomDropsElfGuarantee,
}

/// Rattle 已验证可执行文件（`#[total]` 且无外部 FFI）在六类典型运行场景下的保证边界。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ExecutionScenario {
    /// 含指针算术 `unsafe` 块（如 `Vec::at`）但无外部 C 代码的常规多线程程序。
    PureSafeAndUnsafeRustNoForeign,
    /// 运行期函数调用点或线程局部存储耗尽栈空间触发的栈溢出（`SIGTRAP`）。
    CallSiteStackOverflowAtRuntime,
    /// 程序直接或经符号链接打开并写入 `/proc/self/mem` 篡改自身进程内存。
    SelfWriteViaProcSelfMem,
    /// 宿主内核或外部进程挂载 `uprobe` 或 `ptrace` 调试器介入目标进程。
    AttachedUprobeOrPtraceDebugger,
    /// 指令执行耗时波动、缓存驻留与推测执行侧信道泄漏。
    TimingAndCacheSideChannelLeak,
    /// 在支持声明指令集（如 AVX-512）的处理器上运行已证 `Implements` 的手写 `asm fn`。
    InlineAvx512AsmFnOnSupportedCpu,
}

impl ExecutionScenario {
    pub const ALL: [Self; 6] = [
        Self::PureSafeAndUnsafeRustNoForeign,
        Self::CallSiteStackOverflowAtRuntime,
        Self::SelfWriteViaProcSelfMem,
        Self::AttachedUprobeOrPtraceDebugger,
        Self::TimingAndCacheSideChannelLeak,
        Self::InlineAvx512AsmFnOnSupportedCpu,
    ];
}

/// 每一类运行场景在 `Rattle` 主定理（`IsCompiledFrom` + `THREAT_MODEL.md`）下的精确语义裁决。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum VerdictBoundary {
    /// 端到端机器码定理严格覆盖：保证零未定义行为（UB）且满足函数与 `main` 契约。
    GuaranteedNoUbAndMeetsContract,
    /// 定理显式放行的合法资源中止：栈溢出在形式语义中被算作允许的终止形态（必须实跑确认程序真正推进）。
    AllowedResourceAbortInTheorem,
    /// 击穿运行环境前置假设（如 `U2` / `U7`）：静态证明不检查该行为，一旦发生即令定理失效甚至丧失内存安全。
    ViolatesEnvironmentAssumption,
    /// 模型与定理显式声明不作任何承诺的盲区（Out of Scope）。
    OutOfScopeNoClaim,
}

/// 从完整汇编文本中提取单个导出符号 `sym` 对应的指令块。
pub fn extract_symbol_asm(full_asm: &str, sym: &str) -> Option<String> {
    let mut collecting = false;
    let mut out = Vec::new();
    let label_exact = format!("{sym}:");
    let label_mac = format!("_{sym}:");

    for raw in full_asm.lines() {
        let trimmed = raw.trim();
        if !collecting {
            if trimmed == label_exact || trimmed == label_mac {
                collecting = true;
                out.push(raw.to_string());
            }
            continue;
        }
        if trimmed.starts_with(".seh_endproc")
            || trimmed.starts_with(".cfi_endproc")
            || (trimmed.starts_with(".size") && trimmed.contains(sym))
        {
            out.push(raw.to_string());
            break;
        }
        if trimmed.starts_with(".def\t")
            || trimmed.starts_with(".def ")
            || trimmed.starts_with(".section")
            || (trimmed.ends_with(':')
                && !trimmed.starts_with('.')
                && trimmed != label_exact
                && trimmed != label_mac)
        {
            break;
        }
        out.push(raw.to_string());
    }
    if out.is_empty() {
        None
    } else {
        Some(out.join("\n"))
    }
}
