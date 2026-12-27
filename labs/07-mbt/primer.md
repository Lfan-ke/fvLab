# 演绎契约与中间验证语言导读

本册是进入阶段 7 实战前的零基础导读，依次梳理霍尔逻辑与最弱前置条件演算、`Why3` 中间验证语言架构、`MoonBit` 的 `where` 契约与 `.mbtp` 规约语法，以及“证明编译期擦除 + 数学整数与机器整数模型错位”这一真实可信计算基（TCB）边界。

## 历史演进与生态坐标

### 从霍尔三元组到最弱前置条件

前 6 个阶段分别走过了裸写 `Z3` 公式、随机属性缩减、有界循环展开 `Kani`/`CBMC`、并发交错以及脱离源码的 `TLA+`/`Stateright` 状态机。阶段 6 留下了一个明显痛点：**独立编写的状态机沙盘一旦与真实业务代码分离，维护半年后图纸与代码极易漂移脱节**；而阶段 3 的有界模型检验虽直吃源码，却只能把数组容量与循环步数钉死在常数上界 $k$ 之内。

**演绎程序验证**（Deductive Verification）正面解决这两者的矛盾——把数学规约直接长在业务函数签名与循环头上，对**任意无界容量与任意循环次数**做一次到位的数学归纳证明：

- **弗洛伊德-霍尔逻辑**：1967 年 Robert Floyd 与 1969 年 Tony Hoare 提出霍尔三元组 $\{P\}\; C \;\{Q\}$，表示“只要调用前满足前置条件 $P$，执行代码 $C$ 并停机后必满足后置条件 $Q$”。
- **最弱前置条件演算**：1975 年 Edsger Dijkstra 提出 `WP(C, Q)`（Weakest Precondition），将“这段程序是否正确”机械地倒推成纯逻辑蕴含式 $P \implies \text{WP}(C, Q)$，称为**验证条件**（Verification Condition，简称 VC）。只要底层 SMT 求解器对 $P \land \neg \text{WP}(C, Q)$ 返回 `unsat`，该函数的契约就在全输入域上得证。

### 中间验证语言与多求解器架构

早期每种语言若想支持契约验证，都要重复造一套“抽象语法树 → 验证条件 → 对接各家求解器”的轮子。学界随后收敛出类似 `LLVM IR` 的**中间验证语言**（Intermediate Verification Language，IVL）分层架构：

| 中间验证平台 | 核心中间语言 | 典型上层语言前端 | 底层后端求解器 |
| :--: | :--: | :--: | :--: |
| `Why3`（Inria） | `WhyML`（`.mlw`） | `Frama-C`（C）、`SPARK`（Ada）、`Creusot`（Rust）、`MoonBit` | `Z3`、`CVC5`、`Alt-Ergo`、交互式 `Rocq` |
| `Boogie`（MSR） | `Boogie IVL`（`.bpl`） | `Dafny`、`VCC`、`Move Prover` | `Z3`、`CVC5` |
| `Viper` / `VIR` | 权限/验证 IR | `Prusti`、`Verus`（阶段 8 专用 `VIR`） | `Z3` |

`MoonBit` 的 `moon prove` 选择站在法国国家信息与自动化研究所（Inria）维护的 `Why3` 肩膀上：编译器前端 `moonc-prove` 读取 `.mbt` 业务源码与同包 `.mbtp` 逻辑规约文件，编译降级为 `.mlw` 文件，再调用 `Why3` 切分验证条件派发给 `Z3` 判定。

### 双轨编译与证明擦除边界

理解 `MoonBit`（以及下一阶段 `Verus`）在整张信任链中的精确坐标，必须看清它们的**双轨分流**架构：

- **证明轨道**：`moon prove` → `moonc-prove` → 生成 `_build/verif/*.mlw` → 加载 `Why3` 前奏库 → `Z3` 验证全部 VC。
- **构建轨道**：`moon build` / `moon test` → `moonc` **在编译前彻底擦除全部 `where` 契约与 `.mbtp` 文件** → 生成 Wasm、JS、C 或原生目标代码。

这意味着两层关键后果：

1. **零运行时税**：多复杂的逻辑谓词与循环不变量都不会给生产二进制增加哪怕一条分支指令或一字节内存。
2. **未验证后端与语义建模属于 TCB**：一旦证明轨道使用的数学模型（例如把 `Int` 当作无界数学整数）与构建轨道的真实机器语义（32 位有符号补码回绕）存在落差，就会出现**“证明器亮绿灯放行，真实运行照样溢出越界”**的信任裂缝——本阶段任务 C 将带你亲手复现并修补这条裂缝。

## 核心推理模型

### 函数契约的调用方与实现方契约

函数头上的 `where` 块是一份双向法律合同：

- **`proof_require`（调用方义务 / 实现方假设）**：调用该函数时，外部调用者在调用点必须向 `Why3` 证明实参满足该条件；而在验证该函数体内部时，证明器直接把它当作已知公理（`axiom H`）。
- **`proof_ensure`（实现方义务 / 调用方收益）**：验证该函数体时，实现者必须证死所有返回路径的返回值 `res` 满足该条件；一旦证完，外部调用该函数的代码无需展开其内部实现（**模块化验证**），直接拿走 `proof_ensure` 作为后续推理前提。

### 无界循环的三段归纳切断

面对 `for i = 0, acc = 0; i < n; ...`，当 `n` 是未知符号整数时，任何展开都会无穷无尽。`Why3` 利用你提供的循环不变量 $I(i, \text{acc})$，一刀将循环切断为 3 条与循环次数无关的有限公式：

1. **入口成立（Init）**：进入循环前，$P \implies I(0, 0)$。
2. **单步保持（Preservation）**：对任意符号状态 $(i, \text{acc})$，假设 $I(i, \text{acc}) \land (i < n)$ 成立，执行一次循环体与步进更新得到 $(i', \text{acc}')$ 后，必须有 $I(i', \text{acc}')$（且循环体内的每一次数组访问 `buf[i]` 都在此假设下满足 `0 <= i < buf.length()`）。
3. **出口充分（Exit）**：对任意符号状态 $(i, \text{acc})$，仅凭 $I(i, \text{acc}) \land \neg(i < n)$（完全不准回头看循环体代码！），就必须能直接推出函数的后置条件 $Q$。

新手写循环不变量十有八九栽在第 3 条：比如循环条件是 `i < n`，不变量只写了 `0 <= i` 却漏写 `i <= n`。退出循环时 $\neg(i < n)$ 只给出 $i \ge n$，没有 $i \le n$ 就合不出 $i = n$，后置条件立刻证败。

### 数学整数前奏与机器整数前奏

打开本机 `~/.moon/lib/` 可以直接看到 `MoonBit` 官方内置了两套同名但语义截然不同的 `Why3` 前奏库：

| 前奏目录 | `Int.t` 的 `Why3` 定义 | `in_bounds` 定义 | `Int.add x y` 前置要求 | 适用定位 |
| :--: | :--: | :--: | :--: | :--: |
| `prelude_proof` | 无界数学整数 `type t = int` | `predicate in_bounds (_n: int) = true` | 无溢出检查，永不回绕 | 默认纯算法逻辑正确性快速证明 |
| `prelude_proof_machine_int` | 32 位区间 `range -0x8000_0000 0x7fff_ffff` | `min_value <= n <= max_value` | `requires { in_bounds (model x + model y) }` | 严格拦截 32 位有符号算术溢出的高保证证明 |

在 `prelude_proof` 下，`(lo + hi) / 2` 与 `lo + (hi - lo) / 2` 完全等价，两者都能轻松过检；一旦切到 `prelude_proof_machine_int`，前者就会因无法证明 `in_bounds (model lo + model hi)` 被 `Z3` 当场拦截。

## 契约与逻辑规约语法速查

### 包开启配置与函数契约块

启用契约检查只需在 `moon.pkg` 中声明 `proof-enabled`：

```rust
options(
  "proof-enabled": true,
)
```

业务 `.mbt` 文件中的函数契约写在返回类型与左花括号之间：

```rust
pub fn clamp_val(x : Int, lo : Int, hi : Int) -> Int
where {
  proof_require: lo <= hi,
  proof_ensure: res => lo <= res && res <= hi,
} {
  if x < lo {
    lo
  } else if x > hi {
    hi
  } else {
    x
  }
}
```

### 纯逻辑规约文件语法

同目录下的 `.mbtp` 文件专用于放置纯数学谓词 `predicate` 与闭式规范函数 `fn`，可直接被同包所有 `.mbt` 文件的 `where` 块调用：

```rust
predicate valid_span(off : Int, len : Int, cap : Int) {
  0 <= cap && 0 <= off && 0 <= len && off + len <= cap
}

fn closed_even_sum(n : Int) -> Int {
  n * (n + 1)
}
```

注意在 `.mbtp` 中优先书写无副作用的布尔组合 `predicate` 与非递归闭式代数 `fn`：它们会在生成的 `.mlw` 中直接展开为 `Why3` 的 `predicate` 与 `function`，`Z3` 可在几十毫秒内完成消解。

### 循环不变量与递归终止度量

递归函数通过 `proof_decrease` 指定一个有非负下界且每次递归调用严格变小的整数度量：

```rust
pub fn countdown(n : Int) -> Int
where {
  proof_require: 0 <= n,
  proof_decrease: n,
  proof_ensure: res => res == 0,
} {
  if n == 0 { 0 } else { countdown(n - 1) }
}
```

函数式 `for ... nobreak` 循环在尾部挂载 `where` 块，可并列书写多条 `proof_invariant:`，并附带一条字符串字面量 `proof_reasoning:`（编译器会自动为 `i < n` 合成 `variant { n - i }` 终止度量）：

```rust
pub fn double_count(n : Int) -> Int
where {
  proof_require: 0 <= n,
  proof_ensure: res => res == 2 * n,
} {
  for i = 0, acc = 0; i < n; i = i + 1, acc = acc + 2 {
    ()
  } nobreak {
    acc
  } where {
    proof_invariant: 0 <= i && i <= n,
    proof_invariant: acc == 2 * i,
    proof_reasoning: "i stays in [0, n] and acc == 2 * i",
  }
}
```

若循环步进位置需要条件表达式，用圆括号包裹条件块避免语法弃用告警，例如 `zeros = (if buf[i] == 0 { zeros + 1 } else { zeros })`。

### 生成的中间式对照阅读

上面的 `double_count` 经 `moonc-prove` 编译后，在 `_build/verif/*.mlw` 中生成的真实 `WhyML` 代码如下（可在「5 验收」输出中直接查看本关生成的 `.mlw` 片段）：

```ocaml
let double_count (n : Moonbit_builtin_prelude_Int.t) : Moonbit_builtin_prelude_Int.t
  requires { Moonbit_builtin_prelude_Int.le (Moonbit_builtin_prelude_Int.of_int 0) n }
  returns  { res -> Moonbit_builtin_prelude_Int.eq res (Moonbit_builtin_prelude_Int.mul (of_int 2) n) }
= let ref i = Moonbit_builtin_prelude_Int.of_int 0 in
  let ref acc = Moonbit_builtin_prelude_Int.of_int 0 in
  while Moonbit_builtin_prelude_Int.lt i n do
    variant   { n.model - i.model }
    invariant { le (of_int 0) i /\ le i n }
    invariant { eq acc (mul (of_int 2) i) }
    ...
  done;
  acc
```

而对定长数组 `buf : FixedArray[Int]` 的每一次下标访问 `buf[phys]`，编译器都会降级为带数组越界前置条件的受检调用：

```ocaml
val get_checked (a: array 'a) (i: MoonBitInt.t) : 'a
  requires { [@expl:index in array bounds] 0 <= model i < model (length a) }
```

## 常见踩坑清单

- **漏写循环下标上界 `i <= n`**：只写 `0 <= i` 会导致循环退出时只能合出 `i >= n` 而得不到 `i == n`，后置条件必然证败。
- **漏写 `for` 循环的 `proof_reasoning` 字符串**：带 `where` 块的 `for` 循环必须提供一条字符串字面量 `proof_reasoning: "..."`，否则前端会报语法/契约格式错误。
- **在 `.mbt` 业务代码里调用 `.mbtp` 符号**：`.mbtp` 中的 `predicate` 与 `fn` 属于幽灵逻辑层，**只能出现在 `where { ... }` 契约块内**；若写进函数体大括号内，`moonc` 构建时会因擦除了 `.mbtp` 而报未定义标识符。此外 `.mbtp` 中的多分支条件需写成嵌套 `else { if ... }`。
- **把默认 `moon prove` 通过误认为零整数溢出**：默认 `prelude_proof` 只证无限精度数学正确性；涉及二分中点 `(lo + hi) / 2` 或区间上界 `offset + length <= limit` 时，必须改写为无溢出的减法移项形式并通过 `prelude_proof_machine_int` 机器整数检验。
- **`for` 步进位裸写 `if` 未加括号**：在 `for` 头部步进赋值处写 `x = (if cond { a } else { b })`，保留外层圆括号以保持零编译告警。

## 进入实验

先在「3 示例」页签阅读 [example.mbtp](example.mbtp) 与 [example.mbt](example.mbt)，再切至「2 题目」查看 [guide.md](guide.md) 依次完成 A1 至 C2 共 6 道子题。
