# 属性测试、统一 Harness 与未定义行为解释

> 第一次接触 `Proptest`、`Bolero` 或 `Miri`？先读 [primer.md](primer.md)（含历史沿革、三大工具分工、API 速查与常见踩坑点），也可运行 `python fvlab.py primer 02-pbt`。

本关全程使用纯 Rust，不再手写 Python 公式。你将亲手体验三类互补防线——让随机样本与缩减抓出编解码截断 bug、写一套可跨引擎复用的 `Bolero` 性质入口，以及让 `Miri` 抓出原生 x86-64 `cargo test` 会放过的 `unsafe` 未定义行为。

## 作答位置

- **三个短小作答文件**（按主题拆分，各文件顶部均写明需补充的函数）：
  - [src/task_a.rs](src/task_a.rs)：补充 `decode_frame`（A1）与 `prop_frame_roundtrip`（A2）。
  - [src/task_b.rs](src/task_b.rs)：补充 `align_range`（B1）与 `bolero_align_range_invariants`（B2）。
  - [src/task_c.rs](src/task_c.rs)：补充 `read_u32_unaligned`（C1）与 `swap_adjacent_in_slice`（C2）。
- **只读参考示例**：[src/example.rs](src/example.rs) —— 含带逐行中文讲解注释的三个迷你示例，动手前先跑 `cargo test example`。
- **只读独立验收**：[tests/verify.rs](tests/verify.rs) —— 请勿修改。

## 运行与验收命令

```powershell
python fvlab.py check 02-pbt
```

该命令会依次执行两步检查：

1. 在 Windows 本机运行 `cargo test`（检查 `example`、`task_a`、`task_b` 与 `tests/verify.rs`）。
2. 自动进入 WSL `Ubuntu-26.04` 运行 `cargo +nightly miri test --test verify` 与 `example_0_miri_safe_slice`，用 `Miri` 严查 `unsafe` 内存对齐与 Stacked Borrows 别名规则。

## 任务甲——Proptest 属性测试与帧编解码

### 子题甲一

**编号**：A1｜**文件**：[src/task_a.rs](src/task_a.rs)｜**函数**：`decode_frame(raw)`

已知 `encode_frame` 的格式为 `[tag: u8, len_lo: u8, len_hi: u8, payload...]`（小端 16 位长度）。当前 `decode_frame` 有两个缺陷：只读了长度低字节 `raw[1]`（`len >= 256` 即错位），且放过了尾部多余垃圾字节。请修复使其正确校验长度并精确匹配。

### 子题甲二

**编号**：A2｜**文件**：[src/task_a.rs](src/task_a.rs)｜**函数**：`prop_frame_roundtrip`

补全 `proptest!` 块内的三条性质：任意 `tag` 与 `0..=600` 长度随机 `payload` 编解码往返一致；编码结果末尾多拼 1 字节返回 `Err(FrameErr::LengthMismatch)`；编码结果截断末尾 1 字节返回 `Err(FrameErr::LengthMismatch)`。

## 任务乙——Bolero 统一 Harness 与页对齐防溢出

### 子题乙一

**编号**：B1｜**文件**：[src/task_b.rs](src/task_b.rs)｜**函数**：`align_range(addr, len, page_size)`

修复页对齐范围计算：若 `page_size` 不是 2 的幂或 `len == 0` 返回 `None`；`start` 向下对齐至 `page_size` 倍数；用 `checked_add` 依次计算 `addr + len` 与向上对齐，任一步溢出均返回 `None`。

### 子题乙二

**编号**：B2｜**文件**：[src/task_b.rs](src/task_b.rs)｜**函数**：`bolero_align_range_invariants`

使用 `bolero::check!().with_type::<AlignInput>().for_each(...)` 验证全部不变量：取 `page_size = 1u64 << (inp.shift % 16)`，若返回 `Some((start, end))`，校验 `start` 与 `end` 均对齐、`start <= inp.addr`、`end > start` 且 `end - inp.addr >= inp.len`；若 `inp.len == 0`，校验返回 `None`。

## 任务丙——Miri 捕获隐藏的 unsafe 未定义行为

### 子题丙一

**编号**：C1｜**文件**：[src/task_c.rs](src/task_c.rs)｜**函数**：`read_u32_unaligned(bytes, offset)`

当前实现用 `*(bytes.as_ptr().add(offset) as *const u32)` 直接强转解引用。请在修好之前先跑一次 `python fvlab.py check 02-pbt`，亲眼看看它在原生测试下可能通过却被 `Miri` 抓出对齐 UB；随后改为 `read_unaligned` 或安全字节拼装 `u32::from_le_bytes`。

### 子题丙二

**编号**：C2｜**文件**：[src/task_c.rs](src/task_c.rs)｜**函数**：`swap_adjacent_in_slice(slice, idx)`

当前实现从同一个 `&mut [u64]` 派生了两个重叠可变引用/裸指针，触发 `Miri` Stacked Borrows 违例。请改写为安全的 `slice.swap(idx, next)` 并保留越界检查。

## 通关思考题

1. 对比第一关的 `Z3` 与本关的 `Proptest`：如果在 `decode_frame` 里埋入一个仅当 `payload == b"magic"` 时触发的错误，随机测试大概率能撞到吗？
2. 为什么说 `Bolero` 写好的 `bolero_align_range_invariants` 到下一关（`Kani`）几乎不用重写就能从随机采样升级为位精确有界证明？
3. 为什么原生 `cargo test` 经常发现不了 `C1` 与 `C2` 里的缺陷？这对内核测试套件的验收方式有什么启发？
