//! 只读参考示例：演示如何使用 `specs::sync` 双轨原语编写既能跑常规 `cargo test`、
//! 又能在 `RUSTFLAGS="--cfg loom"` 下穷举全部 C11 弱内存序交错的无锁单次发布槽。
//!
//! HB Hint：从第一天起就对着 `crate::specs::sync::*` 只写这一份生产源码——
//! 平时编译它是 100% 零开销的原生硬件原子指令；一旦敲下 `RUSTFLAGS="--cfg loom" cargo test`，
//! 同一份函数代码不改一行字，自己就躺上了 C11 弱内存序手术台接受全交错检验。

use crate::specs::sync::{Arc, AtomicBool, Ordering, UnsafeCell, thread};

/// 单生产者单消费者的一次性跨核通知槽。
pub struct ToyOneshot {
    data: UnsafeCell<u64>,
    ready: AtomicBool,
}

unsafe impl Send for ToyOneshot {}
unsafe impl Sync for ToyOneshot {}

impl ToyOneshot {
    pub fn new() -> Self {
        Self {
            data: UnsafeCell::new(0),
            ready: AtomicBool::new(false),
        }
    }

    /// 生产者：先向非原子载荷写入数据，再用 `Ordering::Release` 置就绪位。
    /// `Release` 保证上方的 `data` 写入绝不会乱序漂移到 `ready = true` 之后。
    pub fn publish(&self, value: u64) {
        self.data.with_mut(|ptr| unsafe {
            *ptr = value;
        });
        self.ready.store(true, Ordering::Release);
    }

    /// 消费者：先用 `Ordering::Acquire` 读取就绪位；一旦观察到 `true`，
    /// 即与生产者的 `Release` 闭合 happens-before 同步边，此时读 `data` 必无数据竞争且值必为 `value`。
    pub fn try_read(&self) -> Option<u64> {
        if self.ready.load(Ordering::Acquire) {
            let v = self.data.with(|ptr| unsafe { *ptr });
            Some(v)
        } else {
            None
        }
    }
}

impl Default for ToyOneshot {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(all(test, not(loom)))]
mod native_tests {
    use super::*;

    #[test]
    fn example_0_native_oneshot_smoke() {
        let slot = Arc::new(ToyOneshot::new());
        let writer_slot = slot.clone();
        let h = thread::spawn(move || {
            writer_slot.publish(0xCAFE_BABE);
        });
        h.join().unwrap();
        assert_eq!(slot.try_read(), Some(0xCAFE_BABE));
    }
}

#[cfg(all(test, loom))]
mod loom_proofs {
    use super::*;

    /// 在 `RUSTFLAGS="--cfg loom" cargo test` 下，Loom 会穷举生产者与消费者的所有交错：
    /// 消费者要么看到 `None`（尚未发布），要么看到 `Some(0xCAFE_BABE)`，绝不会读到半成品或触发数据竞争。
    #[test]
    fn example_0_loom_release_acquire() {
        loom::model(|| {
            let slot = Arc::new(ToyOneshot::new());
            let writer_slot = slot.clone();

            let writer = thread::spawn(move || {
                writer_slot.publish(0xCAFE_BABE);
            });

            if let Some(val) = slot.try_read() {
                assert_eq!(val, 0xCAFE_BABE);
            }
            writer.join().unwrap();
            assert_eq!(slot.try_read(), Some(0xCAFE_BABE));
        });
    }
}
