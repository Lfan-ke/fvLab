//! 任务 B：利用 `Ghost` 抽象序列视图（`ring@`）与 `old`/`final` 显式帧条件证明无界内核环形缓冲。
//! 本文件需完成：ring_push（B1）、ring_pop（B2）。
//!
//! Leo Note：模块化验证不是把所有被调函数递归内联展开，而是契约合成——验证当前函数时展开当前函数自身的 Rust 语句以证其兑现 `ensures`；
//! 验证调用方时绝不展开被调函数体，被调函数的 `ensures` 直接变成调用方唯一的局部前提。因此漏写自己的 `ensures`（如漏掉帧条件），
//! 在被其他模块调用时就等于给调用方漏写了前提，直接触发跨调用状态失忆（逐行三层精注详见 notes/08-verus.md）。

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
    // let slot = ring.head + ring.len;
    let rem = ring.cap - ring.head;
    let slot = if ring.len < rem {
        ring.head + ring.len
    } else {
        ring.len - rem
    };
    ring.buf.set(slot, byte);
    ring.len = ring.len + 1;
    proof { assert(ring@ =~= old(ring)@.push(byte)); }  // 证明域代码，编译期擦除
    true

    // ===== HB 01 BEGIN =====
    // HB Hint（显式结构化量词证明 `assert forall ... implies ... by` + `#[trigger]`——当遇到嵌套二级容器、`=~=` 无法自动触发时，
    // 用此句式逐个下标 `i` 手工喂给 Z3 实例化是 Verus 系统项目最核心的进阶破局手法）：
    // proof {
    //     assert forall|i: int| 0 <= i < ring@.len() implies #[trigger] ring@[i] == old(ring)@.push(byte)[i] by {};
    //     assert(ring@ =~= old(ring)@.push(byte));
    // }
    // true
    // ===== HB 01 END =====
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
        // final(ring).well_formed(),
        final(ring).well_formed(),
        final(ring).cap == old(ring).cap,
        final(ring).quota_tag == old(ring).quota_tag,
        old(ring)@.len() == 0 ==> (res.is_none() && final(ring)@ =~= old(ring)@),
        old(ring)@.len() > 0 ==> (res == Some(old(ring)@[0])
            && final(ring)@ =~= old(ring)@.subrange(1, old(ring)@.len() as int)),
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
    proof {  // 里面可以写 assert 辅助 Z3 推理，但不能有副作用。
        assert(ring@ =~= old(ring)@.subrange(1, old(ring)@.len() as int));
        // ring@ 是当前物理状态投影出的抽象序列（View::view）。
        // old(ring)@ 是进入函数前的抽象序列。
        // old(ring)@.push(byte) 是旧序列尾部追加 byte 后的新数学序列。
        // =~= 是外延相等触发器：提示 Z3 把"两个 Seq 相等"拆成
        //   "长度相等 且 任意下标 i 的元素相等"，
        // 然后展开 ring@ 的 view 定义（buf[(head+i)%cap]）和 push 的定义，
        // 逐下标证明物理折返写入后的抽象序列 == 旧序列追加 byte。
        // 没有这行，Z3 可能不会自动展开 view 的复杂定义，导致 ensures 证不出来。

    }
    Some(out)

    // ===== HB 01 BEGIN =====
    // HB Hint（显式绑定目标切片 `expected` 并配合 `#[trigger] ring@[i]` 逐项对齐证明）：
    // proof {
    //     let expected = old(ring)@.subrange(1, old(ring)@.len() as int);
    //     assert forall|i: int| 0 <= i < ring@.len() implies #[trigger] ring@[i] == expected[i] by {};
    //     assert(ring@ =~= expected);
    // }
    // Some(out)
    // ===== HB 01 END =====
}

} // verus!
