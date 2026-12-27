//! 任务 C（文件 `src/task_c.rs`）：`Rattle` 全栈可信计算基（TCB）归属与主定理保证边界精确审计。

use crate::specs::{ExecutionScenario, RattleComponent, TrustRole, VerdictBoundary};

/// C1：审计 `Rattle` 全栈八大组件的真实可信计算基（TCB）归属。
///
/// HB Hint（德布鲁因准则在编译器全栈中的切分线）：
/// - 凡“只产出证明项或精化证书、且最终必须过 `AnTT` 核验算”的复杂启发式模块（Polonius 借用检查器、
///   MIR 证明义务生成器、自验证 O3 后端、手写 `asm fn` 指令体），写错只会导致拒编，绝不会静默放行伪定理，故全部为 `CheckedByAnTT`；
/// - 表层转 MIR 前端（表层无形式语义）、`AnTT` 核/繁饰器/缓存、`x86-model` 与 `Linux 6.18` 模型（实机测试对拍而非数学证明）属于 `TrustedCoreTcb`；
/// - `extern "C"` 外部代码直接把函数契约降级为 `verdict.axioms` 中的未证裸公理，并使整份二进制退出后端 `IsCompiledFrom` 定理保护（`ExternalAxiomDropsElfGuarantee`）。
pub fn classify_rattle_component(component: RattleComponent) -> TrustRole {
    match component {
        RattleComponent::SurfaceToMirFrontend => TrustRole::TrustedCoreTcb,
        RattleComponent::PoloniusBorrowChecker => TrustRole::CheckedByAnTT,
        RattleComponent::MirProofGenerator => TrustRole::CheckedByAnTT,
        RattleComponent::VerifiedO3BackendCodegen => TrustRole::CheckedByAnTT,
        RattleComponent::InlineAsmFnBody => TrustRole::CheckedByAnTT,
        RattleComponent::ForeignCFfiContract => TrustRole::ExternalAxiomDropsElfGuarantee,
        RattleComponent::AnTTKernelAndCache => TrustRole::TrustedCoreTcb,
        RattleComponent::X86AndLinux618Model => TrustRole::TrustedCoreTcb,
    }
}

/// C2：审计已验证 `#[total]` `Rattle` 可执行文件在六类运行场景下的真实保证边界。
///
/// HB Hint（形式定理与物理运行环境的四重边界）：
/// - 含 `unsafe` 指针算术的无 FFI 代码，以及在支持目标特性 CPU 上运行的已证 `asm fn`，均享端到端机器码保证（`GuaranteedNoUbAndMeetsContract`）；
/// - 后端主定理允许在任意函数调用处因栈耗尽触发 `SIGTRAP` 中止（`AllowedResourceAbortInTheorem`，启动即爆栈的二进制在定理上仍合规，须靠实跑确认推进）；
/// - 打开或软链写入 `/proc/self/mem`（违背 `U2`）与挂载 `uprobe`/调试器（违背 `U7`）直接击穿环境前置假设（`ViolatesEnvironmentAssumption`）；
/// - 微架构执行耗时、缓存驻留与推测执行侧信道显式声明不在模型承诺范围内（`OutOfScopeNoClaim`）。
pub fn evaluate_verdict_boundary(scenario: ExecutionScenario) -> VerdictBoundary {
    match scenario {
        ExecutionScenario::PureSafeAndUnsafeRustNoForeign
        | ExecutionScenario::InlineAvx512AsmFnOnSupportedCpu => {
            VerdictBoundary::GuaranteedNoUbAndMeetsContract
        }
        ExecutionScenario::CallSiteStackOverflowAtRuntime => {
            VerdictBoundary::AllowedResourceAbortInTheorem
        }
        ExecutionScenario::SelfWriteViaProcSelfMem
        | ExecutionScenario::AttachedUprobeOrPtraceDebugger => {
            VerdictBoundary::ViolatesEnvironmentAssumption
        }
        ExecutionScenario::TimingAndCacheSideChannelLeak => VerdictBoundary::OutOfScopeNoClaim,
    }
}
