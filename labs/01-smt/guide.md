# SMT 位向量

> 第一次接触 `Z3`、`sat`/`unsat` 或 `MoonBit` 契约？先看 [primer.md](primer.md)。

## 作答位置

- [task_a.py](task_a.py)：完成 `task_a1_find_overflow`、`task_a2_prove_safe_check`。
- [task_b.py](task_b.py)：完成 `task_b_catch_middle_hole`。
- [task_c.py](task_c.py)：完成 `task_c1_find_signalfd_priority_diff`、`task_c2_fix_and_prove_signalfd`。
- 参考示例：[example.py](example.py)（在 `labs/01-smt` 下跑 `uv run python example.py`）。
- 验收脚本：[verify.py](verify.py)（勿改）。
- 对照扩展：[mbt/guide.md](mbt/guide.md)（只看运行与 `.mlw` 输出）。

本阶段不启虚拟机，也不写单元测试。直接把 3 个底层内核问题写成 `Z3` 数学公式，体验毫秒级找出反例，以及一次覆盖全部 $2^{64}$ 种输入。

## 关键直觉

### 数学整数抓不到硬件回绕

内核里的地址、偏移与长度多为 64 位无符号整数 `u64`，运算按 $2^{64}$ 取模。

- 用 `Int("x")` 建模时变量无限大，`offset + length` 不会回绕，会漏掉真实的溢出漏洞。
- 用 `BitVec("x", 64)` 建模时加法严格按 64 位补码模运算进行；想和真实数学和对比，先 `ZeroExt(1, x)` 扩到 65 位再相加。

### 反证逻辑决定 `sat` 与 `unsat`

证明 $\forall x.\; P(x)$ 时，反转提问：**“是否存在某个反例 $x$ 让 $\neg P(x)$ 为真？”**

- `sat`：存在反例，用 `solver.model()` 取出触发值。
- `unsat`：数学上无反例，原命题对全部 $2^{64}$ 输入成立。

### 默认比较是有符号的

`BitVec` 的 `<`、`<=` 默认执行**有符号**比较（`0xFFFF...FFFF` 会被当成 `-1`）。无符号地址与长度必须使用：

- `ULT(a, b)`（无符号小于）
- `ULE(a, b)`（无符号小于等于）
- `UGT(a, b)`（无符号大于）
- `UGE(a, b)`（无符号大于等于）

## 运行与验收

```bash
cd labs/01-smt
uv sync
uv run python verify.py
```

初始输出 `0/5 passed` 与 5 项 `[TODO]`；依次完成 `task_a.py`、`task_b.py`、`task_c.py` 直到 `5/5 passed`。

## 任务 A - 内存拷贝整数回绕

### 定位回绕漏洞

**编号**：A1｜**文件**：[task_a.py](task_a.py)｜**函数**：`task_a1_find_overflow()`

假设边界检查写成 `ULE(offset + length, buf_size)`，且已知 `ULE(offset, buf_size)` 与 `ULE(length, buf_size)`。用 `Z3` 找出一组具体值，让该检查误放行、而 65 位真实数学和超过 `buf_size`，返回 `{"offset": int, "length": int, "buf_size": int}`。

### 证明安全边界检查

**编号**：A2｜**文件**：[task_a.py](task_a.py)｜**函数**：`task_a2_prove_safe_check(offset, length, buf_size)`

写出无溢出的安全检查表达式 `safe_expr`，并用 65 位零扩展反证它与真实数学条件 `offset + length <= buf_size` 在全部 64 位无符号输入上等价，返回 `(safe_expr, str(solver.check()))`（结论须为 `"unsat"`）。

## 任务 B - 捕获内部暗桩

### 定位异常点

**编号**：B｜**文件**：[task_b.py](task_b.py)｜**函数**：`task_b_catch_middle_hole()`

`buggy_check(c)` 在 `0`、`1`、`8`、`4096`、`4097` 与 `UINT64_MAX` 等常见边界上与 `ref_check(c)` 一致，唯独在 `count == 137` 时返回 `-EINVAL`。请写出 `ref_check(c) != buggy_check(c)`，解出并返回该反例整数 `int`。

## 任务 C - 复现 `signalfd` 写错误优先序

对 `write(signalfd, NULL, 128)`，Linux 先检查 `fd` 是否可写并返回 `-EINVAL`，而某个目标内核先校验用户指针并返回 `-EFAULT`。

### 定位优先序差异

**编号**：C1｜**文件**：[task_c.py](task_c.py)｜**函数**：`task_c1_find_signalfd_priority_diff()`

求解 `linux_signalfd_write != target_signalfd_write`，返回反例字典 `{"fd_ok": bool, "ptr_ok": bool, "count": int}`。

### 修复并证明等价

**编号**：C2｜**文件**：[task_c.py](task_c.py)｜**函数**：`task_c2_fix_and_prove_signalfd(fd_ok, ptr_ok, count)`

修复 `fixed_expr` 使其与 Linux 优先序一致，并反证两者在全部输入组合下等价，返回 `(fixed_expr, str(solver.check()))`（结论须为 `"unsat"`）。

## 思考题

1. 把 `task_a1_find_overflow()` 的 `ULE` 误写成 Python 原生 `<=` 会得到什么不同的反例？
2. 为什么任务 C 可以把“用户指针是否合法”和“`fd` 是否有效”抽象成布尔符号，而不用建模完整页表？
3. 遇到循环次数未知的 `while` 循环时，直接手写 `Z3` 公式会碰到什么限制？

## MoonBit 契约对照

完成后可打开 [mbt/guide.md](mbt/guide.md)，对照查看同一问题在 `where { proof_require, proof_ensure }` 与生成 `.mlw` 中的形态。
