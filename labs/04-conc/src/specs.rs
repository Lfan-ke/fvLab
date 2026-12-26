//! 只读公共同步原语适配层、被测内核模型定义与权威验收桩（请勿修改本文件）。

/// 双轨并发原语门面（Zero-Cost Dual-Mode Facade）：
/// - 常规编译（`not(loom)`）时直接重导出 `std::sync` / `std::thread`，配合 `Cargo.toml` 中的
///   `[target.'cfg(loom)'.dependencies]`，生产构建连 `loom` 包都不会拉取或链接，二进制零额外字节；
/// - 开启 `RUSTFLAGS="--cfg loom"` 时，**同一份业务源码**原地切至 `loom` 的单核协程调度器与 C11 因果向量时钟。
///
/// HB Hint（为什么既不“复制一份代码改成 loom 测”，也不“生产环境直跑 loom”）：
/// 1. 若复制一份副本改成 `loom::sync::Arc` 去测，一旦日后生产代码改了内存序而副本漏改，就会代码漂移产生假绿；
/// 2. `loom` 为穷举弱内存序把多线程接管为协程切换并维护历史修改序，比硬件原子指令慢数百倍，仅用于验证期状态搜索；
/// 3. `std` 与 `loom` 唯一有签名差异的原语是 `UnsafeCell`：`std` 用裸 `.get()`，而 `loom` 必须用闭包
///    `.with(|p| ...)` / `.with_mut(|p| ...)` 卡住读写起止时机来判数据竞争。下方在 `not(loom)` 分支用
///    `#[inline(always)]` 将 `.with` / `.with_mut` 直接转发给 `self.0.get()`，生产编译完全内联消除，零多余指令。
#[cfg(loom)]
pub mod sync {
    pub use loom::cell::UnsafeCell;
    pub use loom::sync::Arc;
    pub use loom::sync::atomic::{self, AtomicBool, AtomicUsize, Ordering};
    pub use loom::thread;
}

#[cfg(not(loom))]
pub mod sync {
    pub use std::sync::Arc;
    pub use std::sync::atomic::{self, AtomicBool, AtomicUsize, Ordering};
    pub use std::thread;

    #[derive(Debug)]
    pub struct UnsafeCell<T>(std::cell::UnsafeCell<T>);

    impl<T> UnsafeCell<T> {
        #[inline(always)]
        pub fn new(data: T) -> Self {
            Self(std::cell::UnsafeCell::new(data))
        }

        #[inline(always)]
        pub fn with<R>(&self, f: impl FnOnce(*const T) -> R) -> R {
            f(self.0.get())
        }

        #[inline(always)]
        pub fn with_mut<R>(&self, f: impl FnOnce(*mut T) -> R) -> R {
            f(self.0.get())
        }
    }
}

use std::sync::{Mutex, MutexGuard};
use std::time::Duration;

use sync::{AtomicUsize, UnsafeCell};

// ============================================================================
// 任务 A 公共类型：内核引用计数对象
// ============================================================================

pub struct KernelObj {
    pub refcnt: AtomicUsize,
    pub payload: UnsafeCell<u64>,
}

unsafe impl Send for KernelObj {}
unsafe impl Sync for KernelObj {}

impl KernelObj {
    pub fn new(initial_refs: usize, initial_payload: u64) -> Self {
        assert!(initial_refs >= 1, "initial_refs must be >= 1");
        Self {
            refcnt: AtomicUsize::new(initial_refs),
            payload: UnsafeCell::new(initial_payload),
        }
    }

    /// 持有引用期间的合法共享只读访问（在 Loom 下会登记当前线程的读因果时钟）。
    pub fn peek_payload(&self) -> u64 {
        self.payload.with(|ptr| unsafe { *ptr })
    }
}

// ============================================================================
// 任务 B 公共类型：无锁环形缓冲槽位预留计数器
// ============================================================================

pub struct SlotCounter {
    pub used: AtomicUsize,
    pub cap: usize,
}

impl SlotCounter {
    pub fn new(cap: usize) -> Self {
        Self {
            used: AtomicUsize::new(0),
            cap,
        }
    }

    pub fn used_len(&self) -> usize {
        self.used.load(sync::Ordering::Acquire)
    }
}

// ============================================================================
// 任务 C 公共类型：双日志模拟文件系统与 Elle EDN 历史编码器
// ============================================================================

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum LogKey {
    LogA,
    LogB,
}

impl LogKey {
    pub fn edn_kw(self) -> &'static str {
        match self {
            LogKey::LogA => ":log_a",
            LogKey::LogB => ":log_b",
        }
    }
}

pub struct DualLogFs {
    log_a: Mutex<Vec<u64>>,
    log_b: Mutex<Vec<u64>>,
}

impl DualLogFs {
    pub fn new() -> Self {
        Self {
            log_a: Mutex::new(Vec::new()),
            log_b: Mutex::new(Vec::new()),
        }
    }

    /// 获取指定日志文件的互斥锁（内置微小的调度窗口以确定性暴露提前放锁或反序死锁）。
    pub fn lock_log(&self, key: LogKey) -> MutexGuard<'_, Vec<u64>> {
        let guard = match key {
            LogKey::LogA => self.log_a.lock().expect("log_a poisoned"),
            LogKey::LogB => self.log_b.lock().expect("log_b poisoned"),
        };
        std::thread::sleep(Duration::from_millis(12));
        guard
    }
}

impl Default for DualLogFs {
    fn default() -> Self {
        Self::new()
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum EventKind {
    Invoke,
    Ok,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ListMop {
    Append(LogKey, u64),
    ReadInvoke(LogKey),
    ReadOk(LogKey, Vec<u64>),
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ListTxnEvent {
    pub kind: EventKind,
    pub process: usize,
    pub mops: Vec<ListMop>,
}

/// 将 `ListTxnEvent` 序列序列化为标准 `Elle` Clojure EDN 文本（供 `elle-cli --model list-append` 检验）。
pub fn format_list_append_edn(events: &[ListTxnEvent]) -> String {
    let mut out = String::new();
    for (idx, ev) in events.iter().enumerate() {
        let ty = match ev.kind {
            EventKind::Invoke => ":invoke",
            EventKind::Ok => ":ok",
        };
        let mut mops_str = String::new();
        for (i, mop) in ev.mops.iter().enumerate() {
            if i > 0 {
                mops_str.push(' ');
            }
            match mop {
                ListMop::Append(k, v) => {
                    mops_str.push_str(&format!("[:append {} {}]", k.edn_kw(), v));
                }
                ListMop::ReadInvoke(k) => {
                    mops_str.push_str(&format!("[:r {} nil]", k.edn_kw()));
                }
                ListMop::ReadOk(k, vals) => {
                    let joined = vals
                        .iter()
                        .map(|n| n.to_string())
                        .collect::<Vec<_>>()
                        .join(" ");
                    mops_str.push_str(&format!("[:r {} [{}]]", k.edn_kw(), joined));
                }
            }
        }
        out.push_str(&format!(
            "{{:index {}, :type {}, :process {}, :f :txn, :value [{}]}}\n",
            idx, ty, ev.process, mops_str
        ));
    }
    out
}

// ============================================================================
// 权威只读验收桩（由 fvlab.py check 04-conc 定向驱动）
// ============================================================================

#[cfg(all(test, loom))]
mod verify_loom_harnesses {
    use super::*;
    use crate::specs::sync::{Arc, thread};

    #[test]
    fn verify_a1_kref_ordering() {
        loom::model(|| {
            let obj = Arc::new(KernelObj::new(2, 0xABCD));
            let o1 = obj.clone();

            let t1 = thread::spawn(move || {
                assert_eq!(o1.peek_payload(), 0xABCD);
                crate::task_a::kref_put_and_reclaim(&o1)
            });

            assert_eq!(obj.peek_payload(), 0xABCD);
            let r0 = crate::task_a::kref_put_and_reclaim(&obj);
            let r1 = t1.join().unwrap();

            match (r0, r1) {
                (Some(0xABCD), None) | (None, Some(0xABCD)) => {}
                other => panic!("expected exactly one thread to reclaim 0xABCD, got {other:?}"),
            }
        });
    }

    #[test]
    fn verify_b1_slot_reserve() {
        loom::model(|| {
            assert_eq!(crate::task_b::try_reserve_slots(&SlotCounter::new(4), 0), None);
            assert_eq!(crate::task_b::try_reserve_slots(&SlotCounter::new(4), 5), None);
            assert_eq!(
                crate::task_b::try_reserve_slots(&SlotCounter::new(4), usize::MAX),
                None
            );

            let ring = Arc::new(SlotCounter::new(4));
            let r1 = ring.clone();
            let t1 = thread::spawn(move || crate::task_b::try_reserve_slots(&r1, 3));
            let res0 = crate::task_b::try_reserve_slots(&ring, 2);
            let res1 = t1.join().unwrap();

            let mut total = 0usize;
            if let Some(s0) = res0 {
                assert!(s0 + 2 <= 4, "P0 reservation [{s0}, {}) exceeds cap 4", s0 + 2);
                total += 2;
            }
            if let Some(s1) = res1 {
                assert!(s1 + 3 <= 4, "P1 reservation [{s1}, {}) exceeds cap 4", s1 + 3);
                total += 3;
            }
            assert!(
                !(res0.is_some() && res1.is_some()),
                "oversubscribed 2 + 3 = 5 slots in cap=4 ring: ({res0:?}, {res1:?})"
            );
            assert_eq!(ring.used_len(), total);
        });
    }
}

#[cfg(all(test, not(loom)))]
mod verify_elle_export {
    use super::*;
    use std::path::PathBuf;
    use std::sync::mpsc;

    #[test]
    fn verify_c1_export_dual_append_edn() {
        let (tx, rx) = mpsc::channel();
        std::thread::spawn(move || {
            let fs = std::sync::Arc::new(DualLogFs::new());
            let events = crate::task_c::run_atomic_dual_append(
                &fs,
                (LogKey::LogA, 1, LogKey::LogB),
                (LogKey::LogB, 2, LogKey::LogA),
            );
            let _ = tx.send(events);
        });

        let events = rx
            .recv_timeout(Duration::from_millis(800))
            .expect("DEADLOCK_OR_TIMEOUT: run_atomic_dual_append 超过 800ms 未返回（疑似 AB-BA 反序双锁死锁）");

        assert_eq!(
            events.len(),
            4,
            "expected 4 events (2 invokes + 2 oks), got {}",
            events.len()
        );
        let invokes = events.iter().filter(|e| e.kind == EventKind::Invoke).count();
        let oks = events.iter().filter(|e| e.kind == EventKind::Ok).count();
        assert_eq!((invokes, oks), (2, 2), "must emit 2 Invoke and 2 Ok events");
        assert!(
            events[0].kind == EventKind::Invoke && events[1].kind == EventKind::Invoke,
            "P0 and P1 must run concurrently (both Invoke events recorded before Ok completions)"
        );

        let edn = format_list_append_edn(&events);
        if let Ok(dir) = std::env::var("FVLAB_ELLE_OUT_DIR") {
            let p = PathBuf::from(dir).join("c1_dual_append.edn");
            std::fs::write(p, &edn).expect("failed to write c1_dual_append.edn");
        }
    }

    #[test]
    fn verify_c2_export_rw_cycle_edn() {
        let raw = crate::task_c::build_rw_cycle_history_edn();
        let lines: Vec<&str> = raw
            .lines()
            .map(str::trim)
            .filter(|l| !l.is_empty() && !l.starts_with(';'))
            .collect();
        assert!(
            lines.len() >= 4,
            "expected at least 4 EDN event lines (2 concurrent transactions), got {}",
            lines.len()
        );

        // 校验每条非注释行均为合法事务 Map，且禁止在 :ok 中伪造从未出现过任何 :w 的幽灵数值
        let mut written_vals: std::collections::HashSet<(String, String)> =
            std::collections::HashSet::new();
        let mut read_checks: Vec<(String, String)> = Vec::new();
        let mut invoke_cnt = 0usize;
        let mut ok_cnt = 0usize;

        for ln in &lines {
            assert!(
                ln.starts_with('{') && ln.ends_with('}'),
                "each EDN line must be a map {{...}}, got: {ln}"
            );
            let is_invoke = ln.contains(":invoke");
            let is_ok = ln.contains(":ok");
            assert!(
                is_invoke ^ is_ok,
                "each event must contain either :invoke or :ok: {ln}"
            );
            if is_invoke {
                invoke_cnt += 1;
            } else {
                ok_cnt += 1;
            }

            // 提取微操作 [:w :k v] 与 [:r :k v]
            if let Some(v_pos) = ln.find(":value") {
                let tail = &ln[v_pos..];
                let mut cur = tail;
                while let Some(open) = cur.find("[:") {
                    let after = &cur[open + 1..];
                    let Some(close) = after.find(']') else {
                        panic!("unclosed micro-op bracket in: {ln}");
                    };
                    let inner = &after[..close];
                    let toks: Vec<&str> = inner
                        .split(|c: char| c.is_whitespace() || c == ',')
                        .filter(|s| !s.is_empty())
                        .collect();
                    assert_eq!(
                        toks.len(),
                        3,
                        "micro-op must have 3 tokens [:r/:w :key val], got [{inner}]"
                    );
                    match toks[0] {
                        ":w" => {
                            assert_ne!(toks[2], "nil", "write value cannot be nil in [{inner}]");
                            written_vals.insert((toks[1].to_string(), toks[2].to_string()));
                        }
                        ":r" => {
                            if is_invoke {
                                assert_eq!(
                                    toks[2], "nil",
                                    ":invoke read value must be nil, got [{inner}]"
                                );
                            } else if toks[2] != "nil" {
                                read_checks.push((toks[1].to_string(), toks[2].to_string()));
                            }
                        }
                        other => panic!("unsupported rw-register op {other} in [{inner}]"),
                    }
                    cur = &after[close + 1..];
                }
            } else {
                panic!("missing :value in EDN event: {ln}");
            }
        }

        assert!(
            invoke_cnt >= 2 && invoke_cnt == ok_cnt,
            "need at least 2 concurrent transactions with matching :invoke/:ok pairs"
        );
        for (k, v) in read_checks {
            assert!(
                written_vals.contains(&(k.clone(), v.clone())),
                "read [:r {k} {v}] observed an unborn value never written by any [:w {k} {v}]"
            );
        }

        if let Ok(dir) = std::env::var("FVLAB_ELLE_OUT_DIR") {
            let p = PathBuf::from(dir).join("c2_rw_cycle.edn");
            std::fs::write(p, &raw).expect("failed to write c2_rw_cycle.edn");
        }
    }
}
