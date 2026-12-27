import Specs

/-!
任务 B：迷你算术表达式常量折叠优化器（Constant Folding）及其求值语义保持定理。
本文件需完成：`constFold`（B1）、`constFold_sound`（B2），确保全文件零 `sorry`！
-/

namespace FvLab

/-- B1: 修复常量折叠优化器中的误编译缺陷，并补齐乘法代数化简规则。
    预期优化规则（递归折叠左右子树得到 `e1' = constFold e1`、`e2' = constFold e2` 后）：
    1. 加法 `.add e1 e2`：
       - `.lit a, .lit b` => `.lit (a + b)`
       - `.lit 0, rhs`    => `rhs`
       - `lhs, .lit 0`    => `lhs`   （注意：下方初始代码误写成了 `.lit 0`，把 `x + 0` 错编成了 `0`！）
       - `lhs, rhs`       => `.add lhs rhs`
    2. 乘法 `.mul e1 e2`：
       - `.lit a, .lit b` => `.lit (a * b)`
       - `.lit 0, _`      => `.lit 0`
       - `_, .lit 0`      => `.lit 0`
       - `.lit 1, rhs`    => `rhs`
       - `lhs, .lit 1`    => `lhs`
       - `lhs, rhs`       => `.mul lhs rhs` -/
def constFold : Expr → Expr
  | .lit n => .lit n
  | .var x => .var x
  | .add e1 e2 =>
      match constFold e1, constFold e2 with
      | .lit a, .lit b => .lit (a + b)
      | .lit 0, rhs => rhs
      -- BUG: 误把乘零归零规则抄到了加法分支，导致 `x + 0` 被错误编译为 `0`！
      | _lhs, .lit 0 => .lit 0
      | lhs, rhs => .add lhs rhs
  | .mul e1 e2 =>
      match constFold e1, constFold e2 with
      | .lit a, .lit b => .lit (a * b)
      -- BUG: 乘法尚缺 `* 0` 归零与 `* 1` 消去单位元规则（补齐后须同步在下方 B2 证死每条规则语义等价）
      | lhs, rhs => .mul lhs rhs

/-- B2: 证明常量折叠优化器在任意变量环境 `env` 与任意语法树 `e` 上严格保持源语言求值语义！
    提示：
    1. 对语法树归纳：`induction e with`；`.lit` 与 `.var` 两支直接 `rfl`；
    2. 在 `| add e1 e2 ih1 ih2 =>` 与 `| mul e1 e2 ih1 ih2 =>` 分支中：
       先 `simp only [constFold, eval, ← ih1, ← ih2]` 展开一层定义并用归纳假设消去原树，
       再 `clear ih1 ih2` 清掉已用完的归纳等式（防止 `simp_all` 反向回代 `0 = eval env e1`），
       最后 `split <;> simp_all [eval]` 一键拆穿并归约全部匹配分支！ -/
theorem constFold_sound (env : Nat → Nat) (e : Expr) :
    eval env (constFold e) = eval env e := by
  -- FVLAB_TODO_B2: 请先修复上方 B1 的 constFold，再删掉此处 sorry 完成结构归纳证明
  sorry

end FvLab
