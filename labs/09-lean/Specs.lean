/-!
只读公共规格与目标机语义定义（请勿修改本文件）：
1. 依赖长度索引向量 `Vec α n` 与 `vecMap`；
2. 源语言算术表达式语法树 `Expr` 与求值金标 `eval`；
3. 目标栈式虚拟机指令集 `Instr` 与带栈下溢检测的操作语义 `execInstr` / `execProg`。
-/

namespace FvLab

/-- 长度 `n : Nat` 直接编码在类型中的依赖索引向量。 -/
inductive Vec (α : Type u) : Nat → Type u where
  | nil : Vec α 0
  | cons : α → Vec α n → Vec α (n + 1)
  deriving Repr, DecidableEq

/-- 在类型签名中静态保持向量长度 `n` 不变的映射函数。 -/
def vecMap (f : α → β) : Vec α n → Vec β n
  | .nil => .nil
  | .cons x xs => .cons (f x) (vecMap f xs)

/-- 迷你算术表达式抽象语法树（源语言）。 -/
inductive Expr : Type where
  | lit (n : Nat) : Expr
  | var (x : Nat) : Expr
  | add (e1 e2 : Expr) : Expr
  | mul (e1 e2 : Expr) : Expr
  deriving Repr, DecidableEq

/-- 源语言指称语义（唯一正确性金标）：在变量环境 `env` 下求值表达式。 -/
def eval (env : Nat → Nat) : Expr → Nat
  | .lit n => n
  | .var x => env x
  | .add e1 e2 => eval env e1 + eval env e2
  | .mul e1 e2 => eval env e1 * eval env e2

/-- 目标栈式虚拟机指令集（后缀逆波兰机器码）。 -/
inductive Instr : Type where
  | pushLit (n : Nat) : Instr
  | loadVar (x : Nat) : Instr
  | addTop : Instr
  | mulTop : Instr
  deriving Repr, DecidableEq

/-- 单条目标指令操作语义：栈元素不足 2 个时返回 `none`（栈下溢异常）。
    注意压栈顺序：先压左子树 `a` 再压右子树 `b`，因此栈顶第一个元素是 `b`，第二个是 `a`。 -/
def execInstr (env : Nat → Nat) : Instr → List Nat → Option (List Nat)
  | .pushLit n, stk => some (n :: stk)
  | .loadVar x, stk => some (env x :: stk)
  | .addTop, b :: a :: rest => some ((a + b) :: rest)
  | .mulTop, b :: a :: rest => some ((a * b) :: rest)
  | _, _ => none

/-- 指令序列小步传递闭包执行语义。 -/
def execProg (env : Nat → Nat) : List Instr → List Nat → Option (List Nat)
  | [], stk => some stk
  | i :: is, stk =>
      match execInstr env i stk with
      | some stk' => execProg env is stk'
      | none => none

/-- 基础组合性质：在栈机上先后执行两段拼接指令流 `p1 ++ p2`，等价于先跑完 `p1` 再接着跑 `p2`。 -/
theorem execProg_append (env : Nat → Nat) (p1 p2 : List Instr) (stk : List Nat) :
    execProg env (p1 ++ p2) stk =
      match execProg env p1 stk with
      | some stk' => execProg env p2 stk'
      | none => none := by
  induction p1 generalizing stk with
  | nil => rfl
  | cons i is ih =>
      simp only [List.cons_append, execProg]
      cases execInstr env i stk with
      | none => rfl
      | some stk' => exact ih stk'

end FvLab
