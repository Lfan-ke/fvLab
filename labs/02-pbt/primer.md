# 阶段导读

本册是阶段 2 的入门导读，介绍 `Proptest`、`Bolero` 与 `Miri` 的由来、分工、常用写法与常见踩坑。可以先在 `labs/02-pbt` 下运行 `cargo test example` 查看 [src/example.rs](src/example.rs)，再动手完成 [src/task_a.rs](src/task_a.rs)、[src/task_b.rs](src/task_b.rs)、[src/task_c.rs](src/task_c.rs)。

## 历史沿革与当下生态

### 从手写样例到属性测试与缩减

- **手写单元测试的天然盲区**：你写什么输入，程序就只过什么输入；遇到边界偏移、长度截断、大整数回绕，人脑很难穷举奇葩组合。
- **`QuickCheck` 破局**：1999 年 Haskell 社区的 Koen Claessen 与 John Hughes 提出属性测试（Property-Based Testing，PBT）——不再写“输入 A 期望 B”，而是声明“对任意合法输入，某条性质必须成立”，由框架自动批量造样本，并在失败时自动**缩减**（Shrinking）出最小反例。
- **`Hypothesis` 与 `Proptest`**：Python 的 `Hypothesis` 改写了生成器架构，让缩减能力与任意复杂组合子解耦；Rust 社区的 [proptest-rs/proptest](https://github.com/proptest-rs/proptest) 将这套基于值策略（Strategy）的生成与缩减完整引入 Rust，并支持把撞出的回归种子落盘保存。

### 统一前端驱动随机测试与有界验证

工程团队很快面临一个现实问题：随机模糊测试、属性测试与有界模型检验（BMC，如 [model-checking/kani](https://github.com/model-checking/kani)）各写各的入口代码，维护 3 份测试入口极易走偏。

AWS 开源的 [camshaft/bolero](https://github.com/camshaft/bolero) 把入口统一成一套 `bolero::check!` 测试入口：平时用 `cargo test` 跑随机采样，换一条命令即可无缝切到覆盖率引导的 `libFuzzer` / `AFL`，或在后续阶段切换给 `Kani` 做位精确穷举。

### 未定义行为检测与内存借用模型

阶段 1 的 `Z3` 假设公式忠实于代码；但在 Rust 里，一旦你写下 `unsafe`，即使原生 `cargo test` 绿灯全亮，程序仍可能早已踩中未定义行为（UB）——例如在 x86-64 上未对齐读往往被 CPU 悄悄放行，换到 ARM 或开启编译器激进优化后却会直接崩溃或被删掉关键分支。

由 Ralf Jung（`RustBelt` 核心作者）主导推进的 [rust-lang/miri](https://github.com/rust-lang/miri) 是一个直接运行 Rust **MIR 中间表示** 的解释器。它在每次内存访问时严格检查越界、未对齐、未初始化读、数据竞争以及指针别名模型（Stacked Borrows / Tree Borrows）。一旦违背 Rust 语言抽象机规则，哪怕原生执行看似“正常”，`Miri` 也会当场报错。

## 工具分工与核心心智模型

| 工具 | 所属层 | 喂进去什么 | 能抓住什么 | 抓不到什么 |
| :--: | :--: | :--: | :--: | :--: |
| `Proptest` | 属性测试 | 结构化随机策略与性质断言 | 编解码往返失配、长度截断与最小反例缩减 | 未采样的极小概率深层分支与原生静默 UB |
| `Bolero` | 统一测试入口 | `TypeGenerator` 类型与性质闭包 | 一份入口兼顾随机测试、Fuzz 与后续 `Kani` 接入 | 本身不替代底层引擎，保障上限随后端而变 |
| `Miri` | MIR 解释器 | 具体测试用例（尤其 `unsafe`） | 越界、未对齐、悬垂、双重可变引用别名 UB | 只能验实际走到的具体路径，不枚举全部输入 |

### 为什么原生通过不代表没有未定义行为

处理器硬件比编程语言抽象机宽容得多。以 4 字节未对齐读取为例：

- 在 x86-64 的 `--release` 或关闭调试检查的构建中，从奇数偏移解引用 `*const u32` 硬件经常帮你默默拼出来（新版 `rustc` 的 debug 模式虽已能拦截部分对齐违例，但仍抓不到 `C2` 这类 Stacked Borrows 借用栈失效）。
- 在 Rust 语言抽象机契约里，构造并解引用未对齐指针或重叠 `&mut` 直接构成 UB——编译器有权假设这种情况永不发生并随意重排优化。
- `Miri` 解释执行 MIR 字节码时按抽象机最严标准逐条核验对齐与来源权限，专治这种“现在跑得通、换平台或升级编译器就炸”的隐蔽雷区。

## 基础语法与常用接口速查

### Proptest 常用写法

| 语法元素 | 作用 | 说明 |
| :--: | :--: | :--: |
| `proptest! { #[test] fn name(...) { ... } }` | 声明属性测试块 | 默认运行数百组随机样本，失败自动缩减 |
| `x in any::<u8>()` | 基础类型全范围策略 | 覆盖 `0..=255` |
| `xs in prop::collection::vec(any::<u8>(), 0..=600)` | 变长集合策略 | 长度与元素都会参与缩减 |
| `prop_assert!(cond)` / `prop_assert_eq!(a, b)` | 属性断言宏 | 失败后触发缩减而非立刻中断打印巨型输入 |
| `prop_assume!(cond)` | 过滤前置条件 | 少量过滤可用，过严会导致大量样本被丢弃 |

### Bolero 常用写法

| 语法元素 | 作用 | 说明 |
| :--: | :--: | :--: |
| `#[derive(bolero::TypeGenerator)]` | 自动派生结构体生成器 | 本阶段用 `#[cfg_attr(not(miri), derive(...))]` 隔离 Miri 构建 |
| `bolero::check!().with_type::<T>().for_each(\|x\| ...)` | 定义统一检查入口 | 同一闭包可切随机、Fuzz 与 `Kani` 后端 |

### Miri 安全原语与运行方式

| 写法 | 语义 | 说明 |
| :--: | :--: | :--: |
| `ptr.cast::<u32>().read_unaligned()` | 显式未对齐读取 | 合法读取任意偏移字节，避免对齐 UB |
| `u32::from_le_bytes(arr)` | 零 `unsafe` 字节拼字 | 优先推荐的安全惯用法 |
| `slice.swap(i, j)` | 零 `unsafe` 元素交换 | 标准库保证不产生重叠 `&mut` |
| `cargo +nightly miri test --test verify` | 启动 MIR 解释执行 | Linux / macOS 原生执行，Windows 自动调用本机或 WSL `miri` |

## 基础小例子

下面是一个完全无关的 16 位位掩码小片段，演示如何用 `Proptest` 检查幂等性，以及如何避开别名 UB：

```rust
fn clear_low_bit(x: u16) -> u16 {
    x & !1u16
}

// 用 Proptest 检验：清理最低位两次与清理一次结果完全一致
proptest! {
    #[test]
    fn toy_idempotent(x in any::<u16>()) {
        prop_assert_eq!(clear_low_bit(clear_low_bit(x)), clear_low_bit(x));
    }
}

// 两个相邻位置互换：不要从同一 &mut [u16] 两次 as_mut_ptr() 后造两个 &mut
fn toy_swap(buf: &mut [u16], i: usize) {
    buf.swap(i, i + 1);
}
```

## 新手常见踩坑点

- **把 `unwrap` / `assert_eq!` 误写进 `proptest!`**：虽然也能失败触发缩减，但推荐统一用 `prop_assert!` 与 `prop_assert_eq!`，报错输出更清晰。
- **`align_range` 忘了检查 `is_power_of_two()`**：`0` 与 `3` 都会让 `!(page_size - 1)` 掩码失效，返回垃圾对齐结果。
- **加法顺序导致 `u64::MAX` 回绕**：计算 `(addr + len + page_size - 1)` 时，哪怕最终结果溢出了，`wrapping_add` 也会静默回绕出看起来“合法”的小数，必须用 `checked_add` 逐段检查。
- **同时存在两个重叠 `&mut`**：在 Stacked Borrows 下，从同一切片两次调用 `as_mut_ptr()` 后各自转 `&mut u64`，第二个指针的构造会直接使第一个 `&mut` 的借用权限失效。
- **跨平台运行 Miri**：`miri` 依赖 Rust `nightly` 工具链（`rustup toolchain install nightly --component miri`）。`python fvlab.py check 02-pbt` 会优先检测并调用本机原生 `cargo +nightly miri`（Linux、macOS 与装好组件的 Windows 均可直接运行）；在仅于 WSL 中安装 `miri` 的 Windows 环境下则自动转入 WSL（将构建目录指向 `/tmp/fvlab-02-pbt-miri` 避开跨盘慢 I/O）。
- **关于 `proptest-regressions/`**：失败缩减后 `Proptest` 会生成回归种子目录，本仓 `.gitignore` 已自动忽略，避免脏提交。

## 进入实战

读完本册后，运行 `python fvlab.py task 02-pbt` 或直接打开 [guide.md](guide.md) 查看 3 组任务的具体要求与作答位置。
