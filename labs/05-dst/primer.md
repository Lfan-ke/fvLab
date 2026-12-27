# 阶段导读

本册是阶段 5 的入门导读，介绍确定性仿真测试（Deterministic Simulation Testing，DST）的起源、`MadSim` 接管异步调度与虚拟时钟的底层原理、核心故障注入接口以及破坏确定性的隐蔽陷阱。动手前可先在「3 示例」页签阅读 [src/example.rs](src/example.rs)，再依次完成 [src/task_a.rs](src/task_a.rs)、[src/task_b.rs](src/task_b.rs) 与 [src/task_c.rs](src/task_c.rs)。

## 历史沿革与当下生态

### 为什么异步网络与超时重传让传统测试束手无策

阶段 4 的 `Loom` 能在小规模原子指令上穷举全部 C11 交错，但面对跨节点网络通信、异步 `io_uring`/Socket 超时定时器、丢包重传与节点断电重启时，立刻撞上三座大山：

- **组合空间彻底失控**：哪怕只有 3 个异步节点、几十条网络报文与重传定时器，可能的交错与丢包排列也远超宇宙原子总数，任何穷举型模型检验器都会在源码层当场爆内存。
- **真实物理时钟太慢**：一个分布式租约过期或 TCP 重传退避往往设定在几秒到几十秒；如果在真实操作系统里跑一万组超时故障测试，光等 `sleep` 就要耗掉几天时间。
- **偶发故障无法复现（Heisenbug）**：受宿主内核线程调度、网卡队列抖动与系统熵源干扰，CI 凌晨三点偶发挂掉一次的脑裂故障，第二天本地重跑一万遍也复现不出来。

### 从 FoundationDB 到 MadSim 的确定性革命

- **FoundationDB 的工业奇迹**：2010 年前后，FoundationDB 团队在编写商业分布式事务存储之前，先用单线程 Actor 框架（Flow）造了一台**全确定性离散事件仿真器**——把集群所有节点塞进**同一个单核操作系统线程**，用优先队列驱动的**虚拟时钟**取代物理时间，用单个 64 位整数种子（`seed`）控制所有异步任务唤醒次序、网络延迟、丢包、断网分区与机器断电。上线前他们在仿真器里累计跑了相当于数十万小时的极端混沌故障，每次挂掉只需记下那一个 `u64` 种子，就能在任意开发机上精确到每一个字节地百分百重放现场。此后 TigerBeetle（VOPR）、sled、Antithesis 等系统相继沿袭这一范式。
- **Rust 生态与 `MadSim`**：在 Rust 异步生态（`tokio`）中，清华大学与 RisingWave 流数据库团队开源了 [madsim-rs/madsim](https://github.com/madsim-rs/madsim)（Magical Deterministic Simulator）。它提供了与 `tokio` 高度同构的异步任务、虚拟时间、虚拟网络（`Endpoint` / `TcpStream` / `UdpSocket`）与底层 `libc` 拦截层，如今已是 RisingWave、OpenDAL 等大型 Rust 基础设施的核心混沌回归底座。

## 核心心智模型

### 离散事件虚拟时钟是怎么做到“一毫秒跑完两小时”的

在真实操作系统里，`sleep(Duration::from_secs(3600))` 会让线程真正挂起等待物理晶振走过 3600 秒。而在 `MadSim` 的单线程仿真运行时（`Runtime`）内部：

1. 所有虚拟节点上的异步 `Future` 都注册在同一个确定性调度器下；
2. 当所有就绪任务都推进到 `.await` 挂起点（都在等网络包或定时器）时，调度器**绝不傻等物理时间流逝**，而是直接从事件最小堆里弹出“下一个最早到期的定时器或网络送达事件”（例如 `+3600s`），**瞬间把全局虚拟时钟拨到那一刻**并唤醒对应任务；
3. 当没有任何可运行任务且事件堆已空（说明代码写出了无限互等死锁）时，`MadSim` 不会卡死挂起，而是立即 `panic!` 报错终止。

### 决定一切的单一整数种子与双跑确定性自检

在 `Runtime::with_seed_and_config(seed, config)` 中，同一个 `seed: u64` 同时接管了四件事：

| 被接管维度 | 真实 OS 行为 | `MadSim` 仿真行为 |
| :--: | :--: | :--: |
| 异步任务调度序 | 多核抢占随机唤醒 | 单线程由 `seed` 伪随机决定同拍就绪任务轮询次序 |
| 网络延迟与丢包 | 物理网卡不可控抖动 | 按 `Config.net` 的 `send_latency` 与 `packet_loss_rate` 由 `seed` 精确抽样 |
| 虚拟时钟推进 | 随硬件墙钟缓慢流逝 | 事件驱动零等待跳变，无就绪事件立刻判死锁 |
| 伪随机熵源 | `/dev/urandom` 真随机 | `madsim::rand::thread_rng()` 完全绑定到当前 `seed` |

更狠的是，`MadSim` 内置了 **`Runtime::check_determinism(seed, config, || async { ... })`**：它会在后台用**同一个 `seed` 连跑两遍**你的仿真闭包——第一遍录下每一次内部随机抽样与调度轨迹，第二遍逐拍比对；只要你的业务代码偷偷引入了任何一丝外部非确定性（例如遍历默认随机哈希种子的 `std::collections::HashMap` 后按遍历顺序发包，或读取了物理墙钟 `SystemTime::now()`），第二遍轨迹一旦偏离就会当场抓获报错！

## 基础语法与常用接口速查

### 运行时、虚拟节点与时钟原语

| 接口 | 作用 | 说明 |
| :--: | :--: | :--: |
| `Runtime::with_seed_and_config(seed, cfg)` | 创建指定种子的仿真运行时 | `cfg.net.packet_loss_rate = 0.35` 可开启 35% 随机丢包 |
| `rt.set_time_limit(Duration::from_secs(30))` | 设置虚拟时间上限 | 防止错误重传写死循环耗尽时间 |
| `rt.block_on(async { ... })` | 驱动顶层控制协程执行 | 无任何可推进事件且未完成时自动报错 |
| `Runtime::check_determinism(seed, cfg, f)` | 双跑校验确定性 | 自动检测 `HashMap` 随机序或外部熵泄漏 |
| `Handle::current().create_node()` | 创建带独立 IP 的虚拟节点 | 链式配置 `.name("srv").ip(ip).init(move \|\| ...).build()` |
| `madsim::time::sleep(dur).await` | 虚拟时钟休眠 | 零物理等待直接推进仿真时钟 |
| `madsim::time::timeout(dur, fut).await` | 异步超时包装 | 到期未完成返回 `Err(Elapsed)`，用于实现超时重传（RTO） |
| `madsim::rand::thread_rng()` | 获取受控确定性随机数生成器 | 配合 `madsim::rand::Rng`（或本关 `specs::sim::rand_below`）生成确定性退避抖动 |

### 虚拟网络与混沌故障注入接口

| 接口 | 作用 | 说明 |
| :--: | :--: | :--: |
| `Endpoint::bind(addr).await` | 在当前虚拟节点绑定通信端点 | 必须在对应节点的 `spawn` / `init` 异步上下文中调用 |
| `ep.send_to(dst_addr, tag, &bytes).await` | 发送带 `u64` 标签的消息包 | 受网络模拟器的延迟、丢包与链路阻断控制 |
| `ep.recv_from(tag, &mut buf).await` | 接收匹配 `tag` 的消息包 | 返回 `Ok((len, src_addr))` |
| `NetSim::current().clog_node(id)` | 隔离节点双向网络（注入分区） | 该节点发出的包与发往该节点的包全部静默丢弃 |
| `NetSim::current().unclog_node(id)` | 恢复节点网络连通（分区愈合） | 亦可按单向链路调用 `clog_link(src, dst)` / `unclog_link(src, dst)` |
| `Handle::current().kill(id)` | 模拟节点瞬间断电崩溃 | 立即强杀该节点上所有正在运行的异步任务，未持久化内存态清零 |
| `Handle::current().restart(id)` | 模拟节点重启恢复 | 重新执行该节点在 `NodeBuilder::init(...)` 中注册的启动闭包 |

## 无剧透基础小例子

下面的最小示例创建两个虚拟节点、注入一次网络阻断与恢复，并在不到 1 毫秒真实时间内走完数秒虚拟超时重传：

```rust
#[cfg(all(test, madsim))]
mod toy_dst {
    use std::net::SocketAddr;
    use std::time::Duration;
    use madsim::net::{Endpoint, NetSim};
    use madsim::runtime::Runtime;
    use madsim::time::{sleep, timeout};
    use madsim::Config;

    #[test]
    fn toy_deterministic_partition_heal() {
        let rt = Runtime::with_seed_and_config(42, Config::default());
        rt.block_on(async {
            let h = madsim::runtime::Handle::current();
            let srv_addr: SocketAddr = "10.0.0.1:8000".parse().unwrap();
            let cli_addr: SocketAddr = "10.0.0.2:8000".parse().unwrap();

            let srv = h.create_node().ip(srv_addr.ip()).build();
            let cli = h.create_node().ip(cli_addr.ip()).build();

            srv.spawn(async move {
                let ep = Endpoint::bind(srv_addr).await.unwrap();
                let mut buf = [0u8; 8];
                let (n, peer) = ep.recv_from(1, &mut buf).await.unwrap();
                ep.send_to(peer, 1, &buf[..n]).await.unwrap();
            });

            sleep(Duration::from_millis(5)).await;
            NetSim::current().clog_node(srv.id());   // 注入断网故障

            let task = cli.spawn(async move {
                let ep = Endpoint::bind(cli_addr).await.unwrap();
                let mut buf = [0u8; 8];
                loop {
                    ep.send_to(srv_addr, 1, b"hello").await.unwrap();
                    if let Ok(Ok((n, _))) = timeout(Duration::from_secs(1), ep.recv_from(1, &mut buf)).await {
                        assert_eq!(&buf[..n], b"hello");
                        break;
                    }
                }
            });

            sleep(Duration::from_secs(2)).await;     // 虚拟时间瞬间走过 2 秒（客户端已超时重试）
            NetSim::current().unclog_node(srv.id()); // 恢复网络
            task.await.unwrap();
        });
    }
}
```

## 新手常见踩坑点

- **误用 `std::thread::sleep` 代替 `madsim::time::sleep`**：`std::thread::sleep` 会真的卡死宿主物理线程且不会推进虚拟时钟；在仿真协程内一律使用 `madsim::time::{sleep, timeout}`。
- **在顶层控制协程直接 `Endpoint::bind` 节点 IP**：顶层 `rt.block_on(...)` 运行在编号为 `0` 的监督者上下文中，而某个虚拟 IP（如 `10.0.0.1`）属于 `create_node().ip(...)` 创建的子节点，必须在该节点的 `node.spawn(...)` 或 `.init(...)` 内调用 `Endpoint::bind`。
- **只给客户端加了超时重传，却忘了服务端幂等去重**：当请求实际已到达服务端并执行完毕、仅仅是**回程的 ACK 包丢了**时，客户端重传会导致非幂等操作（如余额累加、偏移推进）被重复执行两次！同时客户端收到迟到的旧序号 ACK 时也必须核对 `req_id` 过滤掉。
- **遍历 `std::collections::HashMap` 决定网络发包或异步执行顺序**：标准库 `HashMap` 每次创建都从宿主操作系统抽取真随机哈希种子，导致同一 `seed` 下两次运行遍历顺序不同，直接被 `Runtime::check_determinism` 判为非确定性违例。需要确定性顺序时优先用 `BTreeMap`，或使用固定种子的哈希器。
- **为了重启恢复把易失状态留在单次 `spawn` 局部变量里**：`Handle::kill(id)` 会销毁该节点全部运行中任务；要想支持 `Handle::restart(id)` 自动拉起服务，必须把服务主循环注册在 `create_node().init(move || { ... })` 中，并将预写日志（WAL）先刷入持久化模拟介质再回复客户端 `Ack`。
- **跨平台执行说明**：`MadSim` 底层依赖 POSIX/Linux 系统层钩子，Linux 与 macOS 原生直跑；在 Windows 下执行 `python fvlab.py check 05-dst`（或点 TUI 验收方框）会自动转入 WSL 执行并将编译缓存持久化于 `~/.cache/fvlab`。

## 进入实战

读完本册后，切到 TUI 的「2 题目」页签（或打开 [guide.md](guide.md)）完成本关的 7 道渐进式故障仿真任务。
