import Specs

/-!
任务 B：迷你算术表达式常量折叠优化器（Constant Folding）与求值语义保持定理。
-/

namespace FvLab

/-- B1: 自底向上递归常量折叠优化遍。
    HB Hint（递归树折叠与匹配序）：
    - 先递归化简左右子树 `constFold e1`、`constFold e2` 再做代数重写，使多层常量与代数零元（如 `(2 + 3) * (x * 0)`）能在单遍遍历中折叠到底。
    - 分支按特化程度排列：双字面量常量求值最先匹配，其次为零元湮灭（`* 0`）与单位元消去（`+ 0`、`* 1`），最后原样保留节点。 -/
def constFold : Expr → Expr
  | .lit n => .lit n
  | .var x => .var x
  | .add e1 e2 =>
      match constFold e1, constFold e2 with
      | .lit a, .lit b => .lit (a + b)
      | .lit 0, rhs => rhs
      | lhs, .lit 0 => lhs
      | lhs, rhs => .add lhs rhs
  | .mul e1 e2 =>
      match constFold e1, constFold e2 with
      | .lit a, .lit b => .lit (a * b)
      | .lit 0, _ => .lit 0
      | _, .lit 0 => .lit 0
      | .lit 1, rhs => rhs
      | lhs, .lit 1 => lhs
      | lhs, rhs => .mul lhs rhs

/-- B2: 常量折叠优化遍在全环境与全语法树上的求值语义保持定理。
    HB Hint（优化遍归纳证明结构）：
    - 叶节点 `.lit` 与 `.var` 在折叠前后语法树不变，按定义自反成立（`rfl`）；
    - 二元节点 `.add` 与 `.mul` 先以 `simp only [constFold, eval, ← ih1, ← ih2]` 将右侧原树求值对齐至折叠后子树，
      随即 `clear ih1 ih2` 移除已消费的归纳等式避免反向回代，最后以 `split <;> simp_all [eval]` 沿各匹配分支自动归约闭合。 -/
theorem constFold_sound (env : Nat → Nat) (e : Expr) :
    eval env (constFold e) = eval env e := by
  induction e with
  | lit _ =>
      -- 叶节点字面量：折叠前后均为 .lit n，两侧归约为 n
      rfl
  | var _ =>
      -- 叶节点变量：折叠前后均为 .var x，两侧归约为 env x
      rfl
  | add e1 e2 ih1 ih2 =>
      -- 第 1 步：展开单层 constFold 与右侧 eval，并借归纳假设将右侧对齐为折叠后子树求值
      simp only [constFold, eval, ← ih1, ← ih2]
      -- 第 2 步：移除已消费的归纳等式，防止全上下文化简时将字面量反向回代为原树
      clear ih1 ih2
      -- 第 3 步：按 match 的 4 条代数折叠分支拆分目标，代入算术恒等式批量闭合
      split <;> simp_all [eval]
  | mul e1 e2 ih1 ih2 =>
      simp only [constFold, eval, ← ih1, ← ih2]
      clear ih1 ih2
      split <;> simp_all [eval]

/- ===== HB 01 BEGIN =====
-- HB Hint（CompCert 式算子分层证法——将单层窥孔重写与全树结构归纳解耦为独立引理，便于扩展几十条代数重写规则）：
def foldAddOpt : Expr → Expr → Expr
  | .lit a, .lit b => .lit (a + b)
  | .lit 0, rhs => rhs
  | lhs, .lit 0 => lhs
  | lhs, rhs => .add lhs rhs

theorem foldAddOpt_sound (env : Nat → Nat) (c1 c2 : Expr) :
    eval env (foldAddOpt c1 c2) = eval env c1 + eval env c2 := by
  unfold foldAddOpt
  split <;> simp_all [eval]
===== HB 01 END ===== -/

end FvLab
