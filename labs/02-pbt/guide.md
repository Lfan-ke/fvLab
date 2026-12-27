# 属性测试与未定义行为

> 第一次用 `Proptest`、`Bolero` 或 `Miri`？先看 [primer.md](primer.md)。

## 作答位置

- [src/task_a.rs](src/task_a.rs)：完成 `decode_frame`、`prop_frame_roundtrip`。
- [src/task_b.rs](src/task_b.rs)：完成 `align_range`、`bolero_align_range_invariants`。
- [src/task_c.rs](src/task_c.rs)：完成 `read_u32_unaligned`、`swap_adjacent_in_slice`。
- 参考示例：[src/example.rs](src/example.rs)（在 `labs/02-pbt` 下运行 `cargo test example`）。
- 验收测试：[tests/verify.rs](tests/verify.rs)（勿改）。

## 运行与验收

```powershell
python fvlab.py check 02-pbt
```

依次执行 2 步检查：

1. 本机跑 `cargo test --no-fail-fast`（覆盖 `example`、`task_a`、`task_b` 与 `tests/verify.rs`）。
2. 运行 `cargo +nightly miri test --test verify` 与 `example_0_miri_safe_slice`（Linux / macOS / Windows 已装原生 `miri` 时直接本机执行；Windows 未装原生 `miri` 时自动回退调用 WSL），核验对齐与 Stacked Borrows 借用规则。

## 任务 A - 帧编解码与属性测试

推荐先补全 `A2` 属性测试并运行一次 `cargo test`，亲眼观察 `Proptest` 把随机数组自动缩减到最小反例（长度恰好 `256`）的过程，再回头修复 `A1`。

### 修复帧解码器

**编号**：A1｜**文件**：[src/task_a.rs](src/task_a.rs)｜**函数**：`decode_frame(raw)`

`encode_frame` 的格式为 `[tag: u8, len_lo: u8, len_hi: u8, payload...]`（小端 16 位长度）。当前实现只读低字节 `raw[1]`（`len >= 256` 即错位），且未拦截尾部多余字节。请修复长度读取与精确匹配检查。

### 编写往返属性测试

**编号**：A2｜**文件**：[src/task_a.rs](src/task_a.rs)｜**函数**：`prop_frame_roundtrip`

补全 `proptest!` 块内的 3 条性质：任意 `tag` 与 `0..=600` 长度随机 `payload` 编解码往返一致；末尾多拼 1 字节返回 `Err(FrameErr::LengthMismatch)`；非空 `payload` 截断末尾 1 字节返回 `Err(FrameErr::LengthMismatch)`。

## 任务 B - 页对齐范围与统一测试

推荐先补全 `B2` 不变量测试并运行 `cargo test` 观察溢出反例，再修复 `B1`。

### 修复页对齐范围计算

**编号**：B1｜**文件**：[src/task_b.rs](src/task_b.rs)｜**函数**：`align_range(addr, len, page_size)`

若 `page_size` 不是 2 的幂或 `len == 0` 返回 `None`；`start` 向下对齐至 `page_size` 倍数；用 `checked_add` 依次计算 `addr + len` 与向上对齐，任一步溢出均返回 `None`。

### 编写统一不变量测试

**编号**：B2｜**文件**：[src/task_b.rs](src/task_b.rs)｜**函数**：`bolero_align_range_invariants`

用 `bolero::check!().with_type::<AlignInput>().for_each(...)` 验证全部不变量：取 `page_size = 1u64 << (inp.shift % 16)`，返回 `Some((start, end))` 时校验 `start` 与 `end` 对齐、`start <= inp.addr`、`end > start` 且 `end - inp.addr >= inp.len`；`inp.len == 0` 时校验返回 `None`。

## 任务 C - 捕获隐藏的 `unsafe` 未定义行为

### 修复未对齐读取

**编号**：C1｜**文件**：[src/task_c.rs](src/task_c.rs)｜**函数**：`read_u32_unaligned(bytes, offset)`

当前实现用 `*(bytes.as_ptr().add(offset) as *const u32)` 直接解引用，在关闭调试检查的 x86-64 构建里常会静默放过，而 `Miri` 会直接报对齐 UB。改为 `read_unaligned` 或安全字节拼装 `u32::from_le_bytes`。

### 修复切片相邻交换

**编号**：C2｜**文件**：[src/task_c.rs](src/task_c.rs)｜**函数**：`swap_adjacent_in_slice(slice, idx)`

当前实现从同一 `&mut [u64]` 派生重叠可变引用与裸指针，触发 `Miri` Stacked Borrows 违例。请消除重叠可变引用，在零 UB 前提下交换相邻元素并保留越界检查。

## 思考题

1. 对比 `Z3` 与 `Proptest`：若 `decode_frame` 埋入仅在 `payload == b"magic"` 时触发的缺陷，随机测试能否稳定命中？
2. 为什么 `Bolero` 写好的 `bolero_align_range_invariants` 在 `Kani` 阶段几乎不用重写即可升级为有界证明？
3. 为什么常规 `cargo test` 很难发现任务 C2 这类借用栈违例？
