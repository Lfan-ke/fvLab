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
        // ===== 01 BEGIN =====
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
        // ===== 01 END =====

        // ===== HB 02 BEGIN =====
        // HB Hint（Linux refcount_dec_and_test 与 Rust std::sync::Arc::drop 标准热路径优化）：
        // 非最后持有者只需 `Release` 把自己此前对 payload 的读写推出去，完全没必要承担 `Acquire` 开销；
        // 只有观测到 `prev == 1` 的唯一最后回收者才补一条 `fence(Ordering::Acquire)`，在 ARM64/RISC-V 多核高争用下更省屏障。
        // let prev = obj.refcnt.fetch_sub(1, Ordering::Release);
        // if prev != 1 {
        //     return None;
        // }
        // atomic::fence(Ordering::Acquire);
        // Some(obj.payload.with_mut(|ptr| unsafe {
        //     let v = *ptr;
        //     *ptr = 0;
        //     v
        // }))
        // ===== HB 02 END =====

        // ===== HB 03 BEGIN =====
        // HB Hint（C11 Release-Sequence 同变量 Load-Acquire 闭环）：
        // 不用独立 `fence(Acquire)`，而是在 `prev == 1` 分支对同一个原子变量 `obj.refcnt` 做一次 `load(Ordering::Acquire)`；
        // 因所有前序递减均构成 `refcnt` 修改序上的 Release Sequence，该 Acquire 读同样能合法汇合全部前序线程的因果时钟。
        // if obj.refcnt.fetch_sub(1, Ordering::Release) != 1 {
        //     return None;
        // }
        // let _ = obj.refcnt.load(Ordering::Acquire);
        // Some(obj.payload.with_mut(|ptr| unsafe {
        //     core::mem::replace(&mut *ptr, 0)
        // }))
        // ===== HB 03 END =====

        // ===== HB 04 BEGIN =====
        // HB Hint（按计数值分级设序的 CAS 循环，常见于需同时防 0 下溢或配合 Weak 弱引用升级的内核句柄表）：
        // `cur > 1` 时仅需 `Release`；`cur == 1` 归零拍才升级为 `AcqRel` 获取独占销毁权。
        // let mut cur = obj.refcnt.load(Ordering::Relaxed);
        // loop {
        //     assert!(cur >= 1, "kref underflow");
        //     let success_ord = if cur == 1 { Ordering::AcqRel } else { Ordering::Release };
        //     match obj.refcnt.compare_exchange_weak(cur, cur - 1, success_ord, Ordering::Relaxed) {
        //         Ok(_) if cur == 1 => {
        //             return Some(obj.payload.with_mut(|ptr| unsafe {
        //                 core::mem::replace(&mut *ptr, 0)
        //             }));
        //         }
        //         Ok(_) => return None,
        //         Err(actual) => cur = actual,
        //     }
        // }
        // ===== HB 04 END =====

        // ===== HB 05 BEGIN =====
        // HB Hint（全局顺序一致性 `SeqCst` 兜底对照）：
        // 语义必然正确（`SeqCst` 强于 `AcqRel`），但在 x86-64/ARM64 上会比 `01`/`HB 02` 多付出全局总序屏障成本。
        // (obj.refcnt.fetch_sub(1, Ordering::SeqCst) == 1).then(|| {
        //     obj.payload.with_mut(|ptr| unsafe { core::mem::replace(&mut *ptr, 0) })
        // })
        // ===== HB 05 END =====
    }
}

// HB Hint：为什么这里要加 `#[cfg(all(test, loom))]`？
// 上方的 `kref_put_and_reclaim` 只写一份源码，借助 `specs::sync` 同时服务生产环境（`std::sync` 原生硬件原子指令）
// 与验证环境（`loom::sync`）；而下方的 `loom::model` 检验入口仅在传入 `RUSTFLAGS="--cfg loom"` 时才编译激活，
// 配合 `Cargo.toml` 的 `[target.'cfg(loom)'.dependencies]`，确保日常生产构建连 `loom` 依赖都不会链接。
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
