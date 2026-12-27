# 协议状态机检验

> 第一次接触 `TLA+`、`Apalache`、`Quint` 或 `Stateright`？先读 [primer.md](primer.md)，并在「3 示例」页签对照查看同一自旋锁的三语言实现。

## 作答位置

- [tla/TaskAPipeWakeup.tla](tla/TaskAPipeWakeup.tla)：完成 `ReaderCommitSleep`（A1，由 `TLC` 显式全状态枚举验收）。
- [tla/TaskASymbolicPipe.tla](tla/TaskASymbolicPipe.tla)：完成 `WriterWriteChunk`（A2，由 `Apalache` 转 `Z3` 符号模型检验验收）。
- [quint/task_b_lock_order.qnt](quint/task_b_lock_order.qnt)：完成 `t2_acquire_step`（B1）与 `inv_lock_protocol`（B2，由 `Quint` 验收）。
- [src/task_c.rs](src/task_c.rs)：完成 `apply_cache_op`（C1）与 `check_page_cache_fsync_safety`（C2，由 `Stateright` `Model` BFS 验收）。
- [src/task_d.rs](src/task_d.rs)：完成 `replica_on_msg`（D1）与 `verify_linearizable_register`（D2，由 `Stateright` `ActorModel` + `LinearizabilityTester` 验收）。
- 只读三语言同构示例：[tla/ExampleSpinlock.tla](tla/ExampleSpinlock.tla)、[quint/example_spinlock.qnt](quint/example_spinlock.qnt)、[src/example.rs](src/example.rs)。

## 运行与验收

```powershell
python fvlab.py check 06-model
```

跨平台自动驱动四大模型检验引擎（`TLC`、`Apalache`、`Quint`、`Stateright`；支持点击「2 题目」中任意子题前的小方框单独秒检该题）：

1. 运行 `TLC` 显式状态穷举检验内核管道睡眠唤醒协议的安全性、无死锁与真实睡眠可达性（A1）。
2. 运行 `Apalache` 将含 `1..65536` 任意块大小的 `TLA+` 规约符号编译至 `Z3` 检验容量与唤醒不变量（A2）。
3. 运行 `Quint` 静态类型检查与状态搜索，检验 VFS 双锁协议锁序修复与不变量完备性（B1、B2）。
4. 运行 `cargo test` 驱动 Rust `Stateright` 穷举内核页缓存异步回写 `fsync` 交错及主从寄存器严格线性一致性（C1、C2、D1、D2）。

## 任务 A - 内核管道唤醒丢失与大跨度符号检验

在操作系统内核（如 Linux `pipe_read` / `wait_event`）中，“检查缓冲区为空”与“真正将线程状态挂起为睡眠”一旦拆成两步且缺少入睡前二次复查，就会踩中臭名昭著的**唤醒丢失**（Lost Wakeup）协议死角。

### 修复管道读者的入睡前二次复查

**编号**：A1｜**文件**：[tla/TaskAPipeWakeup.tla](tla/TaskAPipeWakeup.tla)｜**算子**：`ReaderCommitSleep`

当前协议中：
1. 读者看到 `buf_count = 0`，先执行 `ReaderPrepareSleep` 进入 `"Preparing"` 态；
2. 此时写者抢先执行 `WriterProduce` 写入 1 字节（因读者尚处于 `"Preparing"` 而非 `"Sleeping"`，唤醒判断落空）；
3. 读者接着执行 `ReaderCommitSleep`，**盲目将 `reader_state'` 设为 `"Sleeping"`**——导致 `buf_count = 1` 而读者永久睡死，`TLC` 仅需 3 步即抓出 `NoLostWakeup` 违例反例迹！

请修改 `ReaderCommitSleep` 中的 `reader_state'` 更新表达式：用 `IF buf_count = 0 THEN "Sleeping" ELSE "Running"` 在真正睡下前复查缓冲区，若期间已有数据到达则立即取消入睡恢复 `"Running"`（保持 `UNCHANGED buf_count`）。

### 用 Apalache 符号检验大块写入边界与唤醒

**编号**：A2｜**文件**：[tla/TaskASymbolicPipe.tla](tla/TaskASymbolicPipe.tla)｜**算子**：`WriterWriteChunk(chunk)`

当管道容量放大到 `PIPE_MAX == 65536`、且写者每步可写入任意 `chunk \in 1..65536` 字节时，显式枚举器 `TLC` 每步分叉 65536 条边会迅速状态爆炸，而 `Apalache` 通过 `Z3` 符号求解可在数秒内覆盖整个区间。请修复 `WriterWriteChunk(chunk)` 中的两处协议错误（保留上方的 `\* @type: Int => Bool;` 注解）：

1. 将过松的容量守卫 `buf_bytes < PIPE_MAX` 修正为 `buf_bytes + chunk <= PIPE_MAX`；
2. 将漏掉唤醒的 `UNCHANGED reader_waiting` 修正为 `reader_waiting' = FALSE`。

## 任务 B - 用 Quint 消除双目录锁序死锁并刻画不变量

Linux VFS 在执行跨目录 `rename` 时需要同时锁住两个目录 inode。若两个并发系统调用按相反顺序抢锁，就会陷入经典的 AB-BA 环路死锁。

### 统一双线程全局加锁次序

**编号**：B1｜**文件**：[quint/task_b_lock_order.qnt](quint/task_b_lock_order.qnt)｜**动作**：`t2_acquire_step`

在现有模型中，线程 1 先抢 `lock_a`（进入 `"HoldFirst"`）再抢 `lock_b`（进入 `"Crit"`）；而线程 2 的 `t2_acquire_step` 却写成了**先抢 `lock_b`、再抢 `lock_a`**！一旦 T1 拿着 `lock_a` 等 `lock_b`、T2 拿着 `lock_b` 等 `lock_a`，全局 `can_progress` 变为 `false` 死锁。请修改 `t2_acquire_step`，让线程 2 同样按“在 `"Idle"` 时先抢 `lock_a`（置为 `2`），在 `"HoldFirst"` 时再抢 `lock_b`（置为 `2`）”的统一全局顺序加锁。

### 编写双锁互斥与无死锁状态不变量

**编号**：B2｜**文件**：[quint/task_b_lock_order.qnt](quint/task_b_lock_order.qnt)｜**定义**：`inv_lock_protocol`

去掉 `FVLAB_TODO_B2` 占位代码，使用纯布尔组合子 `and { ... }`、`implies`、`not(...)` 写出同时守住以下四条底线的协议不变量：

1. 互斥底线：`not(t1_pc == "Crit" and t2_pc == "Crit")`；
2. T1 持锁底线：`(t1_pc == "Crit") implies (lock_a == 1 and lock_b == 1)`；
3. T2 持锁底线：`(t2_pc == "Crit") implies (lock_a == 2 and lock_b == 2)`；
4. 无死锁底线：包含 `can_progress`，并显式排除 `not(lock_a == 1 and lock_b == 2)` 与 `not(lock_a == 2 and lock_b == 1)` 的交叉持锁死胡同。

## 任务 C - 用 Stateright 穷举内核页缓存回写与 fsync 协议

脱离外部规约语言，直接用 Rust `stateright::Model` 检验操作系统页缓存（Page Cache）异步刷盘与 `fsync` 并发交错。

### 修复异步刷盘完成时的脏位误清漏洞

**编号**：C1｜**文件**：[src/task_c.rs](src/task_c.rs)｜**函数**：`apply_cache_op(last, op)`

当后台线程发起 `FlushBegin` 拍下快照 `inflight = Some(mem_ver)` 写磁盘期间，用户可能再次执行 `UserWrite` 将 `mem_ver` 推高。然而现有 `CacheOp::FlushComplete` 在旧快照落盘后**无条件把 `next.dirty = false` 清零了**，导致新写入的数据还没落盘就被标成干净页，使随后的 `FsyncReturnOk` 虚假承诺已持久化！请修复 `FlushComplete`：仅当 `next.mem_ver == flushed_ver` 时才将 `next.dirty` 置为 `false`（否则保持 `true`）。

### 驱动 Stateright BFS 全状态空间搜索

**编号**：C2｜**文件**：[src/task_c.rs](src/task_c.rs)｜**函数**：`check_page_cache_fsync_safety()`

在 `PageCacheModel { max_writes: 3 }` 上调用 `.checker().spawn_bfs().join()`，执行 `checker.assert_properties()` 验证全部 `Always` 与 `Sometimes` 性质，并返回穷举出的唯一状态总数 `checker.unique_state_count()`。

## 任务 D - 用 Stateright 检验主从寄存器严格线性一致性

最后把阶段 4 的一致性判定推进到**全消息乱序穷举**：使用 `Stateright` 的 `ActorModel` 与 Wing & Gong `LinearizabilityTester<Id, Register<u8>>`，在每一条可能的异步网络重排路径上实时核验外部读写历史是否等价于单拷贝原子寄存器。

### 修复主节点提前回复 PutOk 导致的备库脏旧读

**编号**：D1｜**文件**：[src/task_d.rs](src/task_d.rs)｜**函数**：`replica_on_msg(...)`

当前主节点收到写客户端 `RegisterMsg::Put(req_id, val)` 后，在给备节点发 `ReplMsg::Sync` 的同时**立刻向客户端回复了 `PutOk(req_id)`**。若读客户端紧接着在 `Sync` 送达备节点之前向备节点发 `Get`，就会在写操作早已返回成功后读到旧值 `0`，被 `LinearizabilityTester` 当场抓获！请修改 `replica_on_msg`：

1. 在 `RegisterMsg::Put` 分支去掉提前发送的 `PutOk`，只更新主节点值并向 `actor.backup_id` 发送 `ReplMsg::Sync { req_id, client: src, val }`；
2. 等主节点收到备节点回传的 `RegisterMsg::Internal(ReplMsg::SyncAck { req_id, client })` 时，再向 `client` 发送 `RegisterMsg::PutOk(req_id)`。

### 启动 Actor 网络全乱序线性化检验

**编号**：D2｜**文件**：[src/task_d.rs](src/task_d.rs)｜**函数**：`verify_linearizable_register()`

调用 `build_replicated_reg_model().checker().spawn_bfs().join()`，执行 `checker.assert_properties()` 并返回 `checker.unique_state_count()`。

## 思考题

1. 对比 `A1`（`TLC`）与 `A2`（`Apalache`）：如果把 `A1` 的 `PIPE_CAP` 改成 `65536` 并允许每次写入任意字节数，为什么 `TLC` 会卡死而 `Apalache` 几乎不受影响？反过来，在状态图只有几十个节点但路径很深时，`TLC` 相比 `Apalache` 有什么优势？
2. 对比阶段 4 的 `Elle` 与本阶段任务 D 的 `Stateright LinearizabilityTester`：为什么 `Stateright` 能检验小规模协议的全部消息重排，却没法像 `Elle` 那样直接吃进生产集群跑了一整天的十万条并发事务日志？
3. 用 `Stateright` 验证通过了 `PageCacheModel`（任务 C），是否就等于证明了你用 `unsafe` 指针和自旋锁写的真实内核页缓存 C/Rust 代码没有 bug？还差哪几块拼图（提示：衔接阶段 7–10）？
