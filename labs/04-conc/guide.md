# 并发与历史检验

> 第一次接触 `Loom`、C11 `Release`/`Acquire` 内存序或 `Elle` 依赖环检测？先读 [primer.md](primer.md)。

## 作答位置

- [src/task_a.rs](src/task_a.rs)：完成 `kref_put_and_reclaim`、`loom_kref_no_uaf_race`。
- [src/task_b.rs](src/task_b.rs)：完成 `try_reserve_slots`、`loom_concurrent_slot_reserve`。
- [src/task_c.rs](src/task_c.rs)：完成 `run_atomic_dual_append`、`build_rw_cycle_history_edn`。
- 参考示例：[src/example.rs](src/example.rs) 与 [elle/example.edn](elle/example.edn)（可在「3 示例」页签切换查看）。
- 只读公共原语与验收桩：[src/specs.rs](src/specs.rs)（勿改）。

## 运行与验收

```powershell
python fvlab.py check 04-conc
```

跨平台原生执行 3 组检查（Windows、macOS 与 Linux 均开箱即跑，点击「2 题目」中子题前的方形色块可单题极速验收）：

1. 运行 `cargo test` 检查常规 `std` 模式编译、基础示例与黑盒历史生成。
2. 运行 `RUSTFLAGS="--cfg loom" cargo test --release` 穷举任务 A（无锁引用计数内存序）与任务 B（无锁环形槽位 CAS 预留）的全部合法 C11 交错，并对你编写的 `Loom` 模型桩执行变异检定。
3. 调用 `elle-cli`（Jepsen `Elle` 引擎）对任务 C 生成的并发追加日志与你手写构造的寄存器反依赖环历史执行图周期判定。

## 任务 A - 内核引用计数回收与 C11 弱内存序

在操作系统内核（如 Linux `kref_put` / Rust `Arc::drop`）中，多个核心并发读写同一个内核对象描述符，最后调用引用计数递减；只有观测到旧计数 `prev == 1`（即 `1 -> 0`）的最后一个持有者有权独占回收并清零底层载荷 `CausalCell`。

### 修复引用计数释放与回收内存序

**编号**：A1｜**文件**：[src/task_a.rs](src/task_a.rs)｜**函数**：`kref_put_and_reclaim(obj)`

当前实现使用了 `obj.refcnt.fetch_sub(1, Ordering::Relaxed)`，既没有把非最后持有者的前序载荷访问按 `Release` 发布出去，也没有在最后持有者进入独占清零前建立 `Acquire` 获取屏障。在 x86 本机普通测试下极难暴露，但在 `Loom` 的 C11 弱内存模型下会立即触发 `UnsafeCell` 并发读写数据竞争。请补齐正确的 `Release` 与 `Acquire` 同步（可仿照标准库 `Arc::drop` 采用 `Release` 递减配合最后持有者的 `atomic::fence(Ordering::Acquire)`，或直接使用 `Ordering::AcqRel`）。

### 编写双线程引用计数并发回收模型桩

**编号**：A2｜**文件**：[src/task_a.rs](src/task_a.rs)｜**函数**：`loom_kref_no_uaf_race`

在 `#[cfg(all(test, loom))]` 下使用 `loom::model(|| { ... })` 编写并发检验入口：

1. 创建初始引用计数为 `2`、初始载荷为 `0x10` 的共享对象 `let obj = Arc::new(KernelObj::new(2, 0x10));`；
2. 派生子线程对克隆句柄先执行只读观测 `let _ = o1.peek_payload();`，再调用 `kref_put_and_reclaim(&o1)`；
3. 当前主线程同样先执行 `let _ = obj.peek_payload();`，再调用 `kref_put_and_reclaim(&obj)`；
4. 汇合两线程结果后，断言**恰好只有一个**线程拿到 `Some(0x10)`，另一个线程返回 `None`（若 `A1` 漏掉 `Release` 或 `Acquire` 任意一侧，本模型桩中的 `peek_payload` 与独占回收写会当场被 `Loom` 判定为数据竞争）。

## 任务 B - 无锁环形槽位预留与 CAS 消除超卖竞态

阶段 3 的有界模型检验确认了单线程环形缓冲不会越界；但在多核并发写入（如内核无锁追踪环形区 `ftrace` 或 `io_uring` 提交队列预留）时，“先原子读剩余空间、判断够用后再原子加”会踩中经典的检查与执行分离（TOCTOU）竞态。

### 用 CAS 循环修复并发槽位超卖

**编号**：B1｜**文件**：[src/task_b.rs](src/task_b.rs)｜**函数**：`try_reserve_slots(ring, count)`

`SlotCounter` 容量为 `ring.cap`，当前已用槽位存于 `ring.used: AtomicUsize`。现有代码先 `load` 判断 `count <= ring.cap - cur`，随后直接 `fetch_add(count)`——当容量为 `4`、两个线程并发请求 `3` 个槽位时，两者同时看到 `cur == 0` 通过检查，结果双双扣减使 `used` 飙到 `6` 越界！请改用 `compare_exchange_weak`（或 `compare_exchange`）编写无锁 CAS 循环：仅当 `ring.used` 仍等于刚检查过的 `cur` 时才原子推进为 `cur + count` 并返回起始下标 `Some(cur)`，失败则用最新实测值重试；`count == 0` 或空间不足时返回 `None`。

### 编写双线程槽位争用 Loom 模型桩

**编号**：B2｜**文件**：[src/task_b.rs](src/task_b.rs)｜**函数**：`loom_concurrent_slot_reserve`

在 `#[cfg(all(test, loom))]` 下使用 `loom::model(|| { ... })` 检验容量争用不变量：

1. 创建容量为 `4` 的计数器 `let ring = Arc::new(SlotCounter::new(4));`；
2. 两个并发线程分别调用 `try_reserve_slots` 申请 `3` 个槽位与 `2` 个槽位（总需求 `5 > 4`，必然发生争用）；
3. 断言任意成功返回的 `Some(start)` 都满足区间上界 `start + req <= 4`，两个线程**不可能同时成功**，且最终 `ring.used_len()` 精确等于成功预留的槽位数（不超过 `4`）。

## 任务 C - Elle 黑盒并发历史与一致性依赖环检测

当被测对象是无源码或不便插桩的黑盒内核/存储子系统时，我们只记录多进程并发系统调用的外部历史日志（`:invoke` 与 `:ok`），交给 Jepsen `Elle` 构建 Adya 事务依赖图。

### 修复双日志并发追加的锁协议消除 G1c 环

**编号**：C1｜**文件**：[src/task_c.rs](src/task_c.rs)｜**函数**：`run_atomic_dual_append(fs, p0_keys, p1_keys)`

`DualLogFs` 模拟内核中两个共享追加日志文件（`:log_a` 与 `:log_b`）。系统契约要求每个进程的“向第一个日志追加记录 + 读取第二个日志当前快照”对外表现为**原子可串行化事务**。当前实现在追加完第一个文件后**提前释放了锁**再去锁第二个文件读取，导致进程 0（写 `:log_a 1`、读 `:log_b`）与进程 1（写 `:log_b 2`、读 `:log_a`）交错执行时，互相读到了对方刚刚追加的新记录，生成的黑盒历史被 `elle-cli --model list-append` 当场抓出 `G1c` 循环信息流违例！请采用**按全局固定锁序一次性获取双锁（两阶段加锁，防死锁且保证隔离性）**修复该函数，使生成的并发历史通过 `Elle` `strict-serializable` 检验。

### 构造触发 Elle 反依赖环的最小寄存器历史

**编号**：C2｜**文件**：[src/task_c.rs](src/task_c.rs)｜**函数**：`build_rw_cycle_history_edn()`

站在黑盒兼容性测试设计者的视角，亲手构造并返回一段 **4 条事件**（2 个并发进程 `:process 0` 与 `:process 1` 各一对 `:invoke` / `:ok`）的 Clojure EDN 字符串，使其在 `elle-cli --model rw-register -c serializable` 下触发**读写依赖环违例**（`valid?: false`）：

1. 两个进程的 `:invoke` 均在任一 `:ok` 返回前发起（表示两者在时间上并发重叠）；
2. 每个事务操作两个寄存器键 `:x` 与 `:y`（写入值使用非零正整数，`:invoke` 中的读操作值填 `nil`，`:ok` 中填观测到的整数或初始态 `nil`，不得凭空读出从未被任何事务写入过的伪造数值）；
3. 典型写法之一（写偏序 `G2-item` 反依赖环）：进程 0 写 `[:w :x 1]` 并读到 `:y` 的旧值 `nil`（产生 `rw` 边 $T_0 \to T_1$），进程 1 写 `[:w :y 1]` 并读到 `:x` 的旧值 `nil`（产生 `rw` 边 $T_1 \to T_0$）；或者构造双向互读对方新值的 `G1c` 写读环。

## 思考题

1. 在任务 A1 中，如果你把 `fetch_sub` 改成 `Ordering::Release`，但**故意不加** `prev == 1` 之后的 `Acquire` 栅栏，`Loom` 为什么依然会报数据竞争？是哪两个内存访问之间缺了 `happens-before` 边？
2. 为什么任务 B1 的 `load` + `fetch_add` 超卖漏洞在阶段 3 的单线程 `Kani` 全定义域证明下不会报警，而在 `Loom` 仅 2 个线程下瞬间现形？反过来，`Loom` 能替代 `Kani` 证明 64 位算术不溢出吗？
3. 在针对操作系统内核的系统能力大赛或黑盒兼容评测中，你无法要求参赛内核把自己的自旋锁换成 `loom::sync`，如何借用任务 C 的 `Elle` 思路抓出参赛内核 VFS 文件表、`O_APPEND` 或 `mmap` 共享页里的并发锁粒度缺陷？
