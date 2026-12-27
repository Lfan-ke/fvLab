# 无界演绎验证与幽灵状态导读

本册是进入阶段 8 实战前的零基础导读，依次梳理 `Verus` 的由来与线性幽灵体系、`spec`/`proof`/`exec` 三态严格分层、`old`/`final` 可变引用帧条件，以及用 `#[verifier::external_body]` 包裹 `core::arch::asm!` 内嵌汇编时的真实可信计算基（TCB）边界。

## 历史演进与生态定位

### 从内存安全语言到全功能正确性证明

Rust 编译器自身的借用检查器能在零运行时开销下消灭悬垂指针与数据竞争，但它**只管内存生命周期，不管功能与算术正确性**：数组下标写偏一位、环形缓冲跨尾没折返、二分中点加法溢出、或者异步刷盘误清了相邻状态字段，标准 `rustc` 一律放行。

阶段 3 的 `Kani` 用有界展开在 `PIPE_CAP = 4` 小规模内做到了位精确穷举，却跨不过无界循环与百万级大缓冲区；阶段 7 的 `MoonBit` 展示了经 `Why3` 生成验证条件的无界演绎验证，但在系统内核主力语言 Rust 中，如何直接利用**所有权与唯一可变借用 `&mut T`** 来简化高难度指针别名推理？

这正是卡内基梅隆大学、微软研究院与密歇根大学等团队联合开源 [`Verus`](https://github.com/verus-lang/verus)（SOSP / OSDI 系列操作系统验证项目如 `Atmosphere`、`VeriSMo`、`Asterinas` 页面分配器验证的主力底座）的核心突破：**既然 Rust 借用检查已经静态保证了 `&mut KernelRing` 绝不与外界指针发生别名重叠，验证器就无需像传统 C 语言分离逻辑那样每次写内存都证几百行“两指针不重叠”，可直接把可变借用视作纯数学值变换！**

### 三种模式与线性幽灵擦除架构

`Verus` 在 `verus! { ... }` 宏块内将所有代码与变量严格划分为三种模式，并在传给 `rustc` + `LLVM` 生成最终机器码前将前两种彻底擦除：

| 代码模式 | 关键字标记 | 整数默认语义 | 运行时开销 | 核心职责 |
| :--: | :--: | :--: | :--: | :--: |
| 规格模式 | `spec fn`、`Ghost<T>` | 无界数学整数 `int` / `nat`（永不溢出） | 零字节、零指令（擦除） | 定义数据结构良构不变量、抽象序列视图 `Seq<T>` 与前后置命题 |
| 证明模式 | `proof fn`、`proof { ... }` | 无界数学整数 `int` / `nat` | 零字节、零指令（擦除） | 书写辅助断言 `assert`、触发外延相等 `=~=` 与数学归纳引理 |
| 执行模式 | 普通 `fn`（默认 `exec`） | 严格机器整数 `usize`/`u64`（强制防溢出） | 真实编译为原生机器码 | 线上实际运行的系统业务代码 |

内部降级流水线为：Rust 语法树 → `VIR`（Verification IR） → `AIR`（Assertion IR） → `Z3` 求解；一旦 `Z3` 全绿，`verus --compile` 自动擦尽所有 `spec` 与 `proof` 节点，调用 `rustc` 产出零额外开销的 ELF / PE 原生可执行文件。

### 与有界模型检验及前置阶段的对照

把阶段 3 `Kani`、阶段 7 `MoonBit` 与阶段 8 `Verus` 并排放在一起，演进脉络一目了然：

| 对比维度 | 阶段 3 `Kani` | 阶段 7 `MoonBit` | 阶段 8 `Verus` |
| :--: | :--: | :--: | :--: |
| 循环与容量规模 | 有界常数 `#[kani::unwind(k)]` | 无界 `proof_invariant` | 无界 `invariant` + 强制 `decreases` |
| 机器整数溢出检查 | 默认位精确全查 | 默认前奏忽略，需挂机器整数前奏 | **`exec` 模式默认全查，`spec` 域自动抬升为无界 `int`** |
| 复杂结构体抽象 | 直接展开底层物理内存 | 基础谓词与数组下标 | **`View`（`ring@`）把物理折返缓冲投影为纯数学 `Seq<T>`** |
| 内嵌汇编 `asm!` | 不支持（直接拒编或假桩） | 无内联汇编 | **`#[verifier::external_body]` 划定契约桩（内部汇编属 TCB）** |

## 核心推理模型

### 幽灵规格域与机器执行域的双层边界

初写 `Verus` 最爽也最容易愣住的一条铁律是：**`exec` 代码里写 `+` 会做机器字溢出检查，而一旦踏进 `requires`、`ensures`、`invariant` 或 `spec fn`，所有算术运算符会自动抬升到无限精度的数学整数 `int` 域！**

- 在 `exec` 函数体里写 `let mid = (lo + hi) / 2;`，`Verus` 当场报错 `possible arithmetic underflow/overflow`——从根源上封死了阶段 7 默认前奏里的“证明假绿”。
- 在 `ensures` 里写 `parts.0 + parts.1 == va`，`+` 自动在无界 `int` 上求值，用来表达纯粹的数学守恒关系而无需担心契约自身溢出。
- 切片 `&[u64]` 与动态数组 `Vec<u8>` 通过后缀 `@`（调用 `View::view`）一键投影为幽灵数学序列 `Seq<u64>` 与 `Seq<u8>`，其下标类型是数学 `int`（例如 `v@[idx as int]`）。

### 可变引用前后态与显式帧条件

为什么模块单测全过，两个模块拼在一起集成却莫名其妙崩掉？系统软件里最隐蔽的祸根就是**跨状态静默污染**（修改缓冲区时顺手改脏了相邻标志位或配额字段）。

`Verus` 对可变借用参数 `ring: &mut KernelRing` 采用极其清晰的**前后态显式命名**（新版可变引用模型）：

- **`old(ring)`**：函数刚进入时的旧快照。
- **`final(ring)`**：函数返回（可变借用结束）时的新状态。

模块化验证有一条冷酷原则：**调用方只读被调函数的 `ensures` 合同，绝不偷看被调函数的函数体实现**。假如 `KernelRing` 里有一个与读写数据无关的字段 `pub quota_tag: u64`，哪怕 `ring_pop` 的函数体一行都没碰 `quota_tag`，只要 `ring_pop` 的 `ensures` 漏写了下面这行**帧条件**（Frame Condition）：

```rust
final(ring).quota_tag == old(ring).quota_tag,
```

上层调用者在调完 `ring_pop` 后就彻底丧失了关于 `ring.quota_tag` 的一切记忆，任何依赖 `quota_tag` 不变的后续证明都会当场碎裂！

### 外部信任体与内嵌汇编边界

操作系统内核避不开 `core::arch::asm!`（页表基址掩码、`invlpg`、`rdtsc`、`cmpxchg`）。由于 `Verus` 的 `VIR` 建模在机器指令集之上，直接把 `core::arch::asm!` 裸写在受验函数里无法转换为 SMT 公式。

标准工程解法是给极小的汇编原语函数打上 `#[verifier::external_body]`：

1. **对上层调用者**：该函数像普通已验证函数一样提供严格的 `requires` 与 `ensures` 契约，上层页表管理代码在此契约之上继续做 100% 严密的数学推理（零 `unsafe` 传染）。
2. **对证明器内核**：`Verus` **彻底跳过该函数的函数体**，无条件相信人类作者写在头顶的 `ensures`。
3. **直面 TCB 真相**：假如你在 `#[verifier::external_body]` 头顶承诺“按 4KB 对齐（`aligned % 4096 == 0`）”，手底下却把汇编误写成了 2KB 掩码 `"and {out}, -2048"`，**`Verus` 依然会打出 `0 errors` 全绿通过**！唯有靠真实机器码差分运行（`verus --compile`）——或者像阶段 10 `Rattle` 那样在编译器内部引入完整的 `x86-model` 机器语义——才能把最后一公里的内嵌汇编也关进数学笼子。

## 基础语法与常用原语速查

### 宏包裹与三种函数模式

所有受 `Verus` 检查的定义均包裹在 `verus! { ... }` 内，支持具名返回值 `(res: T)` 供 `ensures` 直接引用：

```rust
use vstd::prelude::*;

verus! {

pub open spec fn in_bounds_spec(x: int, hi: int) -> bool {
    0 <= x < hi
}

pub proof fn lemma_double_nonneg(n: int)
    requires n >= 0,
    ensures n + n >= 0,
{
}

pub fn checked_next(x: usize, cap: usize) -> (next: usize)
    requires
        cap > 0,
        x < cap,
    ensures
        in_bounds_spec(next as int, cap as int),
{
    if x + 1 == cap { 0 } else { x + 1 }
}

} // verus!
```

`open spec fn` 表示对模块外公开规格函数体定义（类似透明内联谓词）；`&&&` 是 `Verus` 专用的前置合取前缀语法，当某条子条件证败时能把报错光标精确指到对应的那一行。

### 幽灵整数与抽象序列视图

`vstd::seq::Seq<T>` 是证明无界数组与缓冲区的核心瑞士军刀：

| 语法写法 | 含义说明 |
| :--: | :--: |
| `v@` | 取切片 `&[T]` 或 `Vec<T>` 对应的幽灵序列 `Seq<T>` |
| `s.len()` | 序列长度（类型为非负数学整数 `nat`） |
| `s[i]` | 取数学下标 `i: int` 处的元素 |
| `s.push(val)` | 返回尾部追加 `val` 后的新数学序列 |
| `s.subrange(start, end)` | 取左闭右开子序列 `[start, end)`（出队即 `s.subrange(1, s.len() as int)`） |
| `seq![a, b]` | 构造字面量幽灵序列 |
| `s1 =~= s2` | **外延相等**：提示 `Z3` 按“长度相等且任意下标 `i` 元素相等”证两序列相同 |

### 循环不变量与终止度量

`Verus` 默认要求验证**全正确性（含必然终止）**，每个 `while` 循环都必须附带 `invariant` 与良基递减量 `decreases`：

```rust
while lo < hi
    invariant
        0 <= lo <= hi <= v@.len(),
        is_sorted_u64(v@),
        forall|k: int| 0 <= k < lo ==> v@[k] < key,
        forall|k: int| hi <= k < v@.len() ==> key < v@[k],
    decreases hi - lo,
{
    ...
}
```

### 外延相等与内嵌证明块

在 `exec` 函数更新完物理 `Vec` 字段后，有时 `Z3` 不会自动展开两棵复杂 `Seq::new(...)` 序列是否逐项相等。只需在返回前插入两行零开销 `proof` 块推一把外延相等触发器即可秒过：

```rust
ring.buf.set(slot, byte);
ring.len = ring.len + 1;
proof {
    assert(ring@ =~= old(ring)@.push(byte));
}
```

## 常见踩坑清单

- **可变引用 `ensures` 里裸写参数名 `ring.field`**：新版 `Verus` 强制消除歧义，进入前状态一律写 `old(ring).field`，返回时状态一律写 `final(ring).field`（而在 `exec` 函数体内部的 `proof { ... }` 块里，当前变量直接写 `ring@`，进入前快照写 `old(ring)@`）。
- **以为 `while` 循环会自动记住函数的 `requires`**：`Verus` 把循环体切成了独立验证单元，若循环内用到了 `is_sorted_u64(v@)` 或参数上界 `n <= 1_000_000`，**必须把该前提原样写进 `invariant` 块**！
- **有序规格写成相邻项 `s[i] <= s[i + 1]`**：相邻项不具备直接跨距传递性，`Z3` 无法一步推出 `s[k] <= s[mid]`（$k < \text{mid}$）。定义有序序列一律写成成对量词 `forall|i: int, j: int| 0 <= i < j < s.len() ==> s[i] <= s[j]`。
- **漏写 `=~=` 外延相等断言**：证明 `Seq`、`Set` 或 `Map` 相等时，在 `ensures` 和关键修改点后的 `proof { assert(a =~= b); }` 中优先使用 `=~=` 而非普通 `==`。
- **修改 `Vec` 元素写了 `ring.buf[slot] = byte`**：`Verus` 对 `Vec` 下标赋值的受支持标准写法是 `ring.buf.set(slot, byte);`。

## 进入实验

先在「3 示例」页签阅读 [src/example.rs](src/example.rs)，再切至「2 题目」按 [guide.md](guide.md) 依次完成 [src/task_a.rs](src/task_a.rs)、[src/task_b.rs](src/task_b.rs) 与 [src/task_c.rs](src/task_c.rs) 中的 6 道子题。
