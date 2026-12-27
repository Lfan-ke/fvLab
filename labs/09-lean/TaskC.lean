import Specs
import TaskB

/-!
任务 C：栈机指令生成、加强归纳栈帧引理与优化编译器端到端正确性定理。
-/

namespace FvLab

/-- C1: 源表达式语法树至后缀栈机指令序列的降级生成器。
    HB Hint（栈顶操作数次序）：
    先发射左子树 `compile e1` 压入 `v1`，再发射右子树 `compile e2` 压入 `v2`，此时操作数栈由顶向下为 `v2 :: v1 :: stk`，
    与 `Specs.execInstr` 中 `b :: a :: rest => (a op b) :: rest` 的出栈规约严格咬合。 -/
def compile : Expr → List Instr
  | .lit n => [.pushLit n]
  | .var x => [.loadVar x]
  | .add e1 e2 => compile e1 ++ compile e2 ++ [.addTop]
  | .mul e1 e2 => compile e1 ++ compile e2 ++ [.mulTop]

/-- 串联中端常量折叠与后端指令发射的完整编译管线。 -/
def compileOpt (e : Expr) : List Instr :=
  compile (constFold e)

/-- C2（第一部分）：任意后续指令流 `rest` 与任意调用方栈帧 `stk` 上的通用栈帧组合引理。
    HB Hint（归纳假设泛化与天然栈帧条件）：
    通过 `generalizing rest stk` 将后续指令流与底层栈帧全称量化进归纳假设，单条等式同时确立三项保证：
    1. 零栈下溢（不会踏入 `none` 故障分支）；
    2. 栈帧隔离（调用前底层栈 `stk` 原封不动保留在栈底）；
    3. 语义等价（执行 `compile e` 的净效应等价于将 `eval env e` 压栈后继续执行 `rest`）。 -/
theorem compile_exec_append (env : Nat → Nat) (e : Expr) (rest : List Instr) (stk : List Nat) :
    execProg env (compile e ++ rest) stk = execProg env rest (eval env e :: stk) := by
  induction e generalizing rest stk with
  | lit _ =>
      -- 单条 .pushLit n 压栈后继续执行 rest，与右侧定义直等
      rfl
  | var _ =>
      -- 单条 .loadVar x 压入 env x 后继续执行 rest，与右侧定义直等
      rfl
  | add e1 e2 ih1 ih2 =>
      -- 第 1 步：展开 compile 与 eval，用列表结合律重排为 compile e1 ++ (compile e2 ++ ([.addTop] ++ rest))
      simp only [compile, eval, List.append_assoc]
      -- 第 2 步：依次套用左、右子树泛化归纳假设，栈顶状态演进为 eval env e2 :: eval env e1 :: stk
      rw [ih1, ih2]
      -- 第 3 步：首条指令 .addTop 弹出顶上两项相加回压，两侧定义直等
      rfl
  | mul e1 e2 ih1 ih2 =>
      simp only [compile, eval, List.append_assoc]
      rw [ih1, ih2]
      rfl

/- ===== HB 01 BEGIN =====
-- HB Hint（实例化 `rest = []` 导出的独立单树封闭执行引理，对应模块化指令块规约）：
theorem compile_single_frame (env : Nat → Nat) (e : Expr) (stk : List Nat) :
    execProg env (compile e) stk = some (eval env e :: stk) := by
  have h := compile_exec_append env e [] stk
  simpa only [List.append_nil, execProg] using h
===== HB 01 END ===== -/

/-- C2（第二部分）：优化编译器端到端语义保持主定理。
    HB Hint（多遍编译器的纵向定理合成）：
    以 `compile_exec_append` 连接目标栈机操作语义与中端语法树，再以 `constFold_sound` 连接中端优化树与源语言指称语义，
    各遍证明纵向传递合成端到端语义等价。 -/
theorem compileOpt_sound (env : Nat → Nat) (e : Expr) :
    execProg env (compileOpt e) [] = some [eval env e] := by
  have h := compile_exec_append env (constFold e) [] []
  simp only [List.append_nil, execProg] at h
  rw [compileOpt, h, constFold_sound]

end FvLab
