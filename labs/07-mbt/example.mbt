// 只读参考示例（业务源码与契约层）：演示函数前后置契约、递归终止度量与循环不变量。
// 可在 labs/07-mbt 下运行 `moon check`、`moon test`，或通过 `python fvlab.py check 07-mbt` 查看生成的 .mlw 验证条件。

/// 示例 1：函数前后置条件（proof_require / proof_ensure）直接引用 example.mbtp 中的逻辑定义。
pub fn example_0_clamp_contract(x : Int, lo : Int, hi : Int) -> Int
where {
  proof_require: lo <= hi,
  proof_ensure: res =>
    in_closed_range(res, lo, hi) && res == clamp_spec(x, lo, hi),
} {
  if x < lo {
    lo
  } else if x > hi {
    hi
  } else {
    x
  }
}

/// 示例 2：递归终止性度量（proof_decrease）证死递归必然在有限步内触底停机。
pub fn example_0_countdown_rec(n : Int) -> Int
where {
  proof_require: 0 <= n,
  proof_decrease: n,
  proof_ensure: res => res == 0,
} {
  if n == 0 {
    0
  } else {
    example_0_countdown_rec(n - 1)
  }
}

/// 示例 3：无界循环归纳不变量（proof_invariant）替代有界展开，一次证穿任意步数 0..n。
pub fn example_0_even_steps(n : Int) -> Int
where {
  proof_require: 0 <= n,
  proof_ensure: res => res == 2 * n,
} {
  for i = 0, acc = 0; i < n; i = i + 1, acc = acc + 2 {
    ()
  } nobreak {
    acc
  } where {
    proof_invariant: 0 <= i && i <= n,
    proof_invariant: acc == 2 * i,
    proof_reasoning: "acc advances by 2 per iteration across [0, n]",
  }
}
