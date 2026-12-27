import Specs

/-!
任务 A：依赖类型长度索引向量 `Vec α n` 与 Curry-Howard 结构归纳入门。
本文件需完成：`vecGet`（A1）、`vecMap_id`（A2），确保全文件零 `sorry`！
-/

namespace FvLab

/-- A1: 实现零越界依赖下标读取函数 `vecGet : Vec α n → Fin n → α`。
    提示：
    1. 返回类型是纯 `α`（既无 `Option` 也无 `panic`），因为 `idx : Fin n` 已携带编译期证明 `idx.isLt : idx.val < n`；
    2. 当向量为 `.nil`（即 `n = 0`）时，`idx : Fin 0` 无合法构造子，直接写 `nomatch idx` 静态擦除空分支；
    3. 当向量为 `.cons x xs`（即长度为 `n + 1`）时，匹配 `idx`：
       - `⟨0, _⟩` 返回头部元素 `x`；
       - `⟨k + 1, h⟩` 递归调用 `vecGet xs ⟨k, Nat.lt_of_succ_lt_succ h⟩`。 -/
def vecGet : Vec α n → Fin n → α :=
  -- FVLAB_TODO_A1: 请删掉 sorry，按上方提示实现依赖类型安全索引
  sorry

/-- A2: 用结构归纳法（`induction v with`）证明对任意无界长度 `n` 的向量，恒等映射不改变原向量。
    提示：对照 `Example.lean` 中的 `example0_vecMap_comp`，分 `| nil =>` 与 `| cons x xs ih =>` 两支完成。 -/
theorem vecMap_id (v : Vec α n) : vecMap (fun x => x) v = v := by
  -- FVLAB_TODO_A2: 请删掉 sorry，使用 induction v 搭配 rfl 与 simp [vecMap, ih] 完成证明
  sorry

end FvLab
