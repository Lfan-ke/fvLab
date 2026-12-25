# 阶段导读

本册是阶段 3 的入门导读，系统梳理有界模型检验的由来、`CBMC` 与 `Kani` 的底层编译流水线、核心语法原语以及展开深度陷阱。动手前可先阅读或运行 [src/example.rs](src/example.rs) 与 [c/example.c](c/example.c)，再依次完成 [src/task_a.rs](src/task_a.rs)、[c/task_b.c](c/task_b.c) 与 [src/task_c.rs](src/task_c.rs)。

## 历史沿革与当下生态

### 从经典模型检验到有界展开

- **状态空间爆炸的瓶颈**：1981 年 Edmund Clarke、Allen Emerson 与 Joseph Sifakis 分别独立提出模型检验（2007 年图灵奖），早期依靠显式状态图搜索或二元决策图（BDD）计算无限步可达不动点。一旦面对包含 32/64 位整数运算、指针偏移与数组的真实系统源码，BDD 规模往往瞬间失控。
- **有界模型检验破局**：1999 年 Armin Biere、Alessandro Cimatti、Edmund Clarke 与 Yunshan Zhu 提出有界模型检验（Bounded Model Checking，BMC）——不再强求一次性算出无限步不动点，而是将程序执行**展开有限的 $k$ 步**，直接编码成命题逻辑可满足性（SAT）问题。凭借现代 CDCL SAT 求解器（如 MiniSat、`CaDiCaL`、`Kissat`）的爆发式进步，百万级布尔子句也能在数秒内判定。

### CBMC 与 C 源码级验证底座

2001 年起，Daniel Kroening（CMU / 牛津大学）创立了 [diffblue/cbmc](https://github.com/diffblue/cbmc)（C Bounded Model Checker）。它直接接管 ANSI-C 源码，编译为平台精确的中间控制流表示 **GOTO-program**，自动插入数组越界、空指针/悬垂指针、有符号与无符号整数溢出及除零检查，在 Linux 内核驱动、嵌入式固件与密码库验证中成为事实标准底座。

### Kani 与 Rust 系统生态落地

手工把 Rust 代码改写成阶段 1 的 `Z3` 公式既繁琐又容易失真；阶段 2 的 `Proptest` 靠随机采样容易漏掉深层魔数分支，`Miri` 虽懂 Rust 内存抽象机却只跑测试喂进去的**单条具体路径**。

AWS 形式化验证团队开源的 [model-checking/kani](https://github.com/model-checking/kani) 把 `rustc` 前端与 `CBMC` 后端直接焊在了一起：利用专用 `kani-compiler` 读取带完整类型与布局语义的 **Rust MIR**，将其直接翻译成 `CBMC` 的 GOTO-program，再交由底层 SAT 求解器做位精确穷举。如今 AWS Firecracker 虚拟化监控器、`s2n-quic` 协议栈以及 Rust 标准库 `core` 的诸多 `unsafe` 模块都在持续运行 `Kani` 门禁。

## 工具分工与核心心智模型

| 工具 | 输入形态 | 探索方式 | 核心强项 | 能力边界 |
| :--: | :--: | :--: | :--: | :--: |
| `Z3` | 手写逻辑/位向量公式 | 全定义域符号求解 | 纯数学表达灵活，秒级做跨端规约等价反证 | 需人工或前端把源码翻译为公式 |
| `Proptest` / `Miri` | 真实 Rust 源码 | 随机采样 / 单路径解释 | 零展开负担，精确定位 Stacked Borrows UB | 漏检低概率魔数或跨多步才触发的回绕路径 |
| `CBMC` | 真实 C 源码 | 展开 $k$ 步转 SSA + SAT | 原生支持 C 指针模型、位运算与溢出自动插桩 | 受展开上界 $k$ 约束，大循环需控规模 |
| `Kani` | 真实 Rust 源码 | MIR → GOTO → `CBMC` | 直接穷举 Rust 结构体、枚举、`unsafe` 与跨实现等价 | 同样是有界证明；无界循环归纳需后续契约工具 |

### 源码是怎么自动变成布尔公式的

当你运行 `cbmc` 或 `cargo kani` 时，工具链在后台依次完成四步自动编译：

1. **循环展开**：把代码里的 `while (cond) { body; }` 复制展开成有限层嵌套的 `if (cond) { body; if (cond) { ... } }`，消除控制流回边。
2. **单静态赋值**：每次给变量赋新值都生成带新版本号的符号（例如 `pos_1 = pos_0 + 1`），`if / else` 汇合点自动变成条件选择表达式 `pos_3 = flag ? pos_1 : pos_2`（正是阶段 1 你手写过的 `If(flag, pos_1, pos_2)`）。
3. **安全属性插桩**：除了你手写的 `assert!` / `assert(...)`，编译器自动在每次数组下标访问、算术加减乘除、指针解引用处插入隐式安全断言。
4. **位爆破与反证求解**：把所有定长整数与内存字节拆成布尔电路，向 SAT 求解器询问“是否存在一组符号输入让**任意一条断言失败**”：
   - 返回 **`SAT`**：当场还原出精确到每一拍变量取值的具体反例执行迹（Counterexample Trace）。
   - 返回 **`UNSAT`**：证明在当前展开上界内，**全输入空间**（哪怕是 $2^{64}$ 种组合）绝无任何一条路径能触发崩溃、溢出或断言违例。

### 展开上界与浅展开假绿陷阱

有界模型检验最容易踩的认知陷阱，是**把循环展开得太浅却以为证明通过了**：

- 假设一个容量为 `4` 的环形缓冲区，只有经历“连续写满 4 次 → 读出 1 次 → 第 5 次写入跨回绕”（累计第 6 步操作）才会踩中 `slots[4]` 越界。
- 如果你的验证桩只跑 4 步，或者在 `CBMC` 里传了 `--unwind 4` **却没加 `--unwinding-assertions`**，超出 4 步的路径会被直接截断丢弃，工具会输出极具欺骗性的 `VERIFICATION SUCCESSFUL`（**浅展开假绿**）。
- 开启**展开完备性断言**（`Kani` 默认强制开启，`CBMC` 通过 `--unwinding-assertions` 开启）后，工具会在最后一层展开末尾额外插入一条 `assert(!loop_cond)`：
  - **黄金法则**：若某个循环在合法前置条件下最多执行 **$N$ 次**循环体，展开参数必须至少设为 **$N + 1$**（前 $N$ 次执行循环体，第 $N + 1$ 次确认循环条件已变为假）。
  - 一旦 `unwind` 给小了，工具会立即报 `unwinding assertion loop` 失败，宁可报错提示你调大上界，也绝不放过潜在深层漏洞。至于如何彻底摆脱常数 $k$、对任意长度 $N$ 一次性完成无界证明，我们将在阶段 7（`MoonBit` 源码契约）与阶段 8（`Verus` 循环不变量）接力解决。

## 基础语法与常用接口速查

### Kani 常用属性与原语

| 语法元素 | 作用 | 说明 |
| :--: | :--: | :--: |
| `#[cfg(kani)]` | 条件编译隔离 | `kani` 库仅在验证编译器下注入，必须用该属性包裹证明模块，保证常规 `cargo test` 正常编译 |
| `#[kani::proof]` | 标记有界验证入口 | 类似 `#[test]`，每个入口独立编译成一份 GOTO 程序求解 |
| `#[kani::unwind(N)]` | 设置循环展开上界 | 若循环最多迭代 $k$ 次，此处必须至少填 $k + 1$ |
| `let x: u32 = kani::any();` | 生成全定义域符号值 | 覆盖该类型全部合法比特组合；自定义类型可实现 `kani::Arbitrary` |
| `kani::assume(cond);` | 施加前置路径约束 | 裁剪掉不满足 `cond` 的输入分支，等价于 `Z3` 的前提假设 |
| `assert!(...)` / `assert_eq!(...)` | 待证性质断言 | 连同源码内置的越界、溢出与 `panic!` 一并接受穷举检验 |
| `cargo kani --harness <名称>` | 定向验证单个证明桩 | 调试单题最快的方式 |

### CBMC 常用原语与命令行标志

| 原语或参数 | 作用 | 说明 |
| :--: | :--: | :--: |
| `uint32_t nondet_u32(void);` | 生成 32 位符号值 | `nondet_` 前缀且**只声明不定义**的函数每次调用返回全新符号值 |
| `__CPROVER_assume(cond);` | 施加前置路径约束 | 过滤非法入参或限定数据结构初始不变量 |
| `assert(cond);` | 待证性质断言 | 需 `#include <assert.h>` |
| `--function <函数名>` | 指定验证入口函数 | 无需写 `main`，可直接对任意 harness 函数启动验证 |
| `--unwind <N>` | 全局循环展开次数 | 最多执行 $k$ 次的循环需传 $k + 1$ |
| `--unwinding-assertions` | 开启展开完备性断言 | **必加参数**，防止循环未展开完就静默截断产生假绿 |
| `--bounds-check` / `--pointer-check` | 内存边界与指针检查 | 自动拦截数组下标越界、空指针与悬垂解引用 |
| `--signed-overflow-check` / `--unsigned-overflow-check` | 整数溢出与回绕检查 | 自动捕获 C 有符号溢出 UB 与无符号意外回绕 |

## 无剧透基础小例子

下面用同一个“两数取平均防溢出”小问题，直观对照 `CBMC` 与 `Kani` 的写法（两者背后走的是同一套 GOTO → SSA → SAT 引擎）：

```c
/* C + CBMC 版本 */
#include <assert.h>
#include <stdint.h>

uint32_t nondet_u32(void);

uint32_t safe_avg_c(uint32_t a, uint32_t b) {
    return (a & b) + ((a ^ b) >> 1);
}

void proof_avg_c(void) {
    uint32_t a = nondet_u32();
    uint32_t b = nondet_u32();
    __CPROVER_assume(a <= b);
    uint32_t m = safe_avg_c(a, b);
    assert(m >= a && m <= b);
}
```

```rust
// Rust + Kani 版本
pub fn safe_avg_rs(a: u32, b: u32) -> u32 {
    (a & b) + ((a ^ b) >> 1)
}

#[cfg(kani)]
mod toy_proofs {
    use super::*;

    #[kani::proof]
    fn proof_avg_rs() {
        let a: u32 = kani::any();
        let b: u32 = kani::any();
        kani::assume(a <= b);
        let m = safe_avg_rs(a, b);
        assert!(m >= a && m <= b);
    }
}
```

## 新手常见踩坑点

- **把 `unwind` 设成循环次数 $N$ 而不是 $N + 1$**：`for _ in 0..6` 跑 6 次循环体，第 7 次才评估循环头退出；写成 `#[kani::unwind(6)]` 或 `--unwind 6 --unwinding-assertions` 一定会触发展开断言失败，正确值是 `7`。
- **`assume` 写错成矛盾条件导致“空真证明”**：如果误写了 `kani::assume(len > 10 && len < 5)`，所有路径在进入 `assert!` 前就全被剪光，任何错误的 `assert!` 都会“零路径失败”而通过。写完 `assume` 务必确认合法输入集合非空。
- **在 BMC 证明桩里乱用动态扩容堆容器**：在 `#[kani::proof]` 里频繁 `Vec::push` 触发 `realloc` 会把内存分配器一并展开成庞大 SAT 子句，耗时从 0.2 秒暴涨到几十秒。在有界模型检验里，优先使用栈上定长小数组（如本关提供的 `PipeRing` 与 `RefFifo`）。
- **忘记给证明模块加 `#[cfg(kani)]`**：标准 `rustc` 里并不存在 `kani::any()`，不加 `#[cfg(kani)]` 会导致本机 `cargo test` 与 IDE `rust-analyzer` 直接报找不到 `kani`。本关 `Cargo.toml` 已配好 `check-cfg = ['cfg(kani)']`，不会产生未知条件告警。
- **C 无符号加法在 `--unsigned-overflow-check` 下直接判错**：在 C 语言标准里 `uint32_t` 回绕虽非 UB，但在内核边界计算（如 `r->len + count > CAP`）中几乎全是严重漏洞；开启 `--unsigned-overflow-check` 后 `CBMC` 会把所有无符号回绕也当作缺陷揪出来，逼你改用减法 `avail = CAP - r->len` 安全比较。
- **跨平台执行说明**：`Kani` 原生运行于 Linux 与 macOS；在 Windows 下执行 `python fvlab.py check 03-bmc`（或在 TUI 按 `r`）会自动调用 WSL 中的 `cbmc` 与 `cargo kani`，并将编译目标目录放到 WSL `/tmp` 固态分区，无需手配跨盘路径。

## 进入实战

读完本册后，切到 TUI 的「2 题目」页签（或打开 [guide.md](guide.md)）查看 3 组任务要求，也可以先在「3 示例」页签对照阅读 `example.rs` 与 `c/example.c`。
