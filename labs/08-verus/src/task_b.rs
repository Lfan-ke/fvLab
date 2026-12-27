//! 任务 B：利用 `Ghost` 抽象序列视图（`ring@`）与 `old`/`final` 显式帧条件证明无界内核环形缓冲。
//! 本文件需完成：ring_push（B1）、ring_pop（B2）。

use vstd::prelude::*;
use crate::specs::KernelRing;

verus! {

/// B1: 修复无界环形缓冲入队函数的跨尾回绕与 `usize` 溢出缺陷，并用外延相等 `=~=` 证通幽灵 FIFO 序列演进。
///
/// 阅读提示：
/// 请先细读本函数头顶已写好的 `ensures` 契约（这也是下方 B2 的参考范本）：
/// - 在 Verus 新版可变引用模型中，`old(ring)` 指代调用前状态，`final(ring)` 指代函数返回时状态；
/// - `final(ring).cap == old(ring).cap` 与 `final(ring).quota_tag == old(ring).quota_tag` 是**帧条件**；
/// - `final(ring)@ =~= old(ring)@.push(byte)` 表示物理折返数组经 `KernelRing::view` 投影后的幽灵序列尾部恰好追加了 `byte`。
///
/// 修复要求：
/// 1. 用 `let rem = ring.cap - ring.head;` 判断 `ring.len < rem`，无溢出地算出物理写入槽位 `slot`；
/// 2. 更新 `ring.buf.set(slot, byte)` 与 `ring.len = ring.len + 1` 后，在 `proof { ... }` 块中断言
///    `assert(ring@ =~= old(ring)@.push(byte));` 触发 Z3 逐下标比对新旧抽象序列。
pub fn ring_push(ring: &mut KernelRing, byte: u8) -> (ok: bool)
    requires
        old(ring).well_formed(),
    ensures
        final(ring).well_formed(),
        final(ring).cap == old(ring).cap,
        final(ring).quota_tag == old(ring).quota_tag,
        old(ring)@.len() < old(ring).cap ==> (ok && final(ring)@ =~= old(ring)@.push(byte)),
        old(ring)@.len() == old(ring).cap ==> (!ok && final(ring)@ =~= old(ring)@),
{
    if ring.len == ring.cap {
        return false;
    }
    // BUG: 直接相加既可能在超大 cap 下触发 usize 溢出，也在跨过数组末尾时未折返越界！
    let slot = ring.head + ring.len;
    ring.buf.set(slot, byte);
    ring.len = ring.len + 1;
    true
}

/// B2: 为出队函数 `ring_pop` 补全完整的后置契约（含 `quota_tag` 显式帧条件与幽灵序列切片精化）。
///
/// 为什么“单测全绿、函数体明明没改 `quota_tag`，集成验证却照样炸”？
/// 在模块化演绎验证中，调用方（如 `specs::verify_b2_ring_pop_and_frame`）**绝不会偷看 `ring_pop` 的函数体**，
/// 它只认 `ring_pop` 签名上的 `ensures` 合同！如果 `ensures` 漏写了 `final(ring).quota_tag == old(ring).quota_tag`，
/// 验证器必须按最坏情况假设 `ring_pop` 可能把 `quota_tag` 改成了任意垃圾值！
///
/// 修复要求（函数体逻辑已正确，只需补齐 `ensures` 与尾部 `proof` 触发断言）：
/// 1. 保留 `final(ring).well_formed()`；
/// 2. 补齐帧条件：`final(ring).cap == old(ring).cap` 与 `final(ring).quota_tag == old(ring).quota_tag`；
/// 3. 补齐空队分支：`old(ring)@.len() == 0 ==> (res.is_none() && final(ring)@ =~= old(ring)@)`；
/// 4. 补齐非空分支：`old(ring)@.len() > 0 ==> (res == Some(old(ring)@[0]) && final(ring)@ =~= old(ring)@.subrange(1, old(ring)@.len() as int))`；
/// 5. 在出队返回前加 `proof { assert(ring@ =~= old(ring)@.subrange(1, old(ring)@.len() as int)); }` 辅助外延相等消解。
pub fn ring_pop(ring: &mut KernelRing) -> (res: Option<u8>)
    requires
        old(ring).well_formed(),
    ensures
        // BUG: 仅声明了结构良构，漏写了帧条件（cap / quota_tag 守恒）与幽灵 FIFO 出队精化契约！
        final(ring).well_formed(),
{
    if ring.len == 0 {
        return None;
    }
    let out = ring.buf[ring.head];
    ring.head = if ring.head + 1 == ring.cap {
        0
    } else {
        ring.head + 1
    };
    ring.len = ring.len - 1;
    Some(out)
}

} // verus!
