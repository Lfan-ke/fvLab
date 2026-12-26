# 确定性故障仿真

> 第一次接触 `MadSim`、虚拟时钟或单种子故障重放？先读 [primer.md](primer.md)。

## 作答位置

- [src/task_a.rs](src/task_a.rs)：完成 `client_call_with_retry`（A1）、`server_apply_idempotent`（A2）、`sim_lossy_rpc_seed_sweep`（A3）。
- [src/task_b.rs](src/task_b.rs)：完成 `storage_accept_fenced_write`（B1）、`sim_partition_zombie_leader`（B2）。
- [src/task_c.rs](src/task_c.rs)：完成 `deterministic_batch_plan`（C1）、`wal_handle_and_recover`（C2）。
- 参考示例：[src/example.rs](src/example.rs)（可在「3 示例」页签高亮查看）。
- 只读协议编解码与权威验收桩：[src/specs.rs](src/specs.rs)（勿改）。

## 运行与验收

```powershell
python fvlab.py check 05-dst
```

依次执行常规编译检查与 `MadSim` 确定性仿真检验（Linux / macOS 原生执行；Windows 下自动调用 WSL 并缓存于 `~/.cache/fvlab`，支持点击子题前的小方框单题快检）：

1. 检验 35% 高丢包率下的异步超时重传、迟到旧 ACK 过滤、服务端幂等去重与多随机种子扫测（任务 A）。
2. 检验 `NetSim::clog_node` 网络分区愈合后的旧主迟到“僵尸写”脑裂防护与纪元栅栏令牌（任务 B）。
3. 使用 `Runtime::check_determinism` 双跑抓捕宿主随机熵泄漏，并用 `Handle::kill` + `Handle::restart` 验证节点断电重启下的预写日志（WAL）持久性（任务 C）。

## 任务 A - 高丢包网络下的超时重传与幂等去重

在不可靠网络或跨节点内核 RPC 中，请求包和响应 ACK 包都可能静默丢失。同文件使用的协议帧已由 [src/specs.rs](src/specs.rs) 提供：`encode_add_req(req_id, delta)` 与 `decode_add_ack(&buf)`。

### 实现客户端超时重传与旧包过滤

**编号**：A1｜**文件**：[src/task_a.rs](src/task_a.rs)｜**函数**：`client_call_with_retry(ep, srv, req_id, delta, rto, max_attempts)`

当前客户端只发一次包就死等 `ep.recv_from`，只要遇到一次丢包就会令虚拟时钟判定永久阻塞而失败。请改写为最多尝试 `max_attempts` 轮（`max_attempts == 0` 直接返回 `None`）：

1. 每轮向 `srv` 发送 `encode_add_req(req_id, delta)`（标签 `RPC_TAG`）；
2. 在同一轮超时窗口内用 `madsim::time::timeout(rto, ep.recv_from(RPC_TAG, &mut buf)).await` 等待响应：
   - 若超时（`Err(_)`），进入下一轮重传；
   - 若收到数据包并通过 `decode_add_ack(&buf[..n])` 解出 `(ack_id, total)`：当 `ack_id == req_id` 时立即返回 `Some(total)`；若 `ack_id != req_id`（上一轮迟到的过期 ACK），**不要消耗重传次数或误当成本轮结果**，继续等待或重发直至匹配。

### 实现服务端请求幂等去重

**编号**：A2｜**文件**：[src/task_a.rs](src/task_a.rs)｜**函数**：`server_apply_idempotent(state, req_id, delta)`

当请求实际已到达服务端执行了累加、仅仅是回程的 `Ack` 包在网络上丢了时，客户端重传同一个 `(req_id, delta)` 会导致现有服务端**重复累加两次**！请利用 `state.seen: BTreeMap<u64, u64>`（记录已处理 `req_id -> 当时累加后的 total`）：

- 若 `req_id` 已在 `state.seen` 中，**不再修改 `state.total`**，直接返回当初记录的结果值；
- 若首次见到 `req_id`，将 `state.total` 加上 `delta`，把 `(req_id, state.total)` 存入 `state.seen` 并返回最新 `state.total`。

### 编写多种子高丢包确定性扫测桩

**编号**：A3｜**文件**：[src/task_a.rs](src/task_a.rs)｜**函数**：`sim_lossy_rpc_seed_sweep`

补全测试桩：对种子 `for seed in 1..=8u64`，每次配置 `let mut cfg = Config::default(); cfg.net.packet_loss_rate = 0.35;`，在 `Runtime::with_seed_and_config(seed, cfg)` 中调用辅助集群运行器 `run_add_cluster_session(&[10, 20, 30, 40, 50]).await`，断言每次最终返回的序列严格等于 `vec![10, 30, 60, 100, 150]`（无论该种子在哪一拍丢请求或丢 ACK，最终状态零丢失、零重算）。

## 任务 B - 网络分区脑裂与纪元栅栏令牌

当主节点（Old Leader，纪元 `epoch = 1`）因网络分区（`clog_node`）与集群失联后，新主节点（New Leader，纪元 `epoch = 2`）接管并向存储节点写入了新值 `200`。随后网络恢复（`unclog_node`），旧主滞留在重传链路中的旧请求 `(epoch = 1, val = 100)` 姗姗来迟——若存储节点不验纪元，新数据就会被旧主的“僵尸写”静默回滚！

### 实现存储端纪元栅栏校验

**编号**：B1｜**文件**：[src/task_b.rs](src/task_b.rs)｜**函数**：`storage_accept_fenced_write(store, epoch, value)`

`FencedStore` 维护最高已见纪元 `store.max_epoch` 与当前值 `store.value`：

- 若来包 `epoch < store.max_epoch`，拒绝写入，保持原状态不变并返回 `(false, store.max_epoch, store.value)`；
- 若 `epoch >= store.max_epoch`，更新 `store.max_epoch = epoch`、`store.value = value`，返回 `(true, store.max_epoch, store.value)`。

### 编写网络分区与恢复故障注入仿真桩

**编号**：B2｜**文件**：[src/task_b.rs](src/task_b.rs)｜**函数**：`sim_partition_zombie_leader`

在 `Runtime::with_seed_and_config(7, Config::default())` 中复现并验证分区脑裂防护（可直接使用本文件已封装好的节点辅助函数 `spawn_storage_node` 与 `send_fenced_write`）：

1. 启动存储节点 `store_node`（`10.0.2.10:9001`）、旧主节点 `old_leader`（`10.0.2.11:9001`）与新主节点 `new_leader`（`10.0.2.12:9001`）；
2. 调用 `NetSim::current().clog_node(old_leader.id());` 将旧主断网隔离，随后在 `old_leader` 上后台发起重试写入 `(epoch = 1, value = 100)`；
3. 让虚拟时间推进 `100ms` 后，在 `new_leader` 上完成写入 `(epoch = 2, value = 200)` 并断言成功受理；
4. 调用 `NetSim::current().unclog_node(old_leader.id());` 愈合网络分区，等待旧主的迟到写完成交互后，断言旧主写被栅栏拒绝（`accepted == false`），且存储节点最终状态仍锁定在 `(2, 200)`。

## 任务 C - 非确定性污染排查与断电重启 WAL 恢复

最后两题直击确定性仿真的两条生命线：**消灭宿主随机污染**与**节点硬崩溃（`kill` + `restart`）下的持久化恢复**。

### 消除破坏双跑确定性的宿主随机源

**编号**：C1｜**文件**：[src/task_c.rs](src/task_c.rs)｜**函数**：`deterministic_batch_plan(targets, base_ms)`

`Runtime::check_determinism` 会用同一种子连跑两遍代码并比对随机调用轨迹。当前函数犯了两个典型违规：

1. 先把节点列表塞进 `std::collections::HashMap` 再遍历输出——`HashMap` 默认从宿主 OS 抽取真随机哈希种子，两遍遍历顺序不同！
2. 用 `std::time::SystemTime::now()` 的纳秒尾数算退避抖动——引入了真实物理墙钟！

请将容器替换为有序的 `std::collections::BTreeMap`（按 `node_id` 升序去重保留最新权重 `weight`），并用本关封装的受控随机接口 `let jitter = rand_below(10);`（在仿真模式下直通 `madsim::rand::thread_rng().gen_range(0..10)`）计算每个节点的延迟 `base_ms + weight * 5 + jitter`，使 `Runtime::check_determinism` 双跑逐比特完全一致。

### 修复节点断电重启下的预写日志顺序与恢复

**编号**：C2｜**文件**：[src/task_c.rs](src/task_c.rs)｜**函数**：`wal_handle_and_recover(mem_state, wal, incoming)`

在验收桩中，监督者会在服务端刚处理完若干写入后突然调用 `Handle::current().kill(srv_id)` 强杀节点（清空易失内存 `mem_state`），紧接着调用 `Handle::current().restart(srv_id)` 重新拉起。当前函数存在两处致命持久化缺陷：

1. 重启后（当 `mem_state.recovered == false` 时）没有从持久化介质 `wal: &DurableWal` 回放历史日志条目来重建 `mem_state.kv`；
2. 处理新写请求 `Some((key, val))` 时，只更新了易失内存 `mem_state.kv`，**漏掉了调用 `wal.append(key, val)` 落盘持久化**，导致收到 `Ack` 的已提交数据在 `kill` + `restart` 后凭空蒸发！

请补齐启动时的首次 WAL 回放恢复（置 `mem_state.recovered = true`）以及写入时的先追加 WAL 再更新内存逻辑（当 `incoming` 为 `None` 时仅执行恢复并返回当前键值表快照）。

## 思考题

1. 对比阶段 4 的 `Loom` 与本阶段的 `MadSim`：两者都在单线程内接管并发调度，为什么 `Loom` 能宣称“小模型全交错穷举”，而 `MadSim` 走的是“单种子随机抽样 + 百分百确定性重放”？
2. 在任务 A 中，如果客户端在超时重发时每次都换一个新的 `req_id`（而不是复用原 `req_id`），服务端的幂等表 `seen` 还能挡住回程 ACK 丢包造成的重复扣款吗？
3. 为什么 `Runtime::check_determinism` 只要跑两遍同一种子就能揪出绝大多数隐藏的宿主非确定性泄漏？
