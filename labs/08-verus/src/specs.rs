//! 只读共享数据结构与权威验证桩（请勿修改本文件）。

use vstd::prelude::*;

verus! {

/// 任意无界容量 `cap` 的内核环形字节缓冲区，附带一个正交的所属配额标签 `quota_tag`。
pub struct KernelRing {
    pub buf: Vec<u8>,
    pub head: usize,
    pub len: usize,
    pub cap: usize,
    /// 模拟相邻子系统状态（如 fd 配额或 cgroup 标签）：缓冲区读写绝不应污染该字段。
    pub quota_tag: u64,
}

impl KernelRing {
    /// 物理结构良构不变量：容量为正、底层 Vec 长度等于 cap、head 与 len 落在合法区间。
    pub open spec fn well_formed(&self) -> bool {
        &&& self.cap > 0
        &&& self.buf@.len() == self.cap
        &&& self.head < self.cap
        &&& self.len <= self.cap
    }

    /// 幽灵物理槽位映射：将逻辑队头偏移 `0 <= i < len` 映射到底层 `buf` 物理下标。
    pub open spec fn slot_index(&self, i: int) -> int {
        if self.head + i < self.cap {
            self.head + i
        } else {
            self.head + i - self.cap
        }
    }

    /// 幽灵抽象序列视图（支持 `ring@` 语法）：将物理折返数组投影为纯数学 FIFO 序列 `Seq<u8>`。
    pub open spec fn view(&self) -> Seq<u8> {
        Seq::new(self.len as nat, |i: int| self.buf@[self.slot_index(i)])
    }
}

pub mod verify_harnesses {
    use super::*;
    use crate::task_a::{binary_search_u64, is_sorted_u64};
    use crate::task_b::{ring_pop, ring_push};
    use crate::task_c::{arch_align_down_4k_asm, split_va_4k};

    /// A1 权威检定：验证 `is_sorted_u64` 与任意下标对 `i < j` 的非递减序充要等价。
    pub proof fn verify_a1_sorted_spec()
        ensures
            forall|s: Seq<u64>, i: int, j: int|
                is_sorted_u64(s) && 0 <= i < j < s.len() ==> s[i] <= s[j],
            is_sorted_u64(seq![10u64, 20u64, 20u64, 50u64]),
            !is_sorted_u64(seq![30u64, 10u64]),
    {
        let bad = seq![30u64, 10u64];
        assert(bad[0] > bad[1]);
    }

    /// A2 权威检定：对任意无界长度有序切片调用 `binary_search_u64`，核验命中与未命中完备契约。
    pub fn verify_a2_binary_search(v: &[u64], key: u64) -> (res: Option<usize>)
        requires
            forall|i: int, j: int| 0 <= i < j < v@.len() ==> v@[i] <= v@[j],
        ensures
            match res {
                Some(idx) => idx < v@.len() && v@[idx as int] == key,
                None => forall|k: int| 0 <= k < v@.len() ==> v@[k] != key,
            },
    {
        assert(is_sorted_u64(v@));
        binary_search_u64(v, key)
    }

    /// B1 权威检定：在任意无界容量 `cap >= 2` 且任意初始 `head` 下连续两次 `ring_push`（覆盖跨尾回绕）。
    pub fn verify_b1_ring_push(ring: &mut KernelRing, b1: u8, b2: u8)
        requires
            old(ring).well_formed(),
            old(ring).cap >= 2,
            old(ring)@.len() == 0,
        ensures
            final(ring).well_formed(),
            final(ring).cap == old(ring).cap,
            final(ring).quota_tag == old(ring).quota_tag,
            final(ring)@ =~= seq![b1, b2],
    {
        let ok1 = ring_push(ring, b1);
        assert(ok1);
        let ok2 = ring_push(ring, b2);
        assert(ok2);
        proof {
            assert(ring@ =~= seq![b1, b2]);
        }
    }

    /// B2 权威检定：调用 `ring_push` + `ring_pop` 组合流程，检验 FIFO 序列精化与 `quota_tag` 帧条件守恒！
    pub fn verify_b2_ring_pop_and_frame(ring: &mut KernelRing, b1: u8, b2: u8)
        requires
            old(ring).well_formed(),
            old(ring).cap >= 2,
            old(ring)@.len() == 0,
        ensures
            final(ring).well_formed(),
            final(ring).cap == old(ring).cap,
            // 若 ring_pop 的 ensures 漏写了 quota_tag 帧条件，下行在模块化验证中必然报 postcondition 失败！
            final(ring).quota_tag == old(ring).quota_tag,
            final(ring)@ =~= Seq::<u8>::empty(),
    {
        let ok1 = ring_push(ring, b1);
        assert(ok1);
        let ok2 = ring_push(ring, b2);
        assert(ok2);
        let p1 = ring_pop(ring);
        assert(p1 == Some(b1));
        let p2 = ring_pop(ring);
        assert(p2 == Some(b2));
        let p3 = ring_pop(ring);
        assert(p3.is_none());
    }

    /// C1 权威检定：核验底层内嵌汇编包装函数 `arch_align_down_4k_asm` 对上层暴露的 4KB 页对齐契约。
    pub fn verify_c1_asm_contract(va: usize) -> (base: usize)
        ensures
            base <= va,
            va - base < 4096,
            base % 4096 == 0,
    {
        arch_align_down_4k_asm(va)
    }

    /// C2 权威检定：核验上层纯安全函数 `split_va_4k` 能否零溢出拆解并无损还原任意 64 位虚拟地址。
    pub fn verify_c2_split_va(va: usize) -> (parts: (usize, usize))
        ensures
            parts.0 % 4096 == 0,
            parts.1 < 4096,
            parts.0 + parts.1 == va,
    {
        split_va_4k(va)
    }
}

} // verus!
