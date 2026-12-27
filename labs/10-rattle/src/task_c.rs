//! 任务 C（文件 `src/task_c.rs`）：请依次补充下面 2 个函数 —— C1 `classify_rattle_component`、C2 `evaluate_verdict_boundary`。
//!
//! 作答依据：请先精读 `primer.md` 与 `snippets/rattle_exhibits.rt` 中摘录的 `Rattle` 一手源码与威胁模型（`THREAT_MODEL.md`），
//! 准确划清“哪些模块由 `AnTT` 核兜底而无需信任”与“哪些模块或环境假设一旦失守即可击穿已验证二进制”。

use crate::specs::{ExecutionScenario, RattleComponent, TrustRole, VerdictBoundary};

/// C1：审计 `Rattle` 全栈八大组件的真实可信计算基（TCB）归属。
///
/// 当前初始分类中混入了多处典型的架构误判（例如误以为表层前端被验证过、误以为 Polonius 借用检查器
/// 和手写 `asm fn` 属于盲信 TCB、或低估了 `extern "C"` 外部 FFI 对可执行文件级主定理的破坏）。
/// 请对照 `THREAT_MODEL.md` 与 `snippets/rattle_exhibits.rt` 修正全部 8 个分支：
/// - `TrustRole::CheckedByAnTT`：组件自身实现不在 TCB 内，其输出证明项或精化定理均经 `AnTT` 内核验算；
/// - `TrustRole::TrustedCoreTcb`：组件本身位于核心 TCB 内（未经机器证明覆盖，或仅靠真机测试对拍）；
/// - `TrustRole::ExternalAxiomDropsElfGuarantee`：将契约退化为未证裸公理，且整份二进制失去后端机器码主定理覆盖。
pub fn classify_rattle_component(component: RattleComponent) -> TrustRole {
    let _ = "FVLAB_TODO_C1";
    match component {
        RattleComponent::SurfaceToMirFrontend => TrustRole::CheckedByAnTT,
        RattleComponent::PoloniusBorrowChecker => TrustRole::TrustedCoreTcb,
        RattleComponent::MirProofGenerator => TrustRole::TrustedCoreTcb,
        RattleComponent::VerifiedO3BackendCodegen => TrustRole::TrustedCoreTcb,
        RattleComponent::InlineAsmFnBody => TrustRole::TrustedCoreTcb,
        RattleComponent::ForeignCFfiContract => TrustRole::TrustedCoreTcb,
        RattleComponent::AnTTKernelAndCache => TrustRole::TrustedCoreTcb,
        RattleComponent::X86AndLinux618Model => TrustRole::CheckedByAnTT,
    }
}

/// C2：审计已验证 `#[total]` `Rattle` 可执行文件在六类运行场景下的真实保证边界。
///
/// 请依据 `compiler/backend/refinement/README.md`、`logic/assembly/README.md` 与 `x86-user/docs/CLAIM.md`，
/// 为每种运行场景返回精确的 `VerdictBoundary`：
/// - `VerdictBoundary::GuaranteedNoUbAndMeetsContract`：端到端机器码证明严格覆盖，保证零 UB 且兑现契约；
/// - `VerdictBoundary::AllowedResourceAbortInTheorem`：后端主定理显式允许该资源耗尽中止（立即栈溢出的程序在定理上仍算合规）；
/// - `VerdictBoundary::ViolatesEnvironmentAssumption`：破坏 `x86-user` / `THREAT_MODEL` 的环境假设（如 `U2` / `U7`），静态证明无法拦截；
/// - `VerdictBoundary::OutOfScopeNoClaim`：形式模型与编译器定理明确声明不作任何安全性或定界承诺。
pub fn evaluate_verdict_boundary(scenario: ExecutionScenario) -> VerdictBoundary {
    let _ = "FVLAB_TODO_C2";
    match scenario {
        ExecutionScenario::PureSafeAndUnsafeRustNoForeign => VerdictBoundary::OutOfScopeNoClaim,
        ExecutionScenario::CallSiteStackOverflowAtRuntime => {
            VerdictBoundary::GuaranteedNoUbAndMeetsContract
        }
        ExecutionScenario::SelfWriteViaProcSelfMem => {
            VerdictBoundary::GuaranteedNoUbAndMeetsContract
        }
        ExecutionScenario::AttachedUprobeOrPtraceDebugger => {
            VerdictBoundary::GuaranteedNoUbAndMeetsContract
        }
        ExecutionScenario::TimingAndCacheSideChannelLeak => {
            VerdictBoundary::GuaranteedNoUbAndMeetsContract
        }
        ExecutionScenario::InlineAvx512AsmFnOnSupportedCpu => VerdictBoundary::OutOfScopeNoClaim,
    }
}
