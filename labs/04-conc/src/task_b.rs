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
        // ===== 01 BEGIN =====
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
        // ===== 01 END =====

        // ===== HB 02 BEGIN =====
        // HB Hint（Rust 标准库函数式组合子 `fetch_update`）：
        // 内部等价展开为 `compare_exchange_weak` 循环；闭包返回 `Some(next)` 时尝试 CAS 更新并返回 `Ok(old)`，
        // 闭包返回 `None` 时立即中止循环返回 `Err(cur)`，四行即可零样板完成无溢出预留。
        // ring.used
        //     .fetch_update(Ordering::AcqRel, Ordering::Relaxed, |cur| {
        //         (count <= ring.cap.saturating_sub(cur)).then(|| cur + count)
        //     })
        //     .ok()
        // ===== HB 02 END =====

        // ===== HB 03 BEGIN =====
        // HB Hint（强 CAS `compare_exchange` + `checked_add` 显式防算术上溢）：
        // 在 RISC-V（`lr.d`/`sc.d`）与 ARM64（`ldxr`/`stxr`）上，强 `compare_exchange` 遇到伪失败会在硬件层内层重试，
        // 而外层本身已是重试循环时优先用 `01` 的 `compare_exchange_weak` 可省掉一层嵌套跳转。
        // let mut cur = ring.used.load(Ordering::Acquire);
        // loop {
        //     let next = cur.checked_add(count).filter(|&n| n <= ring.cap)?;
        //     match ring.used.compare_exchange(cur, next, Ordering::AcqRel, Ordering::Acquire) {
        //         Ok(_) => return Some(cur),
        //         Err(actual) => cur = actual,
        //     }
        // }
        // ===== HB 03 END =====

        // ===== HB 04 BEGIN =====
        // HB Hint（C11 单变量修改序一致性：为什么此处全 `Relaxed` 在 Loom 下也能过，什么时候必须升级？）：
        // C11 保证同一个原子变量上的所有 RMW（CAS）严格排成一条全序链，绝不会让两个线程对同一个 `cur` 同时 CAS 成功；
        // 因此若仅分配单调递增且永不回收的槽位下标，`Relaxed` 已无超卖；但若槽位是环形复用的（消费者退还 `used`），
        // 就必须像 `01` 那样用 `Acquire`/`AcqRel` 防止新生产者写槽位漂移到旧消费者读完之前！
        // let mut cur = ring.used.load(Ordering::Relaxed);
        // while count <= ring.cap.saturating_sub(cur) {
        //     match ring.used.compare_exchange_weak(
        //         cur,
        //         cur + count,
        //         Ordering::Relaxed,
        //         Ordering::Relaxed,
        //     ) {
        //         Ok(_) => return Some(cur),
        //         Err(actual) => cur = actual,
        //     }
        // }
        // None
        // ===== HB 04 END =====
    }
}

// HB Hint：`try_reserve_slots` 同样遵循“一份源码双模切换”——生产构建走零开销 `std::sync::atomic`，
// 开启 `--cfg loom` 时下方模型桩才参与编译，把上方同一份函数直接切入 Loom 调度器穷举线程抢占交错。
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
