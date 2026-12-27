# 阶段导读

本册是阶段 6 的零基础导读，系统梳理协议级状态机模型检验的来龙去脉，并带你横向打通 `TLA+`（`TLC`）、`Apalache`、`Quint` 与 Rust `Stateright` 四套工具。动手前强烈建议先打开「3 示例」页签，对照阅读**同一个双线程自旋锁**在 [tla/ExampleSpinlock.tla](tla/ExampleSpinlock.tla)、[quint/example_spinlock.qnt](quint/example_spinlock.qnt) 与 [src/example.rs](src/example.rs) 中的三种等价写法。

## 历史沿革与当下生态

### 为什么确定性仿真之后还要学状态机模型检验

在阶段 5 中，`MadSim` 把异步网络、超时与断电全部收敛到单个 `u64` 随机种子下，让我们能高速扫测成千上万个“平行故障宇宙”。但正如你在第五阶收官时看到的：**扫种子本质上仍是有限样本抽样**——哪怕跑过一千万个种子全绿，也不能在数学上排除第一千万零一种极端消息交错潜伏着协议级唤醒丢失、AB-BA 锁死或脑裂。

要想在**不跑无数随机种子**的前提下把协议状态空间一次摸清，工业界演化出四代互补工具：

- **`TLA+` 与显式模型检验器 `TLC`**：1999 年图灵奖得主 Leslie Lamport 提出时序动作逻辑 `TLA+`（[tlaplus/tlaplus](https://github.com/tlaplus/tlaplus)）。工程团队在动手写几万行 C/Rust 系统代码前，先用几十行数学集合与状态转移公式刻画核心并发协议，由 `TLC` 用广度优先搜索（BFS）**穷举所有可达状态节点**。AWS 在 DynamoDB、S3、EBS 等核心存储服务上靠 `TLA+` 抓出了所有代码审查和压力测试都漏掉的多步极端交错缺陷；操作系统社区同样广泛用其建模 `futex` 等待唤醒、RCU 宽限期与页缓存回写状态机。
- **`Apalache` 符号模型检验器**：`TLC` 靠暴力枚举具体值工作——一旦协议里出现大范围参数（例如内核 `pipe` 一次可写入 `chunk \in 1..65536` 字节），`TLC` 每步就要分叉出 65536 个子节点，两三步就会耗尽内存。Informal Systems 开源的 [apalache-mc/apalache](https://github.com/apalache-mc/apalache) 为 `TLA+` 引入了 Snowcat `@type:` 静态类型注解，直接把有界步数的状态转移关系编译成阶段 1 学过的 **`Z3` SMT 约束公式**，无需枚举具体数字就能在秒级内覆盖全部 65536 种块大小。
- **`Quint` 现代规约前端**：传统 `TLA+` 采用源于 LaTeX 的符号（`/\`、`\/`、`\in`、`|->`），且每个动作都必须显式写明 `UNCHANGED <<...>>`，系统工程师极易漏写踩坑。[quint-co/quint](https://github.com/quint-co/quint) 用接近 Rust / TypeScript 的模块化静态类型语法重塑了 `TLA+` 前端，既能用内置引擎高速验证不变量，又能无缝对接 `Apalache` 与 `TLC`。
- **`Stateright` 同构 Rust 模型检验器**：独立写在 `.tla` 或 `.qnt` 里的设计图纸哪怕完全无懈可击，一旦人工转写成 Rust 代码时少写了一个 `if` 条件，真实系统照样出事故（称为“规约与实现鸿沟”）。[stateright/stateright](https://github.com/stateright/stateright) 把显式 BFS 状态枚举器和 Wing & Gong **实时线性一致性检查器**（`LinearizabilityTester`）直接做成纯 Rust 库，让你在同一个 Cargo 项目里直接穷举 Rust 状态结构体与 Actor 消息乱序。

## 核心心智模型

### 并发协议被抽象成了什么

无论用四套工具中的哪一套，模型检验器眼里的并发系统都只由四个部分组成：

1. **状态变量集合**：把无关大局的字节细节抽掉，只保留决定协议走向的核心状态（例如 `buf_count`、`reader_state`、锁持有者 `lock_a`、脏页标记 `dirty`）。
2. **初始状态谓词 `Init`**：系统刚启动时的合法起点。
3. **下一步转移关系 `Next`**：所有可能发生的原子事件（线程 1 抢锁、写者写管道、后台刷盘完成、网络送达一条乱序消息）的**逻辑或（非确定性选择）**。模型检验器在每个状态下会把所有当前守卫成立的分支**全部走一遍**。
4. **正确性判据**：
   - **安全性不变量（Safety / `Always`）**：在每一个可达状态上都必须恒为真的性质（如“双线程绝不同时进临界区”“缓冲区非空时读者绝不处于永久睡眠”“干净页的内存版本必等于磁盘版本”）。一旦违背，工具会自动回溯给出**从 `Init` 出发的最短反例路径**。
   - **无死锁与可达性（Deadlock Freedom & `Sometimes`）**：不仅不能进坏状态，还必须保证系统不会卡死在没有任何动作可走的死胡同，且关键业务目标态确实可达（防止把动作守卫改成恒假造成“一步都不走所以永远不报错”的空真假绿）。

### 四大工具横向分工速览

| 工具 | 规约载体 | 底层推理引擎 | 最擅长解决的痛点 | 主要局限 |
| :--: | :--: | :--: | :--: | :--: |
| `TLA+` (`TLC`) | `.tla` + `.cfg` | JVM 多线程显式 BFS 状态图搜索 | 小参数并发协议全可达态穷举与最短死锁迹 | 大整数域或大集合参数立即状态爆炸 |
| `Apalache` | 带 `@type:` 的 `.tla` | 转译为 `Z3` SMT 符号公式求解 | 含 `1..65536` 等宽参数域的有界符号归纳检验 | 受展开步数 `--length` 与非线性算术约束 |
| `Quint` | `.qnt` 现代类型化模块 | 内置类型检查/仿真器 + `Apalache` 后端 | 零 LaTeX 门槛快速迭代协议与多条件组合不变量 | 仍是独立于最终 C/Rust 生产源码的规约模型 |
| `Stateright` | 原生 Rust `Model` / `Actor` | Rust 多核 BFS + 线性化历史搜索 | 直接检验真实 Rust 状态机与多副本严格线性一致性 | 状态结构体需实现 `Eq + Hash + Clone` 且有界 |

## 三种规约语法核心速查

### TLA+ 与 Apalache 类型注解速查

在 `TLA+` 中，**不带撇号**的 `x` 表示动作发生**前**的旧状态，**带撇号**的 `x'` 表示动作发生**后**的下一状态；`=` 永远是数学相等约束（不是命令式覆盖赋值）：

| 语法写法 | 数学与工程含义 | 新手必读提示 |
| :--: | :--: | :--: |
| `/\` 与 `\/` | 逻辑“与”和逻辑“或”（支持纵向对齐缩进列表） | 缩进对齐时列首对齐同一列即可省括号 |
| `x' = x + 1` | 约束下一状态的 `x` 等于当前 `x + 1` | 同一动作内每个 `VARIABLES` 都必须约束下一状态值 |
| `UNCHANGED <<a, b>>` | 声明变量 `a`、`b` 在本步保持不变（`a' = a /\ b' = b`） | 单变量可简写为 `UNCHANGED a`；漏写会让下一状态变成任意值！ |
| `IF cond THEN e1 ELSE e2` | 纯函数式条件分支表达式 | 常用于 `reader_state' = IF buf_count = 0 THEN ... ELSE ...` |
| `\E c \in 1..N : Act(c)` | 存在量词：非确定性任选 `1..N` 中任意 `c` 执行 `Act(c)` | 模型检验器会自动穷举或用 `Z3` 符号覆盖所有 `c` |
| `\* @type: Int => Bool;` | `Apalache` Snowcat 类型注解（写在注释里，`TLC` 自动忽略） | 基础类型：`Int`、`Str`、`Bool`、函数 `Int -> Str`、算子 `Int => Bool` |

### Quint 现代语法速查

`Quint` 把 `TLA+` 的纵向 `/\` 换成了 `all { ... }`（动作内全部满足）与 `and { ... }`（纯布尔全部为真），把 `\/` 换成了 `any { ... }`（动作非确定性任选其一）与 `or { ... }`（纯布尔任一为真）：

| Quint 写法 | 对应 TLA+ | 用途说明 |
| :--: | :--: | :--: |
| `var lock_a: int` | `VARIABLES lock_a` + `@type: Int` | 语言原生静态类型状态变量 |
| `action step = any { a1, a2 }` | `Next == a1 \/ a2` | 非确定性选择任意一个当前守卫成立的动作推进 |
| `all { g == 0, x' = 1, y' = y }` | `/\ g = 0 /\ x' = 1 /\ UNCHANGED y` | 动作块：守卫为真时同步更新下一状态变量 |
| `val inv: bool = and { p, q }` | `Inv == p /\ q` | 纯状态布尔谓词（不含量变撇号 `'`，用于 `--invariant=inv`） |
| `p implies q`、`not(p)` | `p => q`、`~p` | 蕴含（若 `p` 则必 `q`）与逻辑取反 |

### Stateright Rust 接口速查

在 Rust 中实现 `stateright::Model` 只需填四个方法（详见 [src/example.rs](src/example.rs)）：

- `fn init_states(&self) -> Vec<Self::State>`：返回初始状态列表；
- `fn actions(&self, state: &Self::State, actions: &mut Vec<Self::Action>)`：根据当前 `state` 推入所有合法可触发的动作；
- `fn next_state(&self, last: &Self::State, action: Self::Action) -> Option<Self::State>`：纯函数式克隆 `last` 并应用 `action` 返回新状态；
- `fn properties(&self) -> Vec<Property<Self>>`：声明 `Property::always(...)`（所有可达态恒成立）与 `Property::sometimes(...)`（至少存在一条可达路径满足）；
- 启动全状态搜索：`let checker = model.checker().spawn_bfs().join(); checker.assert_properties();`，并可通过 `checker.unique_state_count()` 查看穷举出的唯一状态总数。

## 新手五个高频踩坑点

- **`TLA+` 与 `Quint` 漏写未修改变量的保持约束**：在命令式语言里没提到的变量默认不变；在状态转移逻辑里，**没约束 `y'` 就意味着 `y'` 可以瞬间跳变成宇宙中的任何值**！`TLA+` 务必写 `UNCHANGED y`，`Quint` 动作中务必写 `y' = y`。
- **`Quint` 混用动作组合子 `all / any` 与纯布尔组合子 `and / or`**：凡是带撇号 `x' = ...` 的 `action` 块一律用 `all { ... }` / `any { ... }`；凡是不带撇号的状态不变量 `val inv: bool` 一律用 `and { ... }` / `or { ... }` / `implies` / `not(...)`。
- **把守卫改死制造“零转移假绿”**：如果把一个有 bug 的动作守卫改成恒假（例如 `1 = 0`），安全性不变量看似不报错了，但系统功能也被阉割了。本关验收同时配备了**可达性反向探针**（`Sometimes` / 满缓冲与入睡可达检查），任何阉割功能的改法都会被当场识破。
- **`Apalache` 破坏 `@type:` 注释格式**：`\* @type: Int => Bool;` 结尾的分号 `;` 是 Snowcat 类型语法的一部分，编辑算子定义时切勿误删上方紧邻的 `@type:` 注释行。
- **`Stateright` 在 `next_state` 或 `on_msg` 中引入随机或系统时间**：`Model` 的状态转移必须是纯粹的确定性函数，所有非确定性分支都应显式编码为 `actions` 列表或 `Network` 消息交错，交给 BFS 穷举器统一展开。

## 进入实战

先在「3 示例」页签把 `ExampleSpinlock.tla`、`example_spinlock.qnt` 与 `src/example.rs` 扫一遍建立体感，然后切到「2 题目」（或阅读 [guide.md](guide.md)）依次攻克本阶段的 8 道模型检验实战题。
