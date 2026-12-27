# 依赖类型与语义保持编译专题笔记

本篇系统梳理依赖类型系统的计算与证明二象性、核心构造与策略归约机制、极小类型检查核的德布鲁因准则、语义保持编译器从自底向上常量折叠到栈帧泛化归纳的分步推演、与 `Rust` 系统生态的三条互操作路线，以及从教学栈机迈向工业级自验证编译器（`Rattle`）的架构演进蓝图。

## 计算与证明合一的语言底座

### 双重身份与宇宙擦除机制

`Lean 4` 在同一套依值类型演算（Calculus of Inductive Constructions）中统一了**自举函数式编程语言**与**交互式定理证明器**——其编译器与标准库自身即由 `Lean 4` 编写，经 C/LLVM 代码生成管线编译为无解释器开销的原生可执行机器码。底层依靠类型宇宙严格划定运行期计算与编译期证明的分工：

| 宇宙层级 | 典型声明与构造 | 编译期类型检查职责 | 代码生成期去向 |
| :--: | :--: | :--: | :--: |
| 计算宇宙 `Type` | `inductive` 数据结构、`def` 全函数、`#eval` 求值、`lake build` 编译 | 类型一致性与结构化终止性核查（递归参数须沿良基关系严格递减） | 生成真实原生机器指令与紧凑内存布局（含引用计数借用复用优化） |
| 命题宇宙 `Prop` | `theorem` 定理、等式 `a = b`、序关系 `val < n` | 经 **Curry-Howard 同构**将命题视作类型，核验是否构造出属于该类型的合法程序项 | 遵循**证明无关性**（Proof Irrelevance）零字节彻底擦除 |

以有界自然数 `Fin n` 为例，其标准库定义为双字段依赖结构体 `{ val : Nat, isLt : val < n }`（简记为 `⟨val, isLt⟩`）。编译期类型检查器强制要求每个下标携带 `isLt : val < n` 的不等式证明项，从而在类型合一阶段直接判定 `Fin 0` 无任何合法构造子，使空向量读取分支 `Vec α 0 → Fin 0 → α` 可由 `nomatch idx` 静态消去；进入代码生成阶段后，`isLt` 属于 `Prop` 被彻底擦除，`Fin n` 在物理内存中退化为裸整数 `val`，兼得编译期越界不可能与运行期零边界检查分支。

### 核心构造与六类基础证明策略

同一份源码中，计算定义（`inductive` / `def`）可直接通过 `#eval` 在编译期求值或编译进二进制，而定理证明（`theorem ... := by`）则在编译期由策略（Tactic）归约验证：

```lean
-- 代数数据类型与全函数定义：递归参数沿结构严格递减，由内核自动确认必然停机
def fact : Nat → Nat
  | 0 => 1
  | n + 1 => (n + 1) * fact n

#eval fact 5  -- 编译期直接求值输出 120

-- 长度索引依赖向量：将自然数具体值 n 提升为类型参数，使 Vec α 0 与 Vec α (n + 1) 成为不同类型
inductive Vec (α : Type) : Nat → Type where
  | nil  : Vec α 0
  | cons : α → Vec α n → Vec α (n + 1)

-- 类型签名限定输入为非空向量 Vec α (n + 1)，.nil : Vec α 0 因类型索引无法合一而在编译期被排除
def head : Vec α (n + 1) → α
  | .cons x _ => x
```

`by` 块内驱动证明状态演进的六类基础策略各司其职：

| 策略原语 | 适用目标形态 | 证明状态变换语义 |
| :--: | :--: | :--: |
| `rfl` | `lhs = rhs` 且两侧展开定义后语法全同 | 按计算规则（$\beta\delta\iota$-归约）直接闭合等式目标 |
| `simp [f, h]` | 含已知定义 `f` 或等式引理 `h` 的复合表达式 | 定向展开并做条件重写化简（`simp only [...]` 限定白名单防过度展开） |
| `rw [h]` / `rw [← h]` | 目标含子项 `A` 且上下文有 `h : A = B` | 自左向右将 `A` 替换为 `B`（加 `←` 则自右向左将 `B` 替换为 `A`） |
| `induction x with` | 全称量化在归纳类型 `x` 上的命题 | 按构造子拆分子目标，并为递归子结构自动注入归纳假设 `ih` |
| `split` / `cases x` | 目标含 `match` / `if` 分支或和类型 `x` | 按全部分支劈开独立子目标，并将各分支模式匹配等式注入上下文 |
| `nomatch idx` | 上下文中存在无合法构造子的空类型项（如 `idx : Fin 0`） | 由爆炸原理静态消去不可能抵达的死分支 |

### 策略宏与极小类型核的德布鲁因准则

策略块并非由内核直接解释执行的脚本，而是**编译期元编程证明项生成器**。例如用 `induction` 与 `simp` 证完 `n + 0 = n` 后，通过 `#print` 检视底层产物，可见策略引擎实际拼装出的是一棵调用自然数原始递归子 `Nat.recAux`、`Eq.refl` 与 `congrArg` 的纯函数式 $\lambda$ 项，最终仅将该底层证明项移交至约一万行代码的极小类型检查内核验算。

这一分层遵循形式化验证的**德布鲁因准则（De Bruijn Criterion）**：即便外围数十万行启发式自动化策略存在实现缺陷，最多导致生成的 $\lambda$ 证明项无法通过内核类型检查而报错拒编，绝无可能绕过极小内核放行伪定理。相比之下，直接依赖外部 SMT 求解器返回一句无证书的 `unsat`，则必须将整个数十万行 C++ 求解器纳入可信计算基（TCB）。

## 语义保持编译器的分层证明架构

### 从源码契约验证到验证编译器本身

阶段 8 的演绎验证工具（`Verus`、`MoonBit`）验证的对象是**某一份具体的业务源代码**，契约与幽灵证明在移交 `rustc` + `LLVM` 前全部擦除，编译器后端的数十遍优化不在数学证明视野之内。

阶段 9 将验证对象切换为**编译器自身**：把中端优化器 `constFold : Expr → Expr` 与后端指令生成器 `compile : Expr → List Instr` 作为被证明的程序，对全称量化的**任意变量环境 `env` 与任意输入语法树 `e`** 确立求值等价关系。一旦优化规则误将加零折叠为清零（`x + 0 → 0`），或后端在乘法节点误发射加法操作码（`.addTop`），无需构造任何测试用例，定理在编译期类型检查阶段即因目标等式两侧无法合一而当场拒编。

### 自底向上常量折叠与逐行证明推演

仅看顶层节点的单步窥孔匹配无法折叠深层复合表达式（如 `(2 + 3) * (x * 0)`）。[TaskB.lean](../labs/09-lean/TaskB.lean) 中的 `constFold` 采用**自底向上后序递归折叠**：先递归化简左右子树 `constFold e1`、`constFold e2`，再按特化优先级依次匹配双字面量计算、零元湮灭与单位元消去：

```lean
def constFold : Expr → Expr
  | .lit n => .lit n
  | .var x => .var x
  | .add e1 e2 =>
      match constFold e1, constFold e2 with
      | .lit a, .lit b => .lit (a + b)   -- 双常量折叠：编译期直接算出字面量和
      | .lit 0, rhs    => rhs            -- 左加零单位元：0 + rhs → rhs
      | lhs, .lit 0    => lhs            -- 右加零单位元：lhs + 0 → lhs
      | lhs, rhs       => .add lhs rhs   -- 兜底保留已折叠子树
  | .mul e1 e2 =>
      match constFold e1, constFold e2 with
      | .lit a, .lit b => .lit (a * b)   -- 双常量折叠：编译期直接算出字面量积
      | .lit 0, _      => .lit 0         -- 左乘零湮灭：0 * rhs → 0（在无副作用纯表达式语言中严格等价）
      | _, .lit 0      => .lit 0         -- 右乘零湮灭：lhs * 0 → 0
      | .lit 1, rhs    => rhs            -- 左乘一单位元：1 * rhs → rhs
      | lhs, .lit 1    => lhs            -- 右乘一单位元：lhs * 1 → lhs
      | lhs, rhs       => .mul lhs rhs
```

其语义保持定理 `constFold_sound` 证明全环境与全语法树下 `eval env (constFold e) = eval env e`，核心在于二元节点的三拍归约：

```lean
theorem constFold_sound (env : Nat → Nat) (e : Expr) :
    eval env (constFold e) = eval env e := by
  induction e with
  | lit n =>
      -- 待证目标：eval env (constFold (.lit n)) = eval env (.lit n)
      -- 两侧按定义均展开为 n，由自反律直接闭合
      rfl
  | var x =>
      -- 待证目标：eval env (constFold (.var x)) = eval env (.var x)
      -- 两侧按定义均展开为 env x，由自反律直接闭合
      rfl
  | add e1 e2 ih1 ih2 =>
      -- 注入归纳假设：
      --   ih1 : eval env (constFold e1) = eval env e1
      --   ih2 : eval env (constFold e2) = eval env e2
      -- 第 1 拍：展开单层 constFold 与右侧 eval，并借 ← ih1, ← ih2 将等号右侧替换为折叠后子树求值
      --   目标化为：eval env (match constFold e1, constFold e2 with ...)
      --             = eval env (constFold e1) + eval env (constFold e2)
      simp only [constFold, eval, ← ih1, ← ih2]
      -- 第 2 拍：清理已消费的 ih1、ih2，防止后续 simp_all 在 constFold e1 = .lit 0 分支将 0 反向回代为 eval env e1
      clear ih1 ih2
      -- 第 3 拍：split 按 match 的 4 条折叠分支拆开子目标，<;> simp_all [eval] 对每条分支代入形态等式：
      --   分支 1 (.lit a, .lit b) : a + b = a + b
      --   分支 2 (.lit 0, rhs)    : eval env rhs = 0 + eval env rhs
      --   分支 3 (lhs, .lit 0)    : eval env lhs = eval env lhs + 0
      --   分支 4 (lhs, rhs)       : eval env lhs + eval env rhs = eval env lhs + eval env rhs
      split <;> simp_all [eval]
  | mul e1 e2 ih1 ih2 =>
      simp only [constFold, eval, ← ih1, ← ih2]
      clear ih1 ih2
      split <;> simp_all [eval]
```

### 后端栈机降级与泛化栈帧归纳推演

后端代码生成器 `compile` 将树形表达式线性化为后缀栈机指令序列：先执行 `compile e1` 将左值 `v1` 压栈，再执行 `compile e2` 将右值 `v2` 压栈（此时栈由顶向下为 `v2 :: v1 :: stk`），最后发射二元运算指令弹出顶上两项规约回压。

证明后端正确性时，若直接对空栈目标 `execProg env (compile e) [] = some [eval env e]` 做结构归纳，走到 `.add e1 e2` 节点展开 `compile e1 ++ compile e2 ++ [.addTop]` 会立即卡死——因为 `compile e1` 跑完后操作数栈已变为非空的 `[v1]`，且尾部还串接着 `compile e2 ++ [.addTop]`，空栈无尾归纳假设完全无法套用。

[TaskC.lean](../labs/09-lean/TaskC.lean) 通过 `generalizing rest stk` 将**任意后续指令流 `rest` 与任意调用方底层栈帧 `stk`** 全称量化进归纳假设：

```lean
theorem compile_exec_append (env : Nat → Nat) (e : Expr) (rest : List Instr) (stk : List Nat) :
    execProg env (compile e ++ rest) stk = execProg env rest (eval env e :: stk) := by
  induction e generalizing rest stk with
  | lit n =>
      -- 左侧：execProg env ([.pushLit n] ++ rest) stk ≡ execProg env rest (n :: stk)，与右侧定义全同
      rfl
  | var x =>
      -- 左侧：execProg env ([.loadVar x] ++ rest) stk ≡ execProg env rest (env x :: stk)，与右侧定义全同
      rfl
  | add e1 e2 ih1 ih2 =>
      -- 第 1 步：展开 compile 与 eval，借 List.append_assoc 将左侧指令流重排右结合：
      --   execProg env (compile e1 ++ (compile e2 ++ ([.addTop] ++ rest))) stk
      simp only [compile, eval, List.append_assoc]
      -- 第 2 步：套用全称量化的 ih1（令后续指令为 compile e2 ++ ([.addTop] ++ rest)，栈为 stk），
      --   再套用全称量化的 ih2（令后续指令为 [.addTop] ++ rest，栈为 eval env e1 :: stk）：
      --   左侧推进至 execProg env ([.addTop] ++ rest) (eval env e2 :: eval env e1 :: stk)
      rw [ih1, ih2]
      -- 第 3 步：按 execInstr 定义弹出顶上两项相加为 (eval env e1 + eval env e2) :: stk，与右侧直等
      rfl
  | mul e1 e2 ih1 ih2 =>
      simp only [compile, eval, List.append_assoc]
      rw [ih1, ih2]
      rfl
```

该泛化等式单枪匹马锁死了三项机器级契约：**绝不触发栈下溢（`none`）**、**绝不覆写调用方既有栈底 `stk`（天然栈帧条件）**、**精确将 `eval env e` 压至栈顶**。随后在顶层主定理 `compileOpt_sound` 中实例化 `rest = [], stk = []`，串联中端 `constFold_sound` 即可两步完成多遍编译器的纵向合成：

```lean
theorem compileOpt_sound (env : Nat → Nat) (e : Expr) :
    execProg env (compileOpt e) [] = some [eval env e] := by
  have h := compile_exec_append env (constFold e) [] []
  simp only [List.append_nil, execProg] at h
  rw [compileOpt, h, constFold_sound]
```

## 工程优劣权衡与跨语言系统落地路线

### 编写编译器的优势与工程代价

在系统工程中引入依赖类型语言构建编译器或协议核心，收益边界与工程代价泾渭分明：

| 评估维度 | 依赖类型语言（`Lean 4`）突出优势 | 真实工程代价与约束 |
| :--: | :--: | :--: |
| 语法树与重写遍表达 | 纯值代数数据类型与嵌套模式匹配极其精炼，无指针与生命周期样板噪音 | 默认强制全函数与必然终止检查，图遍历与不动点迭代需显式构造 `termination_by` 良基度量 |
| 不变量静态编码 | 可将栈深度、寄存器槽位上界直接写进类型索引（`Vec α n`、`Fin n`） | 证明代码体积通常是业务实现代码的数倍（如 `CompCert` 历时多年持续演进） |
| 证明与实现同构 | `def` 实现与 `theorem` 证明处于同一语法与同一内核，零跨语言建模漂移 | 底层系统生态、SIMD 内联调优与零分配细粒度控制力弱于原生 `Rust` |

### 与系统语言协同的三条现行开源路线

围绕上述权衡，当前开源界与工业界形成了三条将 `Lean 4` 证明能力与 `Rust` 系统软件深度咬合的成熟路线：

1. **从 `Rust` 提取纯函数模型至 `Lean 4` 验证（生产主流）**：
   - [`AeneasVerif/charon`](https://github.com/AeneasVerif/charon) + [`AeneasVerif/aeneas`](https://github.com/AeneasVerif/aeneas)：`Charon` 从 `Rust` 编译器提取 `MIR` 转为低级借用演算 `LLBC`，`Aeneas` 利用 `Rust` 借用检查已静态消除任意指针别名的特性，将安全 `Rust` 代码直接翻译为无堆内存模型的纯函数式 `Lean 4` 代码。微软已用该管线将生产级密码库 `SymCrypt` 中的 `Rust` 版 `SHA-3` 与后量子算法 `ML-KEM` 提取至 `Lean 4` 完成内核级证明并上线部署。
   - [`cryspen/hax`](https://github.com/cryspen/hax)：由 Cryspen 维护的提取工具链，支持将 `Rust` 核心子集导出至 `Lean 4`、`F*` 与 `Rocq`（已用于 Firefox/NSS 中的 `libcrux` 后量子密码库验证）。
2. **在 `Lean 4` 中证毕核心规约后生成目标系统代码**：
   - [`conao3/lean-leanfran`](https://github.com/conao3/lean-leanfran)（含 `Rust` 后端 `lean-rs`）：构建期运行 `Lean 4` 内核核验算法与定理，再将计算子集翻译为无运行时依赖的原生 `Rust` 模块供 `Cargo` 直接编译。
   - [`lambdaclass/truth_research_zk`](https://github.com/lambdaclass/truth_research_zk)（`AMO-Lean`）：在 `Lean 4` 内结合等式饱和（e-graph Equality Saturation）对算术与密码原语做经定理证明的等价优化并导出底层 C/`Rust` 代码。
3. **同进程嵌入运行时交互**：如 [`jcreinhold/lean-rs-host`](https://github.com/jcreinhold/lean-rs-host)，在 `Rust` 宿主进程中通过 FFI 驱动 `Lean 4` 内核会话执行在线证明核验。

## 迈向工业级端到端验证编译器的架构蓝图

将本阶段仅含 4 条指令的栈机放大为能编译真实底层基础设施（含手写 AVX-512 汇编 `zlib`）的工业级类 `Rust` 编译器，正对应下一阶段终章 **`Rattle`**（[`anthropics/rattle`](https://github.com/anthropics/rattle)）的四层工程架构（注：**`Rattle` 并非基于 `Lean 4` 编写，而是以 `Rust` 实现编译器主体，并自研了独立的笛卡尔立方依赖类型证明核 `AnTT` / `antt-core`**）：

1. **中间表示锚点（带完整操作语义的 `MIR`）**：不直接在庞杂的表层语法糖上做证明，而是先降级到结构规整的编译器中端 `MIR`，为 `MIR` 定义严密的数学操作语义，所有源码级依赖类型契约与终止性证明（`#[total]`）统一在 `MIR` 层汇聚。
2. **证明核底座（自研笛卡尔立方类型论内核 `AnTT`）**：替代外部黑盒 SMT，用极小依赖类型内核充当全编译链唯一的最终数学裁判，严守德布鲁因准则。
3. **自验证 O3 后端（附带 `IsBuiltFrom` 证明证书的翻译验证）**：面对真实编译器极其复杂的寄存器分配、循环向量化与指令调度，不采用死证整个启发式优化器源码的重路线，而是让每一遍后端优化在把上一层 IR 变换为下一层指令直至 ELF 机器码时，**同步构造一份 `IsBuiltFrom` 语义保持证明项交由 `AnTT` 内核当场验算**——任何一次优化若改坏了单比特语义，本次编译即刻在内核验算处报错中止。
4. **目标机汇合层（`x86-model` 与手写 `asm fn` 闭环）**：在最底层建立 `x86-64-v3` 指令集与 Linux 进程内存/系统调用的形式化数学模型 `x86-model`。普通高级代码编译出的机器码通过 `IsBuiltFrom` 落到 `x86-model` 上；而像 `zlib` 中手写的 AVX-512 `asm fn` 内嵌汇编，则直接在**同一个 `x86-model` 语义上证明其机器指令序列满足函数契约**——彻底填平了阶段 8 `Verus` 中 `#[verifier::external_body]` 对内嵌汇编盲信放行的最后一道信任鸿沟！
