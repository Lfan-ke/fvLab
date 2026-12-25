# 形式化验证与高保证测试工具全景图

本册把课程覆盖的十二个核心工具（`Z3`、`TLA+`、`Apalache`、`Stateright`、`Verus`、`Kani`、`Loom`、`Miri`、`Bolero`、`Proptest`、`MadSim`、`Elle`）与五个伴生参照工具（`CBMC`、`Quint`、`MoonBit v1.0-rc3`、`Lean 4`、`Rattle`）放进同一套五维坐标系。目标不是背名词，而是面对任意一个操作系统兼容性缺陷或论文设计时，一眼判断该拔哪把刀、它证明了什么、又漏掉了什么。

## 五个正交分析维度

评价任何验证或测试工具，不能只问“它强不强”，必须同时拆开五个独立维度：

- **执行对象**：工具吃进去的究竟是**抽象规约模型**（协议状态机、历史日志）、**受控源码或中间表示**（C、Rust、MoonBit、LLVM IR、MIR），还是**原生执行与调度痕迹**。
- **推理方法**：依赖**随机生成与覆盖率反馈**（PBT/Fuzz）、**有界符号展开**（BMC）、**显式或符号状态枚举**（Model Checking）、**自动 SMT 反证**、**演绎霍尔逻辑契约**，还是**交互式依赖类型定理证明**。
- **规模与界限**：结果只覆盖**有限样本**、**有限展开深度 `k`**、**有限状态图**，还是对**任意输入长度与任意执行步数**的无界数学保证。
- **并发与不确定性模型**：是否只管**单线程纯逻辑**，还是能穷举**原子内存序交错**、接管**异步时钟与网络故障注入**，或基于**黑盒调用历史**反查一致性违例。
- **可信计算基与证明去向**：结论成立的前提依赖哪些未验证组件（前端编码、SMT 求解器、编译器后端、运行时或外部汇编契约），证明产物在编译期是被**擦除**还是**传递至机器码字节**。

## 十二个核心工具总览

下表所有链接均指向官方开源仓库，按“从轻量动态探针到无界机器码证明”排序。

| 工具 | 仓库 | 所属阶段 | 唯一擅长回答的核心问题 | 推理方法 | 规模界限 |
| :--: | :--: | :--: | :--: | :--: | :--: |
| `Z3` | [Z3Prover/z3](https://github.com/Z3Prover/z3) | `01-smt` | 是否存在满足这组位向量与逻辑约束的反例 | SMT 自动求解 | 命题级无界，不直接吃源码 |
| `Proptest` | [proptest-rs/proptest](https://github.com/proptest-rs/proptest) | `02-pbt` | 随机造海量结构化输入并缩减，能否撞破性质不变量 | 属性测试与反例缩减 | 有限采样 |
| `Bolero` | [camshaft/bolero](https://github.com/camshaft/bolero) | `02-pbt` | 能否只写一套性质 harness，无缝切换 Fuzz、PBT 与 BMC | 统一测试与验证前端 | 随所选后端变化 |
| `Miri` | [rust-lang/miri](https://github.com/rust-lang/miri) | `02-pbt` | 这段 `unsafe` Rust 在单次具体执行中是否踩中未定义行为 | MIR 解释器与 Stacked/Tree Borrows | 单路径具体执行 |
| `Kani` | [model-checking/kani](https://github.com/model-checking/kani) | `03-bmc` | 在给定展开上界内，是否存在任何输入让 Rust 断言或安全检查失败 | 有界模型检验，经 `CBMC` 求解 | 有界深度 `k` |
| `Loom` | [tokio-rs/loom](https://github.com/tokio-rs/loom) | `04-conc` | 小段原子与锁代码在全部合法 C11 内存序交错下是否出错 | 无状态并发模型检验与 DPOR | 小状态空间全交错 |
| `Elle` | [jepsen-io/elle](https://github.com/jepsen-io/elle) | `04-conc` | 仅凭外部记录到的并发读写历史，能否反推出事务或隔离性违例 | 黑盒历史依赖图周期检测 | 已观测历史trace |
| `MadSim` | [madsim-rs/madsim](https://github.com/madsim-rs/madsim) | `05-dst` | 给定固定随机种子，分布式或异步系统能否百分百复现故障注入现场 | 确定性离散事件仿真 | 单种子确定性重放 |
| `TLA+` | [tlaplus/tlaplus](https://github.com/tlaplus/tlaplus) | `06-model` | 抽象协议规约本身是否存在死锁、唤醒丢失或活性违例 | 显式状态模型检验 TLC | 有限模型参数 |
| `Apalache` | [apalache-mc/apalache](https://github.com/apalache-mc/apalache) | `06-model` | 无需爆内存枚举，能否用 SMT 符号检查 TLA+ 规约的有界执行与不变量 | 符号模型检验，转 `Z3` | 有界步数或归纳不变量 |
| `Stateright` | [stateright/stateright](https://github.com/stateright/stateright) | `06-model` | 能否直接用 Rust 写可枚举并发状态机，并与真实网络实现同构验证 | 显式状态空间搜索与线性化检查 | 有限状态与消息上限 |
| `Verus` | [verus-lang/verus](https://github.com/verus-lang/verus) | `08-verus` | 不依赖展开上界，能否用 Ghost 状态与不变量证明任意规模 Rust 代码 | 演绎霍尔逻辑，转 `Z3` | 无界规模，后端擦除 |

## 伴生参照工具

除十二个核心工具外，五个伴生工具分别补齐 C 生态、现代模型语言、本地原生契约语言、交互式证明与端到端机器码闭环：

| 工具 | 仓库 | 所属阶段 | 定位与补位价值 |
| :--: | :--: | :--: | :--: |
| `CBMC` | [diffblue/cbmc](https://github.com/diffblue/cbmc) | `03-bmc` | `Kani` 底层依赖的 C/C++ 有界模型检验器，用于对照 C 内核与 Rust 实现 |
| `Quint` | [quint-co/quint](https://github.com/quint-co/quint) | `06-model` | 面向工程者的现代 TLA+ 语法前端，可接 TLC 与 `Apalache` 后端 |
| `MoonBit v1.0-rc3` | [moonbitlang/moonbit](https://github.com/moonbitlang/moonbit) | `01-smt` 与 `07-mbt` | 原生 `where` 契约与 `moon prove` 降至 `Why3` `.mlw`，直面证明擦除边界 |
| `Lean 4` | [leanprover/lean4](https://github.com/leanprover/lean4) | `09-lean` | 交互式依赖类型定理证明器，补齐归纳法与语义保持编译器直觉 |
| `Rattle` | [anthropics/rattle](https://github.com/anthropics/rattle) | `10-rattle` | 将 `MIR` 语义、`AnTT` 核与自验证 O3 后端打通至 `x86-model` ELF 机器码 |

## 五维对比矩阵

| 工具 | 执行对象 | 推理方法 | 规模界限 | 并发与不确定性 | 主要剩余 TCB |
| :--: | :--: | :--: | :--: | :--: | :--: |
| `Z3` | SMT-LIB 或 API 公式 | DPLL(T) 与位向量理论求解 | 单次命题无界 | 无内建并发 | 求解器自身实现 |
| `Proptest` | 可执行 Rust 函数 | 随机采样加树形缩减 | 有限样本 | 需外层框架驱动 | 被测函数运行时与未测路径 |
| `Bolero` | Rust `#[test]` harness | 插件化分发 Fuzz、PBT、`Kani` | 随引擎切换 | 单进程为主 | 当前所选引擎与 harness 忠实度 |
| `Miri` | Rust MIR 字节码 | 具体语义解释与借用追踪 | 单输入路径 | 可开有限抢占但不穷举 | 解释器与外部 FFI 盲区 |
| `Kani` | Rust MIR 至 GotoC | 位精确 BMC | 展开深度 `k` | 默认单线程，实验性弱支持 | `CBMC`、建模边界与截断假设 |
| `Loom` | 使用 `loom::sync` 的 Rust | 无状态枚举与 DPOR 剪枝 | 极小线程与步数 | 精细 C11 内存序 | 模型原语与真实 `std` 的映射差 |
| `Elle` | 调用与返回历史日志 | 循环检测与可串行化推演 | 已记录历史 | 黑盒多客户端并发 | 时钟精度、采样覆盖与观测完整性 |
| `MadSim` | `async` Rust 节点与网络 | 确定性调度与故障注入 | 单种子可重放 | 模拟丢包、分区、乱序与时钟 | 仿真桩与真实内核网络栈的差异 |
| `TLA+` | `.tla` 抽象规约 | 显式 BFS/DFS 状态枚举 | 有限常量集 | 交错、活性与公平性约束 | 规约与实际代码间的一致性鸿沟 |
| `Apalache` | `.tla` 带类型注解规约 | 符号编码至 `Z3` | 有界步数或归纳式 | 交错步进，弱化活性枚举 | 类型注解、`Z3` 与代码映射差 |
| `Stateright` | Rust `Model` trait | 显式枚举加线性化检验 | 有限网络与状态 | 丢包、重排、重启与拜占庭 | 与真实系统 I/O 适配层的差异 |
| `MoonBit moon prove` | `.mbt` 与 `.mbtp` | `Why3` VC 生成至 SMT | 无界逻辑规约 | 顺序函数为主 | `Why3`、求解器与未证 `moonc` 后端 |
| `Verus` | Rust 源码与 Ghost | 霍尔逻辑与 VIR 转 `Z3` | 无界规模 | 并发依赖线性令牌建模 | `VIR` 编码、`Z3`、`rustc` 与 `LLVM` |
| `Lean 4` | 依赖类型项与 tactic | 构造性类型检查 | 无界归纳定理 | 需显式数学建模 | 极小内核与外部公理声明 |
| `Rattle` | 类 Rust 源码与 `MIR` | `AnTT` 核加自验证后端 | 无界且达机器码 | 依 `x86-model` 与原语契约 | 前端、`AnTT` 核、`x86-model` 与外部 `asm fn` |

## 组合防线策略

真实操作系统兼容测试与论文工作几乎不会只靠单一工具，而是按缺陷层级拼成互补防线：

- **统一前端漏斗——`Bolero` 串联 `Proptest` 与 `Kani`**：同一套 syscall 参数与不变量 harness，日常先用 `Proptest` 与 Fuzz 高速筛出浅层崩坏，对关键解析与算术内核切 `Kani` 在小界限内做位精确穷举。
- **并发与内存三维包夹——`Miri` 加 `Loom` 加 `Elle`**：`Miri` 抓单路径 `unsafe` 借用与对齐未定义行为；`Loom` 对无锁环形缓冲与自旋锁穷举内存序交错；`Elle` 脱离源码限制，直接对黑盒 syscall 并发执行历史（例如多线程 `open`/`write`/`epoll`）反查异常依赖环。
- **协议到实现桥梁——`Apalache` 加 `Stateright`**：先在 `TLA+`/`Quint` 中用 `Apalache` 符号排掉抽象状态机的死锁与唤醒丢失，再用 `Stateright` 用同一套 Rust 状态机语法检验真实数据结构与线性化历史。
- **确定性复现底座——`MadSim`**：在异步 `io_uring`、定时器或分布式协议测试中消除非确定调度噪声，让偶发 bug 一键化为固定种子回归用例。
- **反作弊符号等价与机器码终点——`Z3` 加 `Verus` 与 `Rattle`**：用 `Z3` 把“保边界坏中间”的 syscall 错误码差异和整数回绕秒级打穿；用 `Verus` 与 `MoonBit moon prove` 理解无界不变量与证明擦除裂缝；最终拆透 `Rattle`，看清如何把证明一路送到 ELF 机器码并界定真实 TCB。

## 对系统兼容测试与论文研究的映射

回到“以 Linux 为金标验证自研内核或兼容层”的核心问题，这十二个工具各自对应一条清晰分工：

- **破除枚举爆炸与暗桩**：`Z3`、`Kani` 与 `CBMC` 负责针对单个或成组 syscall 路径直接求“参考模型 ≠ 目标实现”的反例，专治手写边界测试漏掉的中间洞与错误优先序差异。
- **防住“单测过而集成炸”**：单靠单调用 `Z3` 不够，必须叠加帧条件思维（`Verus` / `Lean 4`）、抽象并发交错（`TLA+` / `Apalache` / `Stateright`）以及黑盒历史违例检测（`Elle`）。
- **驯服异步、并发与设备不确定性**：`Loom` 覆盖内核原语内存序，`MadSim` 提供可重放异步故障注入，`Miri` 守护 Rust 内核 `unsafe` 内存契约。
- **区分真缺陷与可接受差异**：`Z3` / `Why3` 可编码“允许结果集合”（等价于可执行规约），并靠 `Rattle` 的 TCB 拆解标准，在论文 Evaluation 中诚实交代哪些结论是数学证明、哪些属于有界搜索或模型假设。
