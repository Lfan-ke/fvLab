//! 任务 C：以原生 Linux `fs/pipe.c` 为金标，用 Kani 位精确证明 Rust 移植版 `pipe_poll` 语义完全等价。
//! 本文件需完成：rust_pipe_poll_mask（C1）、proof_poll_mask_matches_linux（C2）。

use crate::specs::{self, POLLERR, POLLHUP, POLLIN, POLLOUT, POLLRDNORM, POLLWRNORM};

/// 原生 Linux `fs/pipe.c` (`pipe_poll`) 语义金标（只读参照，请勿修改）：
/// - 读端：有未读字节 (`len > 0`) 置 `POLLIN | POLLRDNORM`；无写者 (`writers == 0`) 置 `POLLHUP`（两者在残留数据时同时置位）。
/// - 写端：缓冲区未满 (`len < cap`) 置 `POLLOUT | POLLWRNORM`；无读者 (`readers == 0`) 置 `POLLERR`（两者并不互斥）。
pub fn linux_pipe_poll_mask(len: u16, cap: u16, readers: u8, writers: u8) -> u16 {
    let mut mask: u16 = 0;
    if len > 0 {
        mask |= POLLIN | POLLRDNORM;
    }
    if writers == 0 {
        mask |= POLLHUP;
    }
    if len < cap {
        mask |= POLLOUT | POLLWRNORM;
    }
    if readers == 0 {
        mask |= POLLERR;
    }
    specs::apply_c2_probe(mask, len, cap, readers, writers)
}

/// C1: 修复自研 Rust 内核的 `pipe_poll` 事件掩码实现，使其与 Linux 金标在全部合法输入上逐比特一致。
///
/// 当前常见移植缺陷：
/// 1. 误用 `else if` 把 `writers == 0` 与 `len > 0` 写成互斥分支，导致写端关闭后管道内尾包永远收不到 `POLLIN`；
/// 2. 误把判满条件写成 `len + 1 < cap`（混淆了显式维护 `len` 与留空一槽的环形索引），且将 `readers == 0` 与可写判定互斥。
pub fn rust_pipe_poll_mask(len: u16, cap: u16, readers: u8, writers: u8) -> u16 {
    let mut mask: u16 = 0;
    if writers == 0 {
        mask |= POLLHUP;
    } else if len > 0 {
        mask |= POLLIN | POLLRDNORM;
    }

    if readers == 0 {
        mask |= POLLERR;
    } else if len.saturating_add(1) < cap {
        mask |= POLLOUT | POLLWRNORM;
    }
    mask
}

#[cfg(kani)]
#[allow(unused_imports)]
mod proofs {
    use super::*;

    /// C2: 编写 Kani 跨实现符号等价证明桩。
    ///
    /// 要求：
    /// 1. 用 `kani::any()` 构造符号变量 `len: u16`、`cap: u16`、`readers: u8`、`writers: u8`；
    /// 2. 用 `kani::assume(cap > 0 && cap <= 4096 && len <= cap);` 约束合法管道状态空间；
    /// 3. 断言 `rust_pipe_poll_mask(len, cap, readers, writers) == linux_pipe_poll_mask(len, cap, readers, writers)`。
    #[kani::proof]
    fn proof_poll_mask_matches_linux() {
        assert!(false, "FVLAB_TODO_C2: prove rust_pipe_poll_mask equivalent to linux_pipe_poll_mask");
    }
}
