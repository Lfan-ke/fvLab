//! 任务 B：用 Loom 捕获无锁环形槽位预留中的 Check-Then-Act（TOCTOU）超卖竞态，并用 CAS 循环修复。
//! 本文件需完成：try_reserve_slots（B1）、loom_concurrent_slot_reserve（B2）。

#[allow(unused_imports)]
use crate::specs::SlotCounter;
#[allow(unused_imports)]
use crate::specs::sync::{Arc, Ordering, thread};

/// B1: 在不加互斥锁的前提下，从容量 `ring.cap` 中原子预留连续 `count` 个槽位。
///
/// 契约：
/// - 若 `count == 0` 或剩余空间不足（`count > ring.cap - cur`），不修改 `ring.used` 并返回 `None`；
/// - 否则将 `ring.used` 原子推进 `cur + count`，返回本次预留区间的起始下标 `Some(cur)`。
///
/// 当前缺陷：
/// 单线程测试全绿，但 `load` 检查与 `fetch_add` 扣减分成了两步！当 `cap = 4`、两个线程并发请求 `3` 和 `2` 时，
/// 两者同时读到 `cur = 0` 通过边界检查，随后双双 `fetch_add` 把 `used` 推到 `5 > 4` 越界！
/// 请改用 `compare_exchange_weak`（或 `compare_exchange`）循环实现原子预留。
pub fn try_reserve_slots(ring: &SlotCounter, count: usize) -> Option<usize> {
    if count == 0 {
        return None;
    }

    #[cfg(fvlab_mutant)]
    {
        let cur = ring.used.load(Ordering::Relaxed);
        if count > ring.cap.saturating_sub(cur) {
            return None;
        }
        let start = ring.used.fetch_add(count, Ordering::Relaxed);
        return Some(start);
    }

    #[cfg(not(fvlab_mutant))]
    {
        let mut cur = ring.used.load(Ordering::Relaxed);
        loop {
            if count > ring.cap.saturating_sub(cur) {
                return None;
            }
            let new = cur + count;
            match ring.used.compare_exchange_weak(
                cur,
                new,
                Ordering::AcqRel,
                Ordering::Relaxed,
            ) {
                Ok(_) => return Some(cur),
                Err(actual) => cur = actual,
            }
        }
    }
}

#[cfg(all(test, loom))]
#[allow(unused_imports)]
mod proofs {
    use super::*;

    /// B2: 编写双线程争用 Loom 模型桩，验证 `try_reserve_slots` 绝不超卖或越界。
    ///
    /// 要求：
    /// 1. 在 `loom::model(|| { ... })` 内创建 `let ring = Arc::new(SlotCounter::new(4));`；
    /// 2. 派生子线程调用 `try_reserve_slots(&r1, 3)`，主线程并发调用 `try_reserve_slots(&ring, 2)`；
    /// 3. 断言任意返回的 `Some(start)` 均满足 `start + req <= 4`，两线程不可能同时成功，
    ///    且最终 `ring.used_len()` 精确等于成功预留的槽位数。
    #[test]
    fn loom_concurrent_slot_reserve() {
        // panic!("FVLAB_TODO_B2: implement 2-thread contending loom::model harness for try_reserve_slots");
        loom::model(|| {
            let ring = Arc::new(SlotCounter::new(4));
            let r1 = ring.clone();

            let child = thread::spawn(move || try_reserve_slots(&r1, 3));

            let main_ret = try_reserve_slots(&ring, 2);
            let child_ret = child.join().unwrap();

            if let Some(start) = main_ret {
                assert!(start + 2 <= 4);
            }
            if let Some(start) = child_ret {
                assert!(start + 3 <= 4);
            }

            let success_count = (main_ret.is_some() as usize) + (child_ret.is_some() as usize);
            assert!(success_count <= 1);

            let reserved = main_ret.map(|_| 2).unwrap_or(0)
                + child_ret.map(|_| 3).unwrap_or(0);
            assert_eq!(ring.used_len(), reserved);
        });
    }
}
