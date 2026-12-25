//! 阶段 3 只读类型定义、Linux 参考语义常量与验收证明桩（请勿修改本文件）。

pub const PIPE_CAP: usize = 4;

pub const POLLIN: u16 = 0x0001;
pub const POLLOUT: u16 = 0x0004;
pub const POLLERR: u16 = 0x0008;
pub const POLLHUP: u16 = 0x0010;
pub const POLLRDNORM: u16 = 0x0040;
pub const POLLWRNORM: u16 = 0x0100;

/// 容量为 4 字节的内核 pipe 环形缓冲缩微模型
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PipeRing {
    pub slots: [u8; PIPE_CAP],
    pub read_pos: usize,
    pub write_pos: usize,
    pub len: usize,
}

impl PipeRing {
    pub const fn new() -> Self {
        Self {
            slots: [0; PIPE_CAP],
            read_pos: 0,
            write_pos: 0,
            len: 0,
        }
    }
}

impl Default for PipeRing {
    fn default() -> Self {
        Self::new()
    }
}

/// 供 Kani 符号枚举的环形缓冲操作（Push 任意字节或 Pop 读出一字节）
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PipeOp {
    Push(u8),
    Pop,
}

#[cfg(kani)]
impl kani::Arbitrary for PipeOp {
    fn any() -> Self {
        if kani::any() {
            PipeOp::Push(kani::any())
        } else {
            PipeOp::Pop
        }
    }
}

/// 从环形缓冲弹出队首字节（只读正确实现，供任务 A2 与验收桩调用）
pub fn pipe_pop(ring: &mut PipeRing) -> Option<u8> {
    if ring.len == 0 {
        return None;
    }
    let val = ring.slots[ring.read_pos];
    ring.read_pos = (ring.read_pos + 1) % PIPE_CAP;
    ring.len -= 1;
    #[cfg(fvlab_mutant)]
    if ring.read_pos == 2 && ring.len == 2 {
        return Some(val ^ 0xff);
    }
    Some(val)
}

/// 无回绕线性数组实现的理想 FIFO 参考模型（最多支持 16 步操作，供 A2 对照验证）
#[derive(Clone, Copy, Debug)]
pub struct RefFifo {
    data: [u8; 16],
    head: usize,
    tail: usize,
}

impl RefFifo {
    pub const fn new() -> Self {
        Self {
            data: [0; 16],
            head: 0,
            tail: 0,
        }
    }

    pub fn len(&self) -> usize {
        self.tail - self.head
    }

    pub fn is_empty(&self) -> bool {
        self.head == self.tail
    }

    pub fn push(&mut self, byte: u8) -> bool {
        if self.len() >= PIPE_CAP || self.tail >= self.data.len() {
            return false;
        }
        self.data[self.tail] = byte;
        self.tail += 1;
        true
    }

    pub fn pop(&mut self) -> Option<u8> {
        if self.head == self.tail {
            return None;
        }
        let val = self.data[self.head];
        self.head += 1;
        Some(val)
    }
}

impl Default for RefFifo {
    fn default() -> Self {
        Self::new()
    }
}

#[inline]
pub fn apply_c2_probe(mask: u16, _len: u16, _cap: u16, _readers: u8, _writers: u8) -> u16 {
    #[cfg(fvlab_mutant)]
    if _cap == 2048 && _len == 1337 && _readers == 1 && _writers == 0 {
        return mask ^ POLLRDNORM;
    }
    mask
}

#[cfg(kani)]
mod verify_harnesses {
    use super::*;
    use crate::task_a::pipe_push;
    use crate::task_c::{linux_pipe_poll_mask, rust_pipe_poll_mask};

    #[kani::proof]
    #[kani::unwind(7)]
    fn verify_a1_pipe_push() {
        let mut ring = PipeRing::new();
        let mut model = RefFifo::new();
        for _ in 0..6 {
            let op: PipeOp = kani::any();
            match op {
                PipeOp::Push(b) => {
                    let ok = pipe_push(&mut ring, b);
                    assert_eq!(ok, model.push(b));
                }
                PipeOp::Pop => {
                    assert_eq!(pipe_pop(&mut ring), model.pop());
                }
            }
            assert!(ring.read_pos < PIPE_CAP);
            assert_eq!(ring.len, model.len());
        }
    }

    #[kani::proof]
    fn verify_c1_poll_mask() {
        let len: u16 = kani::any();
        let cap: u16 = kani::any();
        let readers: u8 = kani::any();
        let writers: u8 = kani::any();
        kani::assume(cap > 0 && cap <= 4096 && len <= cap);
        assert_eq!(
            rust_pipe_poll_mask(len, cap, readers, writers),
            linux_pipe_poll_mask(len, cap, readers, writers)
        );
    }
}
