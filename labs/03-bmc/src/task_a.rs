//! 任务 A：用 Kani 捕获 Rust pipe 环形缓冲跨回绕越界，并体会展开深度上界 k。
//! 本文件需完成：pipe_push（A1）、proof_pipe_ring_fifo（A2）。

#[cfg(kani)]
#[allow(unused_imports)]
use crate::specs::{PipeOp, RefFifo, pipe_pop};
use crate::specs::{PIPE_CAP, PipeRing};

/// A1: 修复环形缓冲写入函数中的回绕 off-by-one 越界缺陷。
///
/// 为什么普通单测没抓到？
/// 若单测只执行「连续 push 4 次填满 → 连续 pop 4 次清空」就结束，`write_pos` 停在 4 但从未被解引用；
/// 只有当缓冲区写满 4 次、至少 pop 腾出空位、再执行第 5 次 push（累计至少第 6 步操作）时，
/// 才会真正触发 `ring.slots[4]` 数组越界崩溃！
pub fn pipe_push(ring: &mut PipeRing, byte: u8) -> bool {
    if ring.len >= PIPE_CAP {
        return false;
    }
    let idx = ring.write_pos;
    ring.slots[idx] = byte;
    ring.write_pos = if ring.write_pos + 1 >= PIPE_CAP {
        0
    } else {
        ring.write_pos + 1
    };
    ring.len += 1;
    true
}

#[cfg(kani)]
#[allow(unused_imports)]
mod proofs {
    use super::*;

    /// A2: 编写 Kani 有界证明桩，验证 6 步任意 Push / Pop 序列下的环形缓冲安全性与 FIFO 一致性。
    ///
    /// 要求：
    /// 1. 循环执行 6 步操作（`for _ in 0..6`），并确保上方的 `#[kani::unwind(7)]` 满足 N + 1 = 7；
    ///    （可先尝试把 7 改成 5 或只循环 4 步，观察 Kani 的展开完备性报错与浅展开漏检现象！）
    /// 2. 同时维护 `let mut ring = PipeRing::new();` 与理想参考队列 `let mut model = RefFifo::new();`；
    /// 3. 每步用 `let op: PipeOp = kani::any();` 生成任意符号操作：
    ///    - `PipeOp::Push(b)`：断言 `pipe_push(&mut ring, b) == model.push(b)`；
    ///    - `PipeOp::Pop`：断言 `pipe_pop(&mut ring) == model.pop()`。
    #[kani::proof]
    #[kani::unwind(7)]
    fn proof_pipe_ring_fifo() {
        // assert!(false, "FVLAB_TODO_A2: implement 6-step symbolic PipeRing equivalence harness");
        let mut ring = PipeRing::new();
        let mut model = RefFifo::new();

        for _ in 0..6 {
            let op: PipeOp = kani::any();
            match op {
                PipeOp::Push(b) => {
                    let pushed = pipe_push(&mut ring, b);
                    let expected = model.push(b);
                    assert_eq!(pushed, expected);
                }
                PipeOp::Pop => {
                    let popped = pipe_pop(&mut ring);
                    let expected = model.pop();
                    assert_eq!(popped, expected);
                }
            }
        }
    }
}
