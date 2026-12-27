import Specs

/-!
只读参考示例：演示 Lean 4 的依赖索引构造、结构归纳（`induction`）与模式拆分（`split`）证明。
-/

namespace FvLab

/-- 示例 1：从非空依赖向量 `Vec α (n + 1)` 直接安全取出首元素。
    注意：此处甚至不需要写 `| .nil => ...` 分支！
    因为 `.nil` 的类型是 `Vec α 0`，与入参类型 `Vec α (n + 1)` 在编译期即被判定不可能合一。 -/
def example0VecHead : Vec α (n + 1) → α
  | .cons x _ => x

/-- 示例 2：对任意长度依赖向量证明两次函数映射复合定理 `vecMap g (vecMap f v) = vecMap (g ∘ f) v`。 -/
theorem example0_vecMap_comp (f : α → β) (g : β → γ) (v : Vec α n) :
    vecMap g (vecMap f v) = vecMap (fun x => g (f x)) v := by
  induction v with
  | nil =>
      -- 空向量：两边按 `vecMap` 定义直接归约为 `.nil`
      rfl
  | cons x xs ih =>
      -- 非空向量：展开 `vecMap` 定义并代入尾部归纳假设 `ih`
      simp [vecMap, ih]

/-- 示例 3：玩具单步窥孔优化——把形如 `0 + e` 的顶层冗余加零直接消去，并用 `split` + `simp_all` 证明其保持 `eval` 语义。 -/
def example0PeepholeZero : Expr → Expr
  | .add (.lit 0) rhs => rhs
  | other => other

theorem example0PeepholeZero_sound (env : Nat → Nat) (e : Expr) :
    eval env (example0PeepholeZero e) = eval env e := by
  unfold example0PeepholeZero
  split <;> simp_all [eval]

end FvLab
