# 第十阶段课前导读

本册是十阶课程收官终章的零基础导读，系统拆解 `anthropics/rattle` 三位一体仓库中的三大核心构件：**笛卡尔立方依赖类型证明核 `AnTT`**、**覆盖现代指令集与系统调用的形式化机器模型 `x86-model`**，以及**将源码契约、自验证 O3 后端与手写 AVX-512 内嵌汇编统一拧入机器码字节的 `Rattle` 编译器**。读完即可平滑切入 [src/task_a.rs](src/task_a.rs)、[antt/src/TaskB.antt](antt/src/TaskB.antt) 与 [src/task_c.rs](src/task_c.rs)。

## 历史沿革与终章定位

### 从源码证明擦除到机器码端到端闭环

回顾前九个阶段，形式化验证一直在填补上一层留下的信任裂缝：

- **编译前擦除路线**：阶段 7 `MoonBit` 与阶段 8 `Verus` 在源码层证明无界循环与幽灵数据结构契约，但契约在移交后端编译器（`moonc` 或 `rustc` + `LLVM`）前全部擦除；遇到手写内嵌汇编只能打上 `#[verifier::external_body]` 盲信放行。
- **验证编译器先驱**：2006 年 Xavier Leroy 团队在 `Coq`（今 `Rocq`）中构建了验证 C 编译器 `CompCert`，证明从 Clight 到汇编的每一遍优化保持可观测语义；2014 年 `CakeML` 进一步将函数式语言自举编译至验证过的机器码字节；2018 年起 `Iris`、`RustBelt` 与 `RefinedRust` 用高阶分离逻辑奠定了 `Rust` 所有权与 `unsafe` 指针的形式化语义。
- **`Rattle` 的三位一体汇合**：2026 年 Anthropic 开源研究预览项目 [anthropics/rattle](https://github.com/anthropics/rattle)，把上述三条脉络合流进同一座仓库——用类 `Rust` 系统语言写高性能底层代码（含 `unsafe` 与手写 AVX-512 `asm fn`），在编译器 `MIR` 上生成分离逻辑证明义务交由自研立方类型核 `AnTT` 验算，再通过自验证 O3 后端一路把契约传递至 `x86-model` 上的 Linux ELF 可执行文件字节。

| 子目录 | 核心产物 | 承担职责 |
| :--: | :--: | :--: |
| `antt/` | `antt` 与 `antt-core`（`Rust` 实现） | 谓词化笛卡尔立方类型论证明助手与独立复核极小内核，承载全部契约与定理 |
| `x86-model/` | `x86` 与 `x86-user`（`Lean 4` 与 `AnTT` 双实现） | `x86` 处理器指令/弱内存序/页表/虚拟化模型，以及 `Linux 6.18` 用户态进程系统调用语义 |
| `rattle/` | 自举类 `Rust` 编译器、标准库、`zlib` 与光线追踪器 | `MIR` 操作语义、Polonius 借用消解、自验证 O3 后端（`IsBuiltFrom`）与 `asm fn` 汇编验证 |

## 极小笛卡尔立方证明核 AnTT

### 为什么不直接复用 Lean 而自研 AnTT

`Rattle` 的编译器原型与证明核并没有建立在 `Lean 4` 之上，而是用 `Rust` 从头实现了 `AnTT`（读作 "ant"），原因直指大规模智能体协同系统验证的四项工程瓶颈：

- **默认封闭的受控展开与声明级并发缓存**：在传统依赖类型系统中，一个底层定义被意外展开会拖慢所有上游模块的归约并击穿增量缓存。`AnTT` 引入 Gratzer 等人的**受控展开（Controlled Unfolding）**机制——每个定义默认被锁在独立的相位余纤维（`sealed ... Sub ... [Υ ...]`）之后，只有紧贴声明签名下方显式书写 `unfolding f` 才在当前局部打开。由此类型检查可按声明粒度在多线程间完全并行且稳定命中缓存（16 核冷启动约 6 分钟即可检完从 `Lean` 翻译过来的逾 23 万条 `Mathlib` 定理）。
- **无可变证明状态的双向类型项策略**：不同于 `Lean 4` 维护可变子目标栈的脚本式 `by` 块，`AnTT` 中的 `rw`、`simp`、`omega`、`grind` 直接作为双向类型检查器中的语法项（Term）受目标类型驱动合成，消除隐式状态漂移。
- **函数外延性与商类型的原生计算归约**：系统验证频繁断言两个映射、内存视图或指令状态转移函数逐点相等。立方类型论让函数外延性摆脱公理身份，直接化为一行可计算的 $\lambda$ 项。
- **可嵌入的纯 Rust 库架构**：`AnTT` 直接打包为 `Rust` crate，宿主编译器可通过插件接口零进程开销地注入 `MIR` 语法与专用分离逻辑规则。

### 笛卡尔立方类型论核心直觉

在阶段 9 的 `Lean 4` 中，相等类型 `a = b` 是只有一个构造子 `Eq.refl : a = a` 的归纳类型，本身携带零几何结构；一旦要证明两个不同写法的函数 `f` 和 `g` 在逐点相等 `(x : A) → f x = g x` 时满足 `f = g`，就必须调用破坏封闭计算归约的商公理。

`AnTT` 实现的**笛卡尔立方类型论（Cartesian Cubical Type Theory，源自 `cooltt` 与 Angiuli 等人工作）**换了一个几何视角：内置一个抽象**单位区间 `𝕀`**（拥有左端点 `0`、右端点 `1` 以及区间维度变量 `i, j : 𝕀`），把**“`a` 与 `b` 相等（记作 `a ≡ b`）”直接定义为一条从 `0` 走到 `1` 的连续路径函数**：

```antt
abbrev pub Path {ℓ} : (A : Type ℓ) → A → A → Type ℓ
Path A a b = (i : 𝕀) → A [ i = 0 ↦ a | i = 1 ↦ b ]
```

方括号 `[ i = 0 ↦ a | i = 1 ↦ b ]` 称为**扩展类型（Extension Type）的面约束（Face Constraint）**：任何类型为 `a ≡ b` 的证明项 `p`，本质上就是一个吃进维度 `i : 𝕀` 的函数，且在编译期严格满足将 `i` 代入 `0` 时按定义归约为 `a`、代入 `1` 时按定义归约为 `b`。

这一定义瞬间让原本需要公理或复杂归纳消去器的等式操作全部退化为普通函数运算：

| 等式概念 | `Lean 4` 机制 | `AnTT` 笛卡尔立方定义 | 为何能直接计算 |
| :--: | :--: | :--: | :--: |
| 自反律 `a ≡ a` | 归纳构造子 `Eq.refl` | `refl = λ _. a` | 常函数在 `i = 0` 与 `i = 1` 处均为 `a` |
| 同余映射 `f x ≡ f y` | `congrArg` 模式匹配 | `ap f p = λ i. f (p i)` | `i = 0` 得 `f (p 0) = f x`，`i = 1` 得 `f (p 1) = f y` |
| 函数外延性 `f ≡ g` | 依赖 `Quot.sound` 公理 | `λ i x. h x i` | 交换参数次序：`i = 0` 为 `λ x. f x ≡ f`，`i = 1` 为 `λ x. g x ≡ g`，**零公理** |
| 路径串联 `p ∙ q` | `Eq.trans` 归纳消去 | `λ i. hcom 0 1 (p i) [ i = 0 ↦ _. a \| i = 1 ↦ j. q j ]` | 齐次复合算子 `hcom` 把底边 `p` 与右边墙 `q` 补齐成实心正方形顶盖 |
| 路径反转 `sym p` | `Eq.symm` 归纳消去 | `λ i. hcom 0 1 a [ i = 0 ↦ j. p j \| i = 1 ↦ _. a ]` | 同一 `hcom` 空心盒补盖算子将左墙 `p` 投影至反向顶边 |

### 双内核终审机制与语法对照

为严守德布鲁因准则，`AnTT` 剥离了 41 万行繁饰器（Elaborator），将所有构造完毕的核心证明项交给无元变量、仅含消去器的独立极小内核复核，并同时配备两套内核实现：

- **高速主核（`kernels/judge`，约 1.7 万行 Rust）**：`antt check` 默认调用，内置自定义堆与字节码编译解释器以加速长计算归约。
- **独立复核慢速核（`kernels/proved`，由 `antt-core` 默认调用）**：完全绕开繁饰器与会话缓存，直接重检磁盘上的 `.oantt` 核心项并打印目标定理的完整展开签名与全部传递依赖公理；其核心推理规则经 `Charon + Aeneas` 提取至 `Lean` 完成了无公理模型一致性证明（证明其规则本身不会导出空类型 `⊥`，外围约 1,586 行驱动代码仍属未证 TCB）。

从 `Lean 4` 切换到 `AnTT` 的常用语法映射如下：

| 语义 | `Lean 4` 写法 | `AnTT` 写法 | 关键差异说明 |
| :--: | :--: | :--: | :--: |
| 导入符号 | `import Specs` | `from lab10.Specs use Sem` | 必须带当前库名 `lab10.` 前缀，未使用的导入会告警 |
| 公开函数或定理 | `def f (x : Nat) : Nat := ...` | `pub f : ℕ → ℕ` 换行写子句 `f x = ...` | 签名与实现分行书写；不设独立 `Prop` 宇宙，命题即 `Type 0` |
| 匿名函数与全称类型 | `fun x => e` / `∀ (x : A), B` | `λ x. e` / `(x : A) → B` | 统一使用 `λ` + 点号与依赖箭头 |
| 展开受保护定义 | `simp [double]` | 签名正下方写 `unfolding double` | 未写 `unfolding` 时普通定义对归约器完全不透明（`abbrev` 除外） |
| 相等、自反、对称、传递 | `=`、`rfl`、`Eq.symm`、`Eq.trans` | `≡`、`refl`、`sym`、`∙` | 导入时中缀运算符写作 `from std.Path use ◌≡◌, ◌∙◌` |
| 待填证明占位洞 | `sorry` | `?hole_name`（配 `--allow-holes`） | 正式验收 `antt check` 要求零洞（`0 with holes`）才返回 `0` |

无剧透最小完整示例（对应 [antt/src/Example.antt](antt/src/Example.antt)）：

```antt
from std.Nat use ℕ, ◌+◌
from std.Path use ◌≡◌, refl, sym, ◌∙◌

pub double : ℕ → ℕ
double n = n + n

pub example_controlled_unfold : double 3 ≡ 6
unfolding double
example_controlled_unfold = refl

pub example_path_chain : {A : Type 0} {a b c : A} → a ≡ b → c ≡ b → a ≡ c
example_path_chain p q = p ∙ sym q
```

## x86-model 处理器与 Linux 进程模型深度拆解

### 究竟建模了多少 x86 指令集与系统架构

一个最核心的追问是：`Rattle` 底层的 `x86-model` 到底只是几十条整数指令的玩具子集，还是完整的现代 `x86` 处理器模型？

答案是后者——它是目前公开工业界覆盖最广的可执行 `x86` 形式化操作语义模型之一，采用 `Lean 4` 与 `AnTT` 双语同步构建，内部切为上下两层：

1. **裸机硬件层 `x86/`**：
   - **运行模式与控制流**：完整覆盖 64 位长模式、兼容模式、32 位保护模式、虚拟 8086 模式与实模式；包含全部页表层级转换、内存保护键（PKRU）、线性地址掩码（Intel LAM / AMD UAI）、地址空间隔离（LASS）、CET 影子栈控制流强制、x2APIC 中断控制器与 Intel FRED 事件投递。
   - **指令集广度**：绝非只支持基础算术，用户态指令一路覆盖至 **SSE / AVX / AVX2 / AVX-512 / AVX10.2、APX 与 AMX 矩阵扩展**，甚至建模了 **Intel VMX（含 EPT 二级页表）与 AMD SVM（含 NPT 嵌套页表）** 硬件虚拟化指令！
   - **弱内存序**：实现了非确定性的 **x86-TSO** 写缓冲（Store Buffer）、访存撕裂（Tearing）与指令预取语义。
   - **明确划为 `Stuck`（未建模停滞）的边界**：非 Write-Back 普通内存的设备寄存器映射（MMIO）、关闭 CPU 缓存（`CR0.CD` / `INVD`）、硬件事务内存（TSX）、机密计算飞地（SGX / TDX / SMM）、Key Locker 与 MPX 等偏门特性。
2. **Linux 用户态进程层 `x86-user/`**：
   - 在 `x86` 指令与内存树之上抽换掉裸机物理页表与硬件中断，改由理想化的 **`Linux 6.18` 内核状态机（`Linux.kernel`）** 在 `syscall`、缺页异常与信号投递处接管。
   - 精细刻画了多线程地址空间（`mmap` / `mremap` / `munmap` / `madvise` / 按需栈增长）、线程克隆与退出（`clone` / `futex` / `exit_group`）、文件描述符表并发分配竞争、`epoll` / `poll` / `signalfd` 以及异步信号中断系统调用后的 `ERESTARTSYS` 重启语义，外部环境交互统一抽象为 I/O 自动机 `World`。

### 如何验证模型与真实硅片及 Linux 一致

**物理硅片和生产级 Linux C 内核不是数学公式，因此任何形式模型与真实硬件的吻合度都只能被测试（Tested），不可能被数学证明（Not Proved）。** `x86-model` 通过两套硬核工程手段建立高置信度：

- **直接把未经修改的真实系统软件放到形式模型解释器 `x86-run` 上跑通**：
  - 在裸机 `x86` 模型上，从硬件 Reset 起在 4 颗虚拟核心上耗费 5,200 万步**完整冷启动真实的 `Linux 7.0` 内核进入交互 Shell**，还能在模型里的 KVM 虚拟机中嵌套启动第二个 Linux 内核（4,800 万步）！
  - 在 `x86-user` 进程模型上，直接原样运行 Ubuntu 26.04 官方二进制包：渲染 70 帧 **Doom**（2.5 亿步）、用 **GCC** 编译并运行光线追踪器（2.3 亿步）、带 JIT 编译器与 GC 的 **OpenJDK**（1.5 亿步）、应答 TLS 1.3 的 **nginx**（4,300 万步）、带多线程与 NumPy 的 **CPython**（3.4 亿步），乃至**在 `x86-model` 上运行 `Lean 4` 去检查一段关于 `x86-model` 自身的定理证明（7.2 亿步）**！
- **亿级指令真机芯片模糊差分与双证据剖面（`manual` vs `measured`）**：
  - Intel 与 AMD 官方手册对大量边界标志位留白（如移位超过 1 位后的 `OF` 标志、x87 超出定义域返回值、宽向量访存撕裂点），而真实软件（如 OpenBLAS 循环、Linux 信号栈恢复、Go GC）恰恰依赖芯片实际表现。
  - 团队从 Ubuntu 软件包抽取 **1.04 亿条真实 64 位指令**与 **5,600 万条触发异常的访存指令**，在 Intel（Haswell 至 Sapphire/Emerald Rapids）与 AMD（Zen 1 至 Zen 5）服务器真机上做海量对拍：将严格遵循厂商手册宽泛非确定性的配置定为 `manual`（约 9% 指令允许不止一种结果），而将特定芯片族实测锁定的确定性行为定为 `measured`（不确定比例压降至 0.011% 以下）。
- **单向过近似（One-Sided Simulation）与前置假设**：模型声明“只要未踏入 `Stuck` 且未违背 `A1–A49` 硬件假设与 `U1–U13` 用户态假设，真机的每一次真实运行都对应模型中的某一条合法运行迹”；反之模型允许比特定芯片更宽松的非确定性分支，因此对微架构计时、缓存驻留与推测执行侧信道完全静默。

## Rattle 全栈语义传递链与可信计算基审计

### 五阶段自举与零边界检查代码生成

`Rattle` 编译器自身由 `Rattle` 语言编写，通过五阶段固定日程完成无预编译二进制的源码自举：

1. **Stage 0**：用 `Cargo` 编译 `Rust` 实现的 `AnTT`；
2. **Stage 1**：由 `AnTT` 直接解释运行一套用 `AnTT` 编写的微型 `Rattle` 引导编译器（含未验证的参考前端与经过 `AnTT` 机器证明的简易后端），编译出首个可执行编译器；
3. **Stage 2 → Stage 5**：编译器连续四轮自编译直至产出两版 O3 自举二进制，且 Stage 4 与 Stage 5 的输出必须**逐字节完全一致（byte-for-byte identical）**。

在业务代码层（见 [snippets/rattle_exhibits.rt](snippets/rattle_exhibits.rt)），`Vec::at` 利用 `requires { index < length self.now }` 强制每个调用点在编译期向 `AnTT` 交出下标不越界证明；同时 `Rattle` 的 `MIR` 分离逻辑并不会跳过 `unsafe` 块，而是连同 `unsafe { &*self.buffer.as_ptr().add(index) }` 的指针有效性一并验证。于是进入 O3 后端生成的 `x86-64` 机器码时，常规切片索引必须携带的 `cmp` + `jae` + `panic_bounds_check` 被彻底抹除，只剩一条纯粹的内存加载指令与 `ret`。

### 自验证后端主定理与内嵌汇编三方汇合

`MIR` 契约证完后，如何跨越编译器后端与手写汇编这两道鸿沟？

- **自验证 O3 后端（`IsBuiltFrom` 与 `IsCompiledFrom`）**：后端在将 `MIR` 经寄存器分配与指令调度降级为 ELF 字节序列 `bytes : List ℕ` 时，其自身源码在 `AnTT` 中证出了精化主定理 `IsBuiltFrom`——只要输入 `MIR` 封闭无故障，在未遭外部 `SIGKILL` 击杀的公平运行下，目标 ELF 进程在 `x86-user` 模型上的每一条系统调用请求/应答序列及退出状态均与 `MIR` 严格对应。**关键细节**：主定理显式允许可执行文件在任意函数调用处因栈空间耗尽触发 `SIGTRAP` 中止（栈溢出被视作合法终止分支），这意味着“一启动就立刻爆栈的程序”在数学上依然满足后端定理，必须真实运行一次以确认其正常推进！
- **手写 AVX-512 `asm fn` 的三方路径汇合**：在验证版 `zlib`（解压吞吐约为未验证 C 库 `libdeflate` 的 1.5 倍）中，6 个热点内核直接用 `asm fn` 编写了 AVX-512 指令（如 `vpermb`、`vpmullq`、`vmovdqu64`）。不同于 `Verus` 的 `external_body` 盲信跳过，`Rattle` 要求每个 `asm fn` 同时具备**同一份函数契约**、**一等 `AnTT` 指令列表 `machine_code [...]`** 与**一段普通 `Rattle` 参考函数体**，并在 `AnTT` 中构建孪生纯函数 `twin`：
  1. 在 `x86-model` 子状态机上逐步符号执行 `machine_code`，证出机器指令语义 `asm_elf ≡ twin`（`Implements`）；
  2. 在 `MIR` 语义上证出 `Rattle` 参考体 `ref_mir ≡ twin`；
  3. 经立方路径反演与复合 `asm_elf ≡ twin ≡ ref_mir ≡ spec`，调用方只需面对函数契约，最终链接进 AVX-512 机器码的 ELF 二进制依然完整处于顶层正确性定理保护之下！

### 全栈可信计算基精确审计清单

读懂 `Rattle` 的最高标志，是不被“端到端机器码验证”的光环迷惑，能照着官方 `THREAT_MODEL.md` 精确切分每一块组件究竟**由 `AnTT` 兜底（不在 TCB）**还是**必须无条件信任（在 TCB）**：

| 架构组件或边界 | 信任分类 | 一手原因与失守后果 |
| :--: | :--: | :--: |
| Polonius 借用检查器 | **不在 TCB**（`AnTT` 验算） | 仅负责自动生成常规所有权证明项，若写错生成的项会被 `AnTT` 内核直接拒签 |
| `MIR` 证明义务与策略生成器 | **不在 TCB**（`AnTT` 验算） | 产出的分离逻辑证明项全量经 `AnTT` 内核复核 |
| 自验证 O3 后端代码生成器 | **不在 TCB**（`AnTT` 验算） | 受 `IsBuiltFrom` / `IsCompiledFrom` 定理约束（AI 红队审计未在无 FFI 后端发现单起误编译） |
| 手写 `asm fn` 内嵌汇编指令体 | **不在 TCB**（`AnTT` 验算） | 作为 `AnTT` 指令列表在 `x86-model` 上证出 `Implements`，写错一条寄存器或偏移即证败 |
| 表层语法转 `MIR` 的前端 | **核心 TCB** | 表层语言无形式语义，证明只针对产出的 `MIR`；前端已发现多起方法解析误编仍通过证明的案例 |
| `MIR` 语义与主定理陈述本身 | **核心 TCB** | 若 `MIR` 语义、标准库契约或 `IsCompiledFrom` 定理陈述写漏写错，证明将保错命题 |
| `AnTT` 内核、繁饰器与磁盘缓存 | **核心 TCB** | 繁饰器决定文本翻译成哪条命题；脏 `.oantt` 缓存曾导致伪命题放行（正式终审须清空缓存跑 `antt-core`） |
| `x86-model` 与 `Linux 6.18` 模型 | **核心 TCB** | 与真实 CPU 及 Linux 内核的一致性仅靠测试与模糊对拍，且 `Lean` 版与 `AnTT` 版等价性属假设 |
| `rattle` 可执行驱动与 Bazel 构建 | **核心 TCB** | 最终 `rattle` 二进制静态链接了 `Rust` 版 `AnTT` 与 `musl` 且构建时未验自身证明 |
| 外部 C 语言 FFI（`foreign`） | **裸公理 + 丧失 ELF 定理** | 每条外部契约变为 `verdict.axioms` 中的未证公理（一条假公理即摧毁内存安全），且证明仅止于 `MIR` |
| `/proc/self/mem` 与 `uprobe`/调试器 | **环境前置假设（`U2`/`U7`）** | 静态证明不检查文件路径是否软链至 `/proc/self/mem`；一旦自写内存或挂载调试器，全部定理当场失效 |
