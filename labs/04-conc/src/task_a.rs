//! 任务 A：用 Loom 捕获内核引用计数（kref_put / Arc::drop）弱内存序导致的数据竞争。
//! 本文件需完成：kref_put_and_reclaim（A1）、loom_kref_no_uaf_race（A2）。

#[allow(unused_imports)]
use crate::specs::KernelObj;
#[allow(unused_imports)]
use crate::specs::sync::{Arc, Ordering, atomic, thread};

/// A1: 修复内核对象引用计数递减与最后持有者独占回收的内存序。
///
/// 契约：
/// - 将 `obj.refcnt` 原子减 1；
/// - 若减 1 前的旧计数 `prev != 1`，说明仍有其他核心持有该对象，立即返回 `None`；
/// - 若 `prev == 1`（计数从 1 归 0），当前线程成为唯一最后持有者，读取并清零 `obj.payload`，返回 `Some(old_val)`。
///
/// 当前缺陷：
/// `Ordering::Relaxed` 既未把非最后持有者在此之前的 `peek_payload` 访问按 `Release` 发布出去，
/// 也未在最后持有者清零 `payload` 前建立 `Acquire` 同步屏障，在 ARM64 / RISC-V 及 C11 模型下触发并发读写竞争！
pub fn kref_put_and_reclaim(obj: &KernelObj) -> Option<u64> {
    #[cfg(fvlab_mutant)]
    {
        // 变异体：只写了 Release 却漏掉最后持有者的 Acquire 屏障（用于检定你的 A2 模型桩是否足够严密）
        let prev = obj.refcnt.fetch_sub(1, Ordering::Release);
        if prev != 1 {
            return None;
        }
        let val = obj.payload.with_mut(|ptr| unsafe {
            let v = *ptr;
            *ptr = 0;
            v
        });
        return Some(val);
    }

    #[cfg(not(fvlab_mutant))]
    {
        // let prev = obj.refcnt.fetch_sub(1, Ordering::Relaxed);
        let prev = obj.refcnt.fetch_sub(1, Ordering::AcqRel);
        if prev != 1 {
            return None;
        }
        let val = obj.payload.with_mut(|ptr| unsafe {
            let v = *ptr;
            *ptr = 0;
            v
        });
        Some(val)
    }
}

#[cfg(all(test, loom))]
#[allow(unused_imports)]
mod proofs {
    use super::*;

    /// A2: 编写双线程 Loom 模型桩，穷举引用计数并发递减与回收的全部 C11 内存序交错。
    ///
    /// 要求：
    /// 1. 在 `loom::model(|| { ... })` 内创建 `let obj = Arc::new(KernelObj::new(2, 0x10));`；
    /// 2. 派生子线程：先调用 `assert_eq!(o1.peek_payload(), 0x10);`，再返回 `kref_put_and_reclaim(&o1)`；
    /// 3. 主线程：同样先调用 `assert_eq!(obj.peek_payload(), 0x10);`，再调用 `kref_put_and_reclaim(&obj)`；
    /// 4. 断言两线程返回值中**恰好只有一个**为 `Some(0x10)`，另一个为 `None`。
    #[test]
    fn loom_kref_no_uaf_race() {
        // panic!("FVLAB_TODO_A2: implement 2-thread loom::model harness for kref_put_and_reclaim");
        loom::model(|| {
            let obj = Arc::new(KernelObj::new(2, 0x10));
            let o1 = obj.clone();

            let t = thread::spawn(move || {
                assert_eq!(o1.peek_payload(), 0x10);
                kref_put_and_reclaim(&o1)
            });

            assert_eq!(obj.peek_payload(), 0x10);
            let main_ret = kref_put_and_reclaim(&obj);

            let child_ret = t.join().unwrap();

            let some_count = (main_ret == Some(0x10)) as u8 + (child_ret == Some(0x10)) as u8;
            let none_count = (main_ret.is_none()) as u8 + (child_ret.is_none()) as u8;
            assert_eq!(some_count, 1);
            assert_eq!(none_count, 1);
        });
    }
}
