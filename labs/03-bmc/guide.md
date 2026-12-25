# 有界模型检验

> 第一次接触 `Kani`、`CBMC` 或展开完备性断言？先读 [primer.md](primer.md)。

## 作答位置

- [src/task_a.rs](src/task_a.rs)：完成 `pipe_push`、`proof_pipe_ring_fifo`。
- [c/task_b.c](c/task_b.c)：完成 `c_ring_write_batch`、`cbmc_harness_write_batch`。
- [src/task_c.rs](src/task_c.rs)：完成 `rust_pipe_poll_mask`、`proof_poll_mask_matches_linux`。
- 参考示例：[src/example.rs](src/example.rs) 与 [c/example.c](c/example.c)（可在「3 示例」页签切换查看）。
- 只读定义与验收文件：[src/specs.rs](src/specs.rs)、[c/specs.h](c/specs.h)、[c/verify_b1.c](c/verify_b1.c)（勿改）。

## 运行与验收

```powershell
python fvlab.py check 03-bmc
```

依次执行 3 步检查（Linux / macOS 原生执行；Windows 下第 2、3 步自动转入 WSL 并将构建缓存置于 `/tmp`）：

1. 运行 `cargo test` 检查 Rust 源码语法与基础示例。
2. 运行 `cbmc`（开启 `--unwind 5 --unwinding-assertions --bounds-check --pointer-check --signed-overflow-check --unsigned-overflow-check`）检验 C 示例与任务 B。
3. 运行 `cargo kani` 对任务 A（环形缓冲状态机）与任务 C（跨实现 Linux `pipe_poll` 语义等价）执行位精确穷举与证明桩变异检定。

## 任务 A - Rust 环形缓冲与展开深度

推荐先补全 `A2` 证明桩、暂不修改 `A1`，运行一次验收亲眼观察 `Kani` 如何在 0.2 秒内合成出「连写 4 次 → 读出 1 次 → 第 5 次写入跨回绕越界」的 6 步反例迹，再动手修复 `A1`。

### 修复环形缓冲写入回绕

**编号**：A1｜**文件**：[src/task_a.rs](src/task_a.rs)｜**函数**：`pipe_push(ring, byte)`

容量 `PIPE_CAP = 4` 的 `PipeRing` 在写入后推进 `write_pos` 时，误将回绕条件写成了 `ring.write_pos + 1 > PIPE_CAP`（导致 `write_pos` 可以涨到 `4`）。若普通单测只做“写满 4 个再读空 4 个”，`slots[4]` 永远不会被解引用；但跨回绕继续写入时立即触发越界崩溃。请修复 `write_pos` 的模回绕推进逻辑。

### 编写六步符号状态机证明桩

**编号**：A2｜**文件**：[src/task_a.rs](src/task_a.rs)｜**函数**：`proof_pipe_ring_fifo`

在 `#[kani::proof]` + `#[kani::unwind(7)]` 下同时创建 `PipeRing::new()` 与只读线性参考队列 `RefFifo::new()`，循环执行 6 步（`for _ in 0..6`）：每步用 `let op: PipeOp = kani::any();` 生成任意符号操作，对 `PipeOp::Push(b)` 断言 `pipe_push(&mut ring, b) == model.push(b)`，对 `PipeOp::Pop` 断言 `pipe_pop(&mut ring) == model.pop()`。

## 任务 B - C 环形缓冲与 CBMC 溢出越界检验

推荐同样先写好 `B2` 再修 `B1`，感受 `CBMC` 同时抓出 C 语言 32 位无符号加法回绕与位掩码数组越界的过程。

### 修复批量写入溢出与掩码越界

**编号**：B1｜**文件**：[c/task_b.c](c/task_b.c)｜**函数**：`c_ring_write_batch(r, src, count)`

当前 C 实现存在两处典型内核缺陷：

1. `if (r->len + count > C_RING_CAP)` 在 `count` 取 `0xFFFFFFFF` 等大数时会触发 32 位无符号加法回绕（在 `--unsigned-overflow-check` 下直接报错，且绕过长度裁剪导致越界读 `src`）；应先用减法求剩余空位 `avail = C_RING_CAP - r->len`，再将写入字节数 `n` 裁剪至不超过 `avail`。
2. 环形槽位计算误写成了 `& C_RING_CAP`（`& 4` 会算出槽位 `4` 越界写 `r->buf[4]`），应改为 `& (C_RING_CAP - 1u)` 或 `% C_RING_CAP`。

### 编写 CBMC 批量写入证明入口

**编号**：B2｜**文件**：[c/task_b.c](c/task_b.c)｜**函数**：`cbmc_harness_write_batch`

补全 `cbmc_harness_write_batch(void)`：

1. 用 `nondet_u8()` / `nondet_u32()` 初始化 `struct c_ring r` 与 `uint8_t src[C_RING_CAP]`，通过 `__CPROVER_assume(r.head < C_RING_CAP && r.len <= C_RING_CAP);` 限定合法初始状态；
2. 声明**不加范围限制**的请求长度 `uint32_t count = nondet_u32();`，记录 `old_len = r.len` 后调用 `written = c_ring_write_batch(&r, src, count)`；
3. 用 `assert(...)` 验证 `written <= C_RING_CAP - old_len`、`r.len == old_len + written`，且对 `0 <= i < written` 的每个字节都有 `c_ring_at(&r, old_len + i) == src[i]`。

## 任务 C - 跨实现 Linux `pipe_poll` 位精确等价证明

在操作系统内核移植与兼容层开发中，“写端刚关闭但管道尚有尾包未读”是极高频出错区。同文件顶部已给出原生 Linux `fs/pipe.c` 的金标函数 `linux_pipe_poll_mask`。

### 修复 Rust 移植版事件掩码

**编号**：C1｜**文件**：[src/task_c.rs](src/task_c.rs)｜**函数**：`rust_pipe_poll_mask(len, cap, readers, writers)`

当前实现用 `else if` 把 `writers == 0`（`POLLHUP`）与 `len > 0`（`POLLIN | POLLRDNORM`）写成了互斥分支，导致写端关闭后残留数据丢失可读事件；同时写端误用 `len + 1 < cap` 判满并把 `readers == 0`（`POLLERR`）与可写事件互斥。请对照 Linux 金标语义修复这两处分叉。

### 编写跨实现全输入域等价证明桩

**编号**：C2｜**文件**：[src/task_c.rs](src/task_c.rs)｜**函数**：`proof_poll_mask_matches_linux`

用 `kani::any()` 生成符号化的 `(len, cap, readers, writers)`，用 `kani::assume(cap > 0 && cap <= 4096 && len <= cap);` 限定合法管道容量与数据量，直接断言 `rust_pipe_poll_mask` 与 `linux_pipe_poll_mask` 的返回值相等。

## 思考题

1. 在任务 A2 中，若把循环改成 `for _ in 0..4` 且 `#[kani::unwind(5)]`，未修复的 `A1` 会报错还是“全绿通过”？为什么？
2. 对比阶段 1 手写 `Z3` 位向量公式与本阶段任务 C2：两者底层都在做全定义域 SAT/SMT 反证，`Kani` 帮你省掉了哪一步人工工作，又付出了什么代价？
3. 为什么 `Kani` 和 `CBMC` 即使通过了 `unwind(7)`，依然不能在数学上声称“任意步数（如 $10^9$ 次读写）下永远正确”？要跨过这道门槛需要什么新武器？
