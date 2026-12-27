import Specs
import TaskB

/-!
任务 C：栈机指令生成、加强归纳帧引理与优化编译器端到端正确性定理。
本文件需完成：`compile`（C1）、`compile_exec_append` 与 `compileOpt_sound`（C2），确保全文件零 `sorry`！
-/

namespace FvLab

/-- C1: 修复抽象语法树到后缀栈机指令流的代码生成器缺陷。
    目标指令约定（详见 `Specs.lean`）：
    - `.lit n`     => `[.pushLit n]`
    - `.var x`     => `[.loadVar x]`
    - `.add e1 e2` => `compile e1 ++ compile e2 ++ [.addTop]`
    - `.mul e1 e2` => `compile e1 ++ compile e2 ++ [.mulTop]` -/
def compile : Expr → List Instr
  | .lit n => [.pushLit n]
  | .var x => [.loadVar x]
  | .add e1 e2 => compile e1 ++ compile e2 ++ [.addTop]
  -- BUG: 乘法节点后端误发射了加法指令 `.addTop`！一旦进入 C2 证明，类型检查器会当场拒绝该错误后端
  | .mul e1 e2 => compile e1 ++ compile e2 ++ [.addTop]

/-- 串联中端常量折叠优化遍与后端指令生成的完整优化编译器。 -/
def compileOpt (e : Expr) : List Instr :=
  compile (constFold e)

/-- C2（第一部分）：证明任意后续指令流 `rest` 与任意初始操作数栈 `stk` 上的通用栈帧保持引理！
    为什么不能直接对空栈 `[]` 归纳？
    因为在证明 `compile (.add e1 e2)` 时，跑完左子树 `compile e1` 后栈变成了 `eval env e1 :: stk`（非空！），
    且后面还跟着 `compile e2 ++ [.addTop] ++ rest`。只有把 `rest` 与 `stk` 全称量化进归纳命题（`generalizing rest stk`），
    子树的归纳假设 `ih1`、`ih2` 才能无缝首尾咬合！
    提示：
    `induction e generalizing rest stk with`
    - `| lit n => rfl` 与 `| var x => rfl`
    - `| add e1 e2 ih1 ih2 =>`（与 `mul` 同理）：
      先 `simp only [compile, eval, List.append_assoc]` 拉平列表拼接括号，
      再依次 `rw [ih1, ih2]` 推过左右子树指令流，最后 `rfl` 一步执行栈顶运算指令收尾！ -/
theorem compile_exec_append (env : Nat → Nat) (e : Expr) (rest : List Instr) (stk : List Nat) :
    execProg env (compile e ++ rest) stk = execProg env rest (eval env e :: stk) := by
  -- FVLAB_TODO_C2_STEP: 请先修好上方 C1 的 compile，再删掉此处 sorry 完成归纳证明
  sorry

/-- C2（第二部分）：组合 `compile_exec_append` 与 `TaskB.constFold_sound`，证毕端到端优化编译器定理！
    提示：
    `have h := compile_exec_append env (constFold e) [] []`
    `simp only [List.append_nil, execProg] at h`
    `rw [compileOpt, h, constFold_sound]` -/
theorem compileOpt_sound (env : Nat → Nat) (e : Expr) :
    execProg env (compileOpt e) [] = some [eval env e] := by
  -- FVLAB_TODO_C2_E2E: 删掉此处 sorry，组合优化遍定理与后端降级定理完成端到端闭环
  sorry

end FvLab
