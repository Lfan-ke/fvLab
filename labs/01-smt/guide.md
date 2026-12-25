# SMT 位向量与反证法入门

> 第一次接触 `Z3`、`sat`/`unsat` 或 `MoonBit` 契约语法？先读 [primer.md](primer.md)（含历史沿革、心智模型、API 速查、无剧透小例子与踩坑清单），也可在终端运行 `python fvlab.py primer 01-smt`。

## 作答位置

- **三个短小作答文件**（按主题拆分，每题严格 1 题 1 函数，各文件顶部均写明需补充的函数）：
  - [task_a.py](task_a.py)：补充 `task_a1_find_overflow`（A1）与 `task_a2_prove_safe_check`（A2）。
  - [task_b.py](task_b.py)：补充 `task_b_catch_middle_hole`（B）。
  - [task_c.py](task_c.py)：补充 `task_c1_find_signalfd_priority_diff`（C1）与 `task_c2_fix_and_prove_signalfd`（C2）。
- **只读参考示例**：[example.py](example.py) —— 内置 `example_0_find_sat` 与 `example_0_prove_unsat` 两个带逐行中文注释的无关玩具示例，动手前可在 `labs/01-smt` 下先跑 `uv run python example.py` 照猫画虎。
- **只读验收文件**：[verify.py](verify.py) —— 不要修改。
- **只读对照引申**：[mbt/guide.md](mbt/guide.md) 所在的 `labs/01-smt/mbt/` —— 只需运行观察 `moon check`、`moon test` 与生成的 `.mlw`，无需改代码。

本关不需要启动虚拟机，也不需要写任何单元测试。你将用 `Z3` 直接把三个底层操作系统问题写成数学公式，体验毫秒级找到精确反例，以及零次运行证透全部 $2^{64}$ 种输入。

## 开始之前先吃透三个直觉

### 数学整数抓不到硬件回绕

内核里的地址、偏移与长度大多是 64 位无符号整数 `u64`，运算结果对 $2^{64}$ 取模。

- 用 Z3 的 `Int("x")` 建模时，变量是无限大数学整数，`offset + length` 永远不会回绕溢出，你会漏掉真实的内核安全漏洞。
- 用 Z3 的 `BitVec("x", 64)` 建模时，加法严格按 64 位补码模运算进行；需要和“无限精度真实和”对比时，使用 `ZeroExt(1, x)` 把它扩展到 65 位再相加。

### 反证逻辑决定 `sat` 与 `unsat`

想证明一个安全命题 $\forall x.\; P(x)$，我们不直接问 Z3“它是不是永远为真”，而是反过来问：**“是否存在某个反例 $x$ 让 $\neg P(x)$ 为真？”**

- 返回 `sat`：找到了反例。调用 `solver.model()` 可以直接取出精确触发值。
- 返回 `unsat`：在数学上不存在任何反例，说明原命题对全部 $2^{64}$ 输入无条件成立。

### 新手必踩坑——默认比较是有符号的

在 Z3 的 `BitVec` 中，直接写 `a < b` 或 `a <= b` 执行的是**有符号**比较（`0xFFFF...FFFF` 会被当成 `-1`）。建模内核无符号长度和地址时，必须使用：

- `ULT(a, b)`（无符号小于）
- `ULE(a, b)`（无符号小于等于）
- `UGT(a, b)`（无符号大于）
- `UGE(a, b)`（无符号大于等于）

## 环境准备与验收命令

```bash
cd labs/01-smt
uv sync
uv run python verify.py
```

初始状态下 `verify.py` 会输出 `0/5 passed` 与五项 `[TODO]`。只需分别编辑 `task_a.py`、`task_b.py`、`task_c.py` 中标记了 TODO 的函数，直到跑出 `5/5 passed`。

## 任务甲——内存拷贝整数回绕

### 子题甲一

**编号**：A1｜**文件**：[task_a.py](task_a.py)｜**函数**：`task_a1_find_overflow()`

假设内核检查写法写成了 `ULE(offset + length, buf_size)`，且已知 `ULE(offset, buf_size)` 与 `ULE(length, buf_size)`。请用 Z3 找到一组具体值，使该错误检查放行，但 65 位真实数学和超过 `buf_size`，返回 `{"offset": int, "length": int, "buf_size": int}`。

### 子题甲二

**编号**：A2｜**文件**：[task_a.py](task_a.py)｜**函数**：`task_a2_prove_safe_check(offset, length, buf_size)`

在同一个函数里写出无溢出的安全检查表达式 `safe_expr`，并用 65 位零扩展反证它与数学真实条件 `offset + length <= buf_size` 在全部 64 位无符号输入上等价，返回 `(safe_expr, str(solver.check()))`（结论必须为 `"unsat"`）。

## 任务乙——击破保边界坏中间暗桩

### 子题乙

**编号**：B｜**文件**：[task_b.py](task_b.py)｜**函数**：`task_b_catch_middle_hole()`

`buggy_check(c)` 在 `0`、`1`、`8`、`4096`、`4097` 与 `UINT64_MAX` 这些常见边界上与 `ref_check(c)` 行为完全一致，唯独在 `count == 137` 时返回了错误码 `-EINVAL`。传统基于边界样本的测试会全部放过它。请编写 Z3 差异公式 `ref_check(c) != buggy_check(c)`，解出并返回一个精确反例整数 `int`。

## 任务丙——符号复现 signalfd 写错误优先序

真实兼容测试中曾出现过一个经典语义差异：对 `write(signalfd, NULL, 128)`，Linux 先检查文件描述符是否支持写入并返回 `-EINVAL`，而某个目标内核先校验用户指针有效性并返回了 `-EFAULT`。

### 子题丙一

**编号**：C1｜**文件**：[task_c.py](task_c.py)｜**函数**：`task_c1_find_signalfd_priority_diff()`

利用已给出的 `linux_signalfd_write` 与 `target_signalfd_write` 表达式，让 Z3 求解 `linux != target` 的反例字典 `{"fd_ok": bool, "ptr_ok": bool, "count": int}`。

### 子题丙二

**编号**：C2｜**文件**：[task_c.py](task_c.py)｜**函数**：`task_c2_fix_and_prove_signalfd(fd_ok, ptr_ok, count)`

在同一个函数里修复 `fixed_expr` 使其与 Linux 优先序一致，并用 Z3 反证两者在全部输入组合下等价，返回 `(fixed_expr, str(solver.check()))`（结论必须为 `"unsat"`）。

## 通关思考题

通关后可以在提交正文里写下你的简短回答，为下一关做好铺垫：

1. 把 `task_a1_find_overflow()` 的 `ULE` 误写成 Python 原生 `<=` 会得到什么完全不同的反例？
2. 为什么我们在任务丙里可以把“用户指针是否合法”和“fd 是否有效”抽象成布尔符号，而不用真的去建模整个虚拟内存页表？
3. 如果代码里出现一个循环次数未知的 `while` 循环，直接手写 Z3 公式会遇到什么麻烦？这恰恰是下一关要引入的工具要解决的问题。

## 原生语言引申——MoonBit 契约对照

完成上面的 `Z3` 任务后，可顺手打开 [mbt/guide.md](mbt/guide.md)，用本机 `MoonBit v1.0-rc3` 对照查看同一对 `safe_bounds_check` 与 `signalfd` 优先序写法在 `where { proof_require, proof_ensure }` 与生成 `.mlw` 中的形态，提前建立“手写 SMT 公式”与“源码内嵌契约”的直观桥梁。
