# 依赖类型与语义保持编译器导读

本册是进入阶段 9 实战前的零基础导读，依次梳理从 SMT 黑盒反证迈向构造性类型论的动因、**Curry-Howard 同构**的核心直觉、`Lean 4` 极简依赖类型与策略（Tactic）证明语法，以及如何亲手证明“一个带常量折叠优化的编译器绝不改变源程序的求值语义”。

## 历史演进与生态坐标

### 为什么有了自动求解器还需要交互式定理证明

在前 8 个阶段里，无论是裸写 `Z3`、有界展开 `Kani`，还是演绎契约 `MoonBit` 与 `Verus`，核心推理全部外包给了**自动 SMT 求解器**。SMT 在位向量、线性算术与单层函数契约上快如闪电，但当我们追问整套课程的终极问题——**“凭什么相信编译器把高级源码优化成机器码的过程没有改坏语义？”**时，纯自动 SMT 撞上了两堵硬墙：

1. **证明在编译前被擦除**：`MoonBit` 与 `Verus` 的证明都停留在源码/中间层，一旦交给未验证的 `moonc` 或 `rustc` + `LLVM` O3 后端做常量传播、死代码消除、指令重排与寄存器分配，任何一处后端优化失误都会静默击穿上游已经证完的全部契约。
2. **深层归纳与高阶结构超出自动可判定域**：编译器每一遍优化都是对任意深度抽象语法树（AST）或控制流图的递归变换；要证“对宇宙间任意语法树，优化后执行结果与原树严格相等”，必须对树结构与指令序列做**嵌套结构归纳**，自动 SMT 极易陷入量词实例化超时（`unknown`）。

### 从经典定理证明器到工程与数学合一

交互式定理证明器（Interactive Theorem Prover，ITP）把控制权交回人类与极小类型检查内核手中：

- **先驱谱系**：1989 年法国 Inria 推出基于归纳构造演算的 `Coq`（现更名为 `Rocq`），Xavier Leroy 团队正是用它写出了人类历史上第一个经过完整数学证明的 C 编译器 **`CompCert`**——在 CSmith 随机编译器模糊测试轰炸了 GCC 与 LLVM 数百个错误编译缺陷时，`CompCert` 已验证中后端保持**零误编译记录**；操作系统领域的微内核标杆 **`seL4`** 则用 `Isabelle/HOL` 完成了从抽象规约到 C 实现再到二进制的精化证明。
- **`Lean 4` 的崛起**：由 `Z3` 共同作者 Leonardo de Moura 发起设计（[leanprover/lean4](https://github.com/leanprover/lean4)）。与早期只做证明、运行极慢的证明助手不同，`Lean 4` 同时是一门**自身完全自举、可编译为高效原生 C/机器码的函数式系统编程语言**，拥有极小的可信类型检查内核、强大的宏扩展与工程化包管理 `Lake`，已成为当代形式化数学、指令集语义建模以及编译器验证（含连接 `Verus` `SST → AIR` 翻译正确性证明）的首选语言。

### 编译期类型即证明的同构法则

支撑 `Lean 4`（以及下一阶段 `Rattle` 内置的立方类型论证明核 `AnTT`）的理论基石是 **Curry-Howard 同构**（Propositions as Types，命题即类型；Proofs as Programs，证明即程序）：

| 逻辑证明世界 | 依赖类型编程世界 | 内核检验动作 |
| :--: | :--: | :--: |
| 数学命题 $P$ | 一个类型 `P : Prop` | 检查类型是否合法良构 |
| 命题 $P$ 的一份严密证明 | 该类型的一个具体值（项）`h : P` | **运行类型检查器核验 `h` 的类型是否确实为 `P`** |
| 蕴含命题 $P \implies Q$ | 函数类型 `P → Q` | 给定 `P` 的证明能否构造出 `Q` 的证明 |
| 全称命题 $\forall (x : A),\; P(x)$ | **依赖函数类型** `(x : A) → P x` | 返回类型 `P x` 直接依赖输入实参的**值** `x` |
| 假命题 `False`（矛盾） | 无任何构造子的空类型 `Empty` | 若某分支入参类型为空，编译期直接证死该分支不可达 |

读懂这张表就明白了一件震撼的事：**在 `Lean 4` 里，“证明定理”和“写一个能通过编译类型检查的函数”在底层是完完全全同一件事！** 只要没有使用作弊占位符 `sorry`，代码编译通过的那一秒，极小类型核就已经在数学上百分百验讫了你的证明，全程不需要跑任何一次测试用例。

## 核心推理模型

### 值进入类型的依赖索引向量

在普通静态类型语言（Rust / Java / MoonBit）中，类型参数只能是另一个类型（如 `Vec<u64>`），数组长度 `len` 只是运行时内存里的一个整数——因此每次 `v[i]` 都必须在运行时插入 `if i >= v.len() { panic!() }` 分支。

在支持**依赖类型**（Dependent Types）的 `Lean 4` 中，**普通数据值（如自然数 `n : Nat`）可以直接写进类型签名里**，构造出长度索引向量 `Vec α n`：

- 空向量 `Vec.nil` 的类型精确为 `Vec α 0`；
- 往 `Vec α n` 头部拼一个元素 `Vec.cons x xs`，类型自动推进为 `Vec α (n + 1)`；
- 配合有界自然数类型 `Fin n`（携带数值 `val : Nat` 与编译期小于证明 `isLt : val < n` 的依赖对 `⟨val, isLt⟩`），下标读取函数的签名直接写成：
  ```lean
  def vecGet : Vec α n → Fin n → α
  ```
  返回值既不是 `Option α`，也不会在运行时 `panic`！当 `n = 0` 时，`Fin 0` 在数学上不存在任何合法实例（因为没有任何自然数满足 `val < 0`），编译器直接允许你写 `nomatch idx` 擦除整个空分支——**越界在语法和类型层面连被构造出来的资格都没有**。这正是阶段 10 `Rattle` 能安全消除 `Vec::at` 机器码边界检查指令的源头思想。

### 语义保持编译器的证明骨架

怎样在数学上证明“编译器没有把你的程序编错”？本阶段带你亲手走完一架麻雀虽小、五脏俱全的**两阶段验证编译器**：

1. **源语言指称语义 `eval`**：定义算术表达式语法树 `Expr`（字面量 `.lit n`、变量 `.var x`、加法 `.add e1 e2`、乘法 `.mul e1 e2`）及其在变量环境 `env : Nat → Nat` 下的标准求值函数 `eval env e : Nat`。这是衡量对错的唯一金标。
2. **中端优化遍语义保持**：编写常量折叠优化器 `constFold : Expr → Expr`（在编译期化简 `2 + 3 → 5`、`e + 0 → e`、`e * 1 → e`、`e * 0 → 0`），并证明对**任意环境与任意语法树**恒有：
   $$\text{eval}\;\text{env}\;(\text{constFold}\;e) = \text{eval}\;\text{env}\;e$$
   哪怕你不小心把加零规则手滑写成了乘零规则（`e + 0 → 0`），定理证明在编译期就会立刻卡死拒编！
3. **后端栈机指令降级与加强归纳假设**：目标机是一台带操作数栈 `stk : List Nat` 的栈式虚拟机（指令集含 `pushLit`、`loadVar`、`addTop`、`mulTop`；栈顶元素不够时返回 `none` 表示栈下溢故障）。编译器 `compile : Expr → List Instr` 把树摊平为后缀指令流。
   注意编译器验证中最经典的**归纳假设加强技巧**：如果直接对单棵树归纳证 `execProg env (compile e) [] = some [eval env e]`，归纳到 `compile (.add e1 e2) = compile e1 ++ compile e2 ++ [.addTop]` 时会当场卡死——因为 `compile e2` 启动时栈不再是空栈 `[]`，后面还跟着尾巴指令 `[.addTop]`！
   正确的切口是一步到位证明**任意前置栈 `stk` 与任意后续指令流 `rest` 上的通用帧保持引理**：
   $$\text{execProg}\;\text{env}\;(\text{compile}\;e \mathbin{+\!\!+} \text{rest})\;\text{stk} = \text{execProg}\;\text{env}\;\text{rest}\;(\text{eval}\;\text{env}\;e :: \text{stk})$$
   一旦这条通用引理对 `e` 归纳得证，令 `rest = []`、`stk = []` 并串联 `constFold_sound`，端到端优化编译器定理两行即可收官！

## 基础语法与核心策略速查

### 归纳数据类型与递归函数

`inductive` 定义代数数据类型或依赖索引类型，`def` 通过模式匹配定义全函数（`Lean 4` 默认强制检查所有递归函数必然终止且覆盖全部分支）：

```lean
inductive ToyOp : Type where
  | const (n : Nat) : ToyOp
  | double (inner : ToyOp) : ToyOp

def evalToy : ToyOp → Nat
  | .const n => n
  | .double inner => 2 * evalToy inner
```

列表常用记号：空列表 `[]`，头插 `x :: xs`，单元素列表 `[x]`，列表拼接 `xs ++ ys`（标准库自带结合律定理 `List.append_assoc`）。

### 定理声明与六大高频证明策略

定理使用 `theorem 名称 (参数...) : 待证等式或命题 := by` 开启策略（Tactic）证明块。本阶段只需用到下面 6 个最基础、最直观的内置策略：

| 策略写法 | 作用说明 | 典型使用时机 |
| :--: | :--: | :--: |
| `rfl` | **定义自反相等**：左右两边按函数定义计算化简后一模一样即直接证毕 | 基础分支（如 `.lit n`、`.nil`）两边化简后相同 |
| `simp [f, g]` / `simp_all` | **自动重写化简器**：`simp` 利用给定定义与算术引理归约；`simp_all` 同时自动把上下文里的全部分支等式与归纳假设一并代入化简 | 配合 `split` 一键收尾多分支模式匹配证明 |
| `rw [h]` / `rw [← h]` | **定向等式替换**：用等式 `h : A = B` 把目标里的 `A` 换成 `B`（加左箭头 `←` 则把 `B` 换成 `A`） | 串联两步引理（如先用 `compile_exec_append` 再用 `constFold_sound`） |
| `induction e with` | **结构归纳法**：对树 `e` 或向量 `v` 的每个构造子分情况证明，并自动获得子树的归纳假设 `ih` | 证明任意长度 `Vec` 或任意深度 `Expr` 的无界性质 |
| `cases x` / `split` | **情况拆分**：`cases` 按构造子拆开变量；`split` 自动按目标中 `match` 或 `if` 的每个分支拆成独立子目标 | 证明含多层模式匹配的优化器（如 `constFold`） |
| `nomatch idx` | **空类型消去**：当依赖索引排除了某个分支的一切合法构造子（如 `idx : Fin 0`）时直接宣告该分支不可能发生 | `Vec.nil` 分支处理不可能越界的 `Fin 0` |

### 无剧透完整小例子

下面对上面的玩具语言 `ToyOp` 写一个“连续两次乘零归零”的小优化器，并用 `induction` + `split` + `simp` 完成 100% 严密的语义保持证明：

```lean
def optToy : ToyOp → ToyOp
  | .const n => .const n
  | .double inner =>
      match optToy inner with
      | .const 0 => .const 0
      | inner' => .double inner'

theorem optToy_sound (t : ToyOp) : evalToy (optToy t) = evalToy t := by
  induction t with
  | const n => rfl
  | double inner ih =>
      simp only [optToy]
      split
      · next h_zero =>
          -- 分支 1：optToy inner 折叠成了 .const 0，利用 h_zero 与归纳假设 ih 反推原值必为 0
          rw [← ih, h_zero]
          rfl
      · next inner' _ =>
          -- 分支 2：保留为 .double inner'，展开 evalToy 后代入 ih 即得 2 * evalToy inner
          simp [evalToy, ih]
```

## 常见踩坑清单

- **遗留 `sorry` 占位符**：`sorry` 是 `Lean 4` 供草稿阶段跳过未完证明的万能公理（等同于 `Verus` 的 `admit()`）；验收器会严格扫描编译告警与源码，凡含 `sorry` 或 `axiom` 的解答一律判未通过。
- **`import` 语句后面才能写模块文档 `/-! ... -/`**：`Lean 4` 强制要求所有 `import` 位于文件最顶部（仅普通注释 `--` 可置于其前），模块级文档块 `/-! ... -/` 必须放在 `import` 之后。
- **在 `simp [constFold]` 里把待拆分的 `match` 提前炸碎**：当函数内部有嵌套 `match`（如 `constFold` 先递归折叠左右子树再匹配结果）时，先用 `simp only [constFold, eval, ← ih1, ← ih2]` 只展开一层外壳并用归纳假设消去原树，接着 `clear ih1 ih2` 清掉已用完的假设，最后 `split <;> simp_all [eval]` 代入各分支匹配等式，三行即可干净证毕。
- **搞反栈机二元运算的操作数出栈顺序**：先执行 `compile e1` 把 `v1` 压栈，再执行 `compile e2` 把 `v2` 压到栈顶，此时栈从顶到底依次是 `v2 :: v1 :: stk`！因此出栈运算时第一个弹出的是右操作数 `v2`，第二个弹出的是左操作数 `v1`（本阶段只读 `Specs.lean` 已为你按此约定写好 `execInstr`）。
- **列表拼接结合律括号位置**：`a ++ b ++ c` 在 `Lean 4` 中默认右结合为 `a ++ (b ++ c)`；归纳应用 `compile_exec_append` 时若遇到 `(compile e1 ++ compile e2) ++ rest`，先 `simp only [List.append_assoc]` 拉平为 `compile e1 ++ (compile e2 ++ rest)` 即可顺滑套用归纳假设！

## 进入实验

先在「3 示例」页签阅读 [Example.lean](Example.lean)，再切至「2 题目」查看 [guide.md](guide.md) 依次完成 [TaskA.lean](TaskA.lean)、[TaskB.lean](TaskB.lean) 与 [TaskC.lean](TaskC.lean) 中的 6 道子题。
