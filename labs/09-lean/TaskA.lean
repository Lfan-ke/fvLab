import Specs

/-!
任务 A：依赖类型长度索引向量 `Vec α n` 与 Curry-Howard 结构归纳。
-/

namespace FvLab

/-- A1: 零越界依赖下标读取函数 `vecGet : Vec α n → Fin n → α`。
    HB Hint（依赖模式匹配与编译期越界擦除机制）：
    - `Vec α n` 将长度 `n` 编码进类型索引，`Fin n` 为依赖对 `{ val : Nat, isLt : val < n }`（记作 `⟨val, isLt⟩`），
      其中 `val` 属于计算宇宙 `Type`，不等式凭证 `isLt` 属于命题宇宙 `Prop`（代码生成期自动擦除，运行时占零字节）。
    - `| .nil, idx`：`.nil : Vec α 0` 将类型索引合一为 `n = 0`，`idx` 收窄为空类型 `Fin 0`，由 `nomatch idx` 静态消去该分支。
    - `| .cons x _, ⟨0, _⟩`：非空向量首槽直接投影返回 `x`。
    - `| .cons _ xs, ⟨k + 1, h⟩`：由 `Nat.lt_of_succ_lt_succ h` 从 `k + 1 < m + 1` 导出子向量下标凭证 `k < m`，沿结构子项 `xs` 良基递归。 -/
def vecGet : Vec α n → Fin n → α
  | .nil, idx => nomatch idx
  | .cons x _, ⟨0, _⟩ => x
  | .cons _ xs, ⟨k + 1, h⟩ => vecGet xs ⟨k, Nat.lt_of_succ_lt_succ h⟩

/- ===== HB 01 BEGIN =====
-- HB Hint（显式消去矛盾命题 `Nat.not_lt_zero` 的等价写法）：
def vecGetExplicit : Vec α n → Fin n → α
  | .nil, ⟨_, h⟩ => absurd h (Nat.not_lt_zero _)
  | .cons x _, ⟨0, _⟩ => x
  | .cons _ xs, ⟨k + 1, h⟩ => vecGetExplicit xs ⟨k, Nat.lt_of_succ_lt_succ h⟩
===== HB 01 END ===== -/

/-- A2: 对任意无界长度 `n` 的依赖向量证明恒等映射定理 `vecMap (fun x => x) v = v`。
    HB Hint（结构归纳）：
    - `nil` 分支两侧按 `vecMap` 定义直等（`rfl`）；
    - `cons x xs ih` 分支展开一层 `vecMap` 后代入尾部归纳假设 `ih` 归约闭合。 -/
theorem vecMap_id (v : Vec α n) : vecMap (fun x => x) v = v := by
  induction v with
  | nil => rfl
  | cons x xs ih => simp [vecMap, ih]

/- ===== HB 02 BEGIN =====
-- HB Hint（不经 `by` 策略宏、直接构造底层 Curry-Howard 递归证明项的等价形式）：
theorem vecMap_id_term : (v : Vec α n) → vecMap (fun x => x) v = v
  | .nil => rfl
  | .cons x xs => congrArg (Vec.cons x) (vecMap_id_term xs)
===== HB 02 END ===== -/

end FvLab
