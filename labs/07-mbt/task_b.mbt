// 任务 B：用循环不变量（proof_invariant）对任意无界步数 n 与任意长度数组完成归纳证明。
// 本文件需完成：sum_page_strides（B1）、count_zero_slots（B2）。

/// B1: 补全无界累加循环的 proof_invariant，证明对任意 n >= 0 返回值恒等于闭式 tri_pages(n)。
///
/// 为什么只写 `0 <= i` 会被 Why3 拒签？
/// 演绎验证器不会展开循环，而是把任意循环切为三道独立验证条件（VC）：
/// 1. 归纳基（Init）：初值 `i = 0, acc = 0` 进入循环时，不变量成立；
/// 2. 归纳步（Preservation）：假设某拍不变量与 `i < n` 成立，执行一步更新后不变量依然成立；
/// 3. 退出蕴含（Postcondition）：当 `!(i < n)` 退出循环时，**仅靠“不变量 + !(i < n)”**就能推出 `proof_ensure`！
///
/// 若缺少 `i <= n`，退出时只知 `i >= n` 而推不出 `i == n`；
/// 若缺少 `acc == tri_pages(i)`，退出时完全不知道 `acc` 与 `i` 的数值关系。
pub fn sum_page_strides(n : Int) -> Int
where {
  proof_require: 0 <= n,
  proof_ensure: res => res == tri_pages(n),
} {
  for i = 0, acc = 0; i < n; i = i + 1, acc = acc + i + 1 {
    ()
  } nobreak {
    acc
  } where {
    // BUG: 当前循环不变量过弱，请补全 i 的上界约束以及 acc 与 tri_pages(i) 的归纳等式
    // proof_invariant: 0 <= i,
    proof_invariant: 0 <= i && i <= n,
    proof_invariant: acc == tri_pages(i),
    proof_reasoning: "track i in [0, n] and acc == tri_pages(i)",
  }

  // ===== HB 01 BEGIN =====
  // HB Hint（消去整除算子的纯多项式不变量 `2 * acc == i * (i + 1)`——在复杂 SMT 证明中把除法移项成乘法可显著降低 Z3 非线性求解开销；
  // 另注：当前 moonc-prove 仅对严格递增的 `i < bound` 自动合成 `variant { bound - i }`，写倒数循环 `rem > 0` 或 `step <= n` 无法触发自动终止度量）：
  // for i = 0, acc = 0; i < n; i = i + 1, acc = acc + i + 1 {
  //   ()
  // } nobreak {
  //   acc
  // } where {
  //   proof_invariant: 0 <= i && i <= n,
  //   proof_invariant: 2 * acc == i * (i + 1),
  //   proof_reasoning: "division-free polynomial invariant 2 * acc == i * (i + 1)",
  // }
  // ===== HB 01 END =====
}

/// B2: 补全数组前缀零槽位统计循环的 proof_invariant，同时证通数组访问不越界与返回值范围契约。
///
/// 验证器在循环更新式求值 `buf[i]` 时会检查 `0 <= i < buf.length()`；
/// 在循环结束返回 `zeros` 时会检查 `0 <= zeros && zeros <= limit`。
/// 请补全关于下标 `i` 与计数器 `zeros` 的循环不变量（可写多条 `proof_invariant:` 或用 `&&` 连接）。
pub fn count_zero_slots(buf : FixedArray[Int], limit : Int) -> Int
where {
  proof_require: 0 <= limit && limit <= buf.length(),
  proof_ensure: res => 0 <= res && res <= limit,
} {
  for i = 0, zeros = 0
      i < limit
      i = i + 1, zeros = (if buf[i] == 0 { zeros + 1 } else { zeros }) {
    ()
  } nobreak {
    zeros
  } where {
    // BUG: 仅约束了 0 <= i，缺少 i <= limit 以及 zeros 与当前已扫步数 i 的范围关系（0 <= zeros <= i）
    // proof_invariant: 0 <= i,
    proof_invariant: 0 <= i && i <= limit,
    proof_invariant: 0 <= zeros && zeros <= i,
    proof_reasoning: "bound i within [0, limit] and zeros within [0, i]",
  }

  // ===== HB 01 BEGIN =====
  // HB Hint（MoonBit 函数式 `for` 循环体内显式 `continue` 状态传递写法——当步进分支较长时比塞在循环头部更清晰，WhyML 降级生成的 VC 完全一致）：
  // for i = 0, zeros = 0; i < limit; {
  //   let hit = if buf[i] == 0 { 1 } else { 0 }
  //   continue i + 1, zeros + hit
  // } nobreak {
  //   zeros
  // } where {
  //   proof_invariant: 0 <= i && i <= limit,
  //   proof_invariant: 0 <= zeros && zeros <= i,
  //   proof_reasoning: "explicit continue step preserves bounds",
  // }
  // ===== HB 01 END =====
}
