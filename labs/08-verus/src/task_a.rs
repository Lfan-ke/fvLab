//! 任务 A：使用 Verus 证明任意无界长度有序切片上的零溢出二分查找。
//! 本文件需完成：is_sorted_u64（A1）、binary_search_u64（A2）。

use vstd::prelude::*;

// Kani 有界展开 -> Verus 无界归纳

verus! {

/// A1: 在幽灵规格域（`spec`）定义序列 `Seq<u64>` 的全局成对非递减有序谓词。
///
/// 为什么推荐写成成对量词 `forall|i: int, j: int| 0 <= i < j < s.len() ==> s[i] <= s[j]`，
/// 而不是相邻项 `s[i] <= s[i + 1]`？
/// 在二分查找中，当已知 `v@[mid] < key` 时，我们需要一步推出**所有** `0 <= k <= mid` 都满足 `v@[k] <= v@[mid] < key`；
/// 成对量词可由 Z3 直接实例化 `(i = k, j = mid)` 一步证出，而相邻项写法还需额外手写数学归纳引理！
pub open spec fn is_sorted_u64(s: Seq<u64>) -> bool {
    // BUG: 当前恒返回 true，请改为对任意 0 <= i < j < s.len() 约束 s[i] <= s[j]
    forall|i: int, j: int| 0 <= i < j < s.len() ==> s[i] <= s[j]
}

/// A2: 修复二分查找的机器字溢出缺陷，并补全无界 `while` 循环不变量（`invariant`）与终止度量（`decreases`）。
///
/// 与阶段 7（MoonBit 默认前奏）的关键差异：
/// Verus 在 `exec` 代码中默认采用**严格机器整数语义**——`(lo + hi) / 2` 会立即因 `usize` 加法潜在溢出被拒签！
///
/// 修复提示：
/// 1. 将中点计算改为零溢出的 `lo + (hi - lo) / 2`；
/// 2. 在 `invariant` 块中同时维护四项事实（注意 Verus 循环体不会自动继承函数 `requires`，需显式带入）：
///    - 游标范围：`0 <= lo <= hi <= v@.len()`；
///    - 切片有序前提：`is_sorted_u64(v@)`；
///    - 左半已排除区间：`forall|k: int| 0 <= k < lo ==> v@[k] < key`；
///    - 右半已排除区间：`forall|k: int| hi <= k < v@.len() ==> key < v@[k]`；
/// 3. 补全每次迭代严格缩小的良基终止度量 `decreases hi - lo`。
pub fn binary_search_u64(v: &[u64], key: u64) -> (res: Option<usize>)
    requires  // 这里是假设，这是调用方义务 / 实现方假设，是前提，是进入函数体时，Verus 直接把 is_sorted_u64(v@) 当作已知公理。
        is_sorted_u64(v@),
    ensures  // 要证明的 全部都要成立的结论（在前提的前提下）
        match res {
            Some(idx) => idx < v@.len() && v@[idx as int] == key,
            None => forall|k: int| 0 <= k < v@.len() ==> v@[k] != key,
        },
{
    let mut lo: usize = 0;
    let mut hi: usize = v.len();
    while lo < hi
        invariant  // 循环的归纳前提 + 单步结论 -=>- 入口成立 单步保持 出口充分
            // BUG: 循环不变量过弱（缺上界、有序前提及左右已排除区间量词），且下方终止度量与中点计算有误
            // 0 <= lo <= hi,
            0 <= lo <= hi <= v@.len(),
            is_sorted_u64(v@),
            forall|k: int| 0 <= k < lo ==> v@[k] < key,
            forall|k: int| hi <= k < v@.len() ==> key < v@[k],
            // 上面这四条在**入口时**是要证明需要成立的结论
            // 在单步保持的时候这四个是假设，加上while后的条件守卫lo<hi，要证明这四条仍然成立 - 即在执行循环体后证明这四条仍然成立，仍然是结论
            // 出口充分（Exit）：这四条是假设（条件），加上退出条件 ¬(lo < hi)，要证 ensures（结论）
            // 所以 invariant 不是单纯的“条件”或“结论”，它在三条公式里角色切换：入口时是要证的，单步和出口时是假设。
        decreases hi - lo,  // 终止性条件
    {
        // let mid = (lo + hi) / 2;
        let mid = lo + (hi - lo) / 2;
        if v[mid] < key {
            lo = mid + 1;
        } else if v[mid] > key {
            hi = mid;
        } else {
            return Some(mid);
        }
    }
    None

    // ===== HB 01 BEGIN =====
    // HB Hint（缓存切片长度 `n = v.len()` + 命中优先三路分支写法；注意循环体内的每条 Rust 赋值语句 `lo = mid + 1` / `hi = mid`
    // 都会被转译进 AIR 的单步转移方程，与上方四条 `invariant` 及 `is_sorted_u64` 的 `(i = k, j = mid)` 跨距实例化咬合求解）：
    // let n = v.len();
    // let mut lo: usize = 0;
    // let mut hi: usize = n;
    // while lo < hi
    //     invariant
    //         n == v@.len(),
    //         0 <= lo <= hi <= n,
    //         is_sorted_u64(v@),
    //         forall|k: int| 0 <= k < lo ==> v@[k] < key,
    //         forall|k: int| hi <= k < n ==> key < v@[k],
    //     decreases hi - lo,
    // {
    //     let mid = lo + (hi - lo) / 2;
    //     let cur = v[mid];
    //     if cur == key {
    //         return Some(mid);
    //     } else if cur < key {
    //         lo = mid + 1;
    //     } else {
    //         hi = mid;
    //     }
    // }
    // None
    // ===== HB 01 END =====
}

} // verus!
