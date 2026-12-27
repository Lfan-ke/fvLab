//! 只读参考示例：演示 Verus 的 spec/exec 双域协同、while 循环不变量及 old/final 可变引用帧条件。
//! 可通过 `python fvlab.py check 08-verus` 运行 Verus Z3 证明与擦除幽灵代码后的原生编译检查。

use vstd::prelude::*;

verus! {

// oi, bro
// spec fn - 幽灵规格函数，只能在 requires/ensures/invariant/其他 spec fn 里调用，不能出现在 exec 代码里。编译时彻底擦除，零运行时开销。
// open - 表示对模块外公开函数体定义（类似透明内联谓词），Z3 可以直接展开它的定义来推理。不加 open 的 spec fn 对外是不透明的，调用方只能看到签名不能展开体。
//
// Leo Note：Verus 并非只翻译契约，而是把函数体内的 Rust 执行语句（绑定、算术、分支、循环）连同契约一起经
// HIR -> VIR-AST -> VIR-SST -> AIR -> SMT-LIB 逐级转译进同一份 Z3 查询（完整五级降级示意与专题总结见 notes/08-verus.md）。
//
// HB Hint（五级降级缩影——以 `fn add_one(x: u64) -> (res: u64)` 为例）：
// 1. HIR：`verus!` 展开契约属性；2. VIR-AST：剥离 Box/Rc 等纯内存包装；3. VIR-SST：表达式去副作用，为 `exec` 语句 `x + 1` 自动插入
//    防溢出 `assert(x + 1 <= u64::MAX)`；4. AIR：`requires` 变 `assume (< x MAX)`，Rust 语句 `x + 1` 变 `assign res (+ x 1)`，
//    `ensures` 变 `assert (= res (+ x 1))`；5. Z3：逐条对 `前提 && !待证断言` 判 `unsat`。

/// 幽灵规格函数（spec 模式）：使用永不溢出的数学整数 `int`，编译期彻底擦除。
pub open spec fn clamp_math(x: int, lo: int, hi: int) -> int {   // 无界数学整数，永不溢出。
    if x < lo {
        lo
    } else if x > hi {
        hi
    } else {
        x
    }
}

/// 示例 1：机器执行函数（exec 模式）的前后置条件，利用 `as int` 将 `u64` 抬升至幽灵数学域比对。
pub fn example_0_clamp_u64(x: u64, lo: u64, hi: u64) -> (res: u64)
    requires
        lo <= hi,
    ensures
        lo <= res <= hi,
        res as int == clamp_math(x as int, lo as int, hi as int),
{
    if x < lo {
        lo
    } else if x > hi {
        hi
    } else {
        x
    }
}

pub struct CounterWithTag {
    pub count: u64,
    pub owner_tag: u64,
}

/// 示例 2：可变引用 `&mut T` 的前后态区分（`old(c)` 表示调用前，`final(c)` 表示返回时）与显式帧条件。
pub fn example_0_bump_counter_framed(c: &mut CounterWithTag)
    requires
        old(c).count < u64::MAX,
    ensures
        final(c).count == old(c).count + 1,
        // 显式帧条件：向调用方承诺绝未篡改同结构体内的正交字段 owner_tag
        final(c).owner_tag == old(c).owner_tag,
{
    c.count = c.count + 1;
}

/// 示例 3：带 `invariant` 与 `decreases` 的无界 `while` 循环（Verus 默认强制检查 exec 算术不溢出）。
pub fn example_0_even_steps(n: u64) -> (acc: u64)
    requires
        n <= 1_000_000_000,
    ensures
        acc == 2 * n,
{
    let mut i: u64 = 0;
    let mut acc: u64 = 0;
    while i < n
        invariant
            0 <= i <= n,
            // 注意：Verus 循环体只看见 invariant 块内的断言，需把防溢出的前置上界一并带入！
            n <= 1_000_000_000,
            acc == 2 * i,
        decreases n - i,
    {
        i = i + 1;
        acc = acc + 2;
    }
    acc
}

} // verus!
