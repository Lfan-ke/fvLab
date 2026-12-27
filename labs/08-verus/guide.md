# 无界验证与帧条件

> 第一次接触 `Verus` 的 `spec`/`proof`/`exec` 三态模型、`old`/`final` 帧条件或 `#[verifier::external_body]`？先读 [primer.md](primer.md)。

## 作答位置

- [src/task_a.rs](src/task_a.rs)：完成 `is_sorted_u64`（A1）、`binary_search_u64`（A2）。
- [src/task_b.rs](src/task_b.rs)：完成 `ring_push`（B1）、`ring_pop`（B2）。
- [src/task_c.rs](src/task_c.rs)：完成 `arch_align_down_4k_asm`（C1）、`split_va_4k`（C2）。
- 只读参考与权威契约桩：[src/example.rs](src/example.rs)、[src/specs.rs](src/specs.rs)、[src/main.rs](src/main.rs)。

## 无界有序切片二分查找

与阶段 7 默认无界整数前奏不同，`Verus` 在 `exec` 执行代码中**默认开启机器整数溢出检查**，同时支持对任意无界切片长度 `v.len()` 做全称量词证明：

- **A1**（`src/task_a.rs` 中的 `is_sorted_u64`）：在 `spec` 幽灵域用成对量词 `forall|i: int, j: int| 0 <= i < j < s.len() ==> s[i] <= s[j]` 定义有序谓词，使 `Z3` 能一步跨距实例化任意两点大小关系。
- **A2**（`src/task_a.rs` 中的 `binary_search_u64`）：将 `(lo + hi) / 2` 改写为零溢出的 `lo + (hi - lo) / 2`，并在 `while` 循环上补齐四条 `invariant`（游标上下界、`is_sorted_u64(v@)`、左半 `< key` 量词、右半 `> key` 量词）以及终止度量 `decreases hi - lo`。

## 幽灵序列视图与显式帧条件

[src/specs.rs](src/specs.rs) 定义了任意正整数容量 `cap` 的内核环形缓冲 `KernelRing`，并通过 `view(&self) -> Seq<u8>`（`ring@`）将物理折返数组投影为纯数学 FIFO 队列，同时携带一个正交的配额标签字段 `quota_tag: u64`：

- **B1**（`src/task_b.rs` 中的 `ring_push`）：用 `rem = ring.cap - ring.head` 修复入队槽位计算的 `usize` 溢出与跨尾越界缺陷，并在 `ring.buf.set(slot, byte)` 更新后通过 `proof { assert(ring@ =~= old(ring)@.push(byte)); }` 证通抽象序列追加契约。
- **B2**（`src/task_b.rs` 中的 `ring_pop`）：函数体出队代码已写好，请参照上方 `ring_push` 为 `ring_pop` 补齐完整的 `ensures` 合同（**必须包含 `final(ring).cap == old(ring).cap` 与 `final(ring).quota_tag == old(ring).quota_tag` 两条显式帧条件**，以及空队/非空队的幽灵序列 `subrange` 演进关系）与尾部 `proof` 外延相等断言，从而消除调用方集成验证时的跨字段状态失忆。

## 内嵌汇编外部契约与信任边界

直面系统内核验证的真实边界——当 `Verus` 遇到底层 `core::arch::asm!` 内嵌汇编时如何划清并守护可信计算基（TCB）：

- **C1**（`src/task_c.rs` 中的 `arch_align_down_4k_asm`）：同时修复两处缺陷——既要在 `#[verifier::external_body]` 头顶补全 4KB 向下对齐的完整 `ensures` 契约（`aligned <= addr`、`addr - aligned < 4096`、`aligned % 4096 == 0`），也要把函数体内的真实 `x86_64` 汇编掩码从错误的 2KB（`-2048` / `!2047usize`）修为 4KB（`-4096` / `!4095usize`）。你可以先只改 `ensures` 不改汇编点一次验收，亲眼看看 `Verus` 静态证明亮绿灯、而被 `verus --compile` 原生运行当场抓包的 TCB 现场！
- **C2**（`src/task_c.rs` 中的 `split_va_4k`）：在不允许使用 `external_body` / `assume` / `admit` 的纯安全函数内调用 `arch_align_down_4k_asm(va)`，补齐 `ensures` 并证通任意 64 位虚拟地址的 `(页基址, 页内偏移)` 无损拆解。

## 运行与验收

支持全量验收或点击 TUI 子题方框触发秒级单题定向验证（Linux / macOS 原生调用 `verus`，Windows 自动桥接 WSL 中的 `verus` 并通过 `--compile` 原生实跑内嵌汇编二进制）：

```bash
python fvlab.py check 08-verus
python fvlab.py check 08-verus --only A1
python fvlab.py check 08-verus --only B2
python fvlab.py check 08-verus --only C1
```

查看分级提示：

```bash
python fvlab.py hint 08-verus a2
python fvlab.py hint 08-verus b2 --level 2
```

## 阶段思考

1. 对比阶段 3 `Kani` 的 6 步环形缓冲有界证明与本阶段 B1/B2 的 `KernelRing` 证明：为什么引入幽灵序列视图 `ring@` 与 `well_formed` 不变量后，无需指定任何容量上限与操作步数上限就能一次证完？
2. 在 C1 中，`#[verifier::external_body]` 让上层 Rust 代码得以模块化复用底层汇编契约，但汇编体自身与 `rustc` + `LLVM` 后端优化依然处在证明视野之外。怎样才能像证明普通函数一样证明编译器优化本身和手写汇编指令？这正是阶段 9 `Lean 4` 语义保持编译器与阶段 10 `Rattle` 的命题。
