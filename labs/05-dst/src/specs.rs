//! 只读双模仿真适配层、线协议编解码与权威故障注入验收桩（请勿修改本文件）。

use std::collections::BTreeMap;
#[cfg(madsim)]
use std::sync::Arc;
use std::sync::Mutex;

/// 双模异步时间与网络门面：
/// - 开启 `--cfg madsim` 时直通 `madsim` 的确定性虚拟时钟、虚拟网络与受控伪随机源；
/// - 常规 `not(madsim)` 编译时提供同签名轻量类型，确保 Windows / macOS / Linux 下 `cargo test` 与 IDE 类型补全开箱即用。
///
/// HB Hint（`MadSim` 底层接管原理与两处漏网边界）：
/// 1. 单字节时空异或指纹（`madsim/src/sim/rand.rs` `GlobalRng::with`）：每次抽随机数都记录
///    `v = rng_clone.gen::<u8>() ^ fold_xor(virtual_time.elapsed().as_nanos())`，把伪随机步数与虚拟时钟纳秒时刻绑死；
///    `Runtime::check_determinism` 分两次独立线程同种子运行，只要任意一拍随机调用次序或虚拟时刻偏移 1ns 立即精准报错。
/// 2. 动态链接符号劫持与 `vDSO` 盲区：`MadSim` 导出同名 C 符号 `getrandom`/`getentropy` 截胡 `HashMap` 哈希种子，
///    但线程局部变量只初始化一次，且 Linux `SystemTime::now()`（`clock_gettime`）直读用户态 `vDSO` 共享页绕过系统调用，故业务代码严禁混用无序 `HashMap` 与物理墙钟。
#[cfg(madsim)]
pub mod sim {
    pub use madsim::Config;
    pub use madsim::net::{Endpoint, NetSim};
    pub use madsim::runtime::{Handle, NodeHandle, Runtime};
    pub use madsim::time::{Duration, Instant, sleep, timeout};

    pub fn rand_below(upper_exclusive: u64) -> u64 {
        use madsim::rand::Rng;
        assert!(upper_exclusive > 0);
        madsim::rand::thread_rng().gen_range(0..upper_exclusive)
    }
}

#[cfg(not(madsim))]
pub mod sim {
    use std::future::Future;
    use std::io;
    use std::net::SocketAddr;
    use std::pin::Pin;
    use std::task::{Context, Poll};
    pub use std::time::{Duration, Instant};

    #[derive(Clone, Default)]
    pub struct Endpoint;

    impl Endpoint {
        pub async fn bind(_addr: SocketAddr) -> io::Result<Self> {
            Ok(Self)
        }

        pub async fn send_to(&self, _dst: SocketAddr, _tag: u64, _data: &[u8]) -> io::Result<()> {
            Ok(())
        }

        pub async fn recv_from(&self, _tag: u64, _buf: &mut [u8]) -> io::Result<(usize, SocketAddr)> {
            Err(io::Error::new(io::ErrorKind::TimedOut, "stub endpoint"))
        }
    }

    #[derive(Debug)]
    pub struct Elapsed;

    pub async fn sleep(_dur: Duration) {}

    pub async fn timeout<F: Future>(_dur: Duration, fut: F) -> Result<F::Output, Elapsed> {
        struct PollOnce<F>(F);
        impl<F: Future + Unpin> Future for PollOnce<F> {
            type Output = Result<F::Output, Elapsed>;
            fn poll(mut self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Self::Output> {
                match Pin::new(&mut self.0).poll(cx) {
                    Poll::Ready(v) => Poll::Ready(Ok(v)),
                    Poll::Pending => Poll::Ready(Err(Elapsed)),
                }
            }
        }
        PollOnce(Box::pin(fut)).await
    }

    pub fn rand_below(upper_exclusive: u64) -> u64 {
        assert!(upper_exclusive > 0);
        0
    }
}

// ============================================================================
// 任务 A 协议与状态定义：高丢包 RPC（请求 16 字节，响应 16 字节）
// ============================================================================

pub const RPC_TAG: u64 = 0xA1;

pub fn encode_add_req(req_id: u64, delta: u64) -> [u8; 16] {
    let mut out = [0u8; 16];
    out[..8].copy_from_slice(&req_id.to_le_bytes());
    out[8..].copy_from_slice(&delta.to_le_bytes());
    out
}

pub fn decode_add_req(raw: &[u8]) -> Option<(u64, u64)> {
    if raw.len() != 16 {
        return None;
    }
    let req_id = u64::from_le_bytes(raw[..8].try_into().ok()?);
    let delta = u64::from_le_bytes(raw[8..].try_into().ok()?);
    Some((req_id, delta))
}

pub fn encode_add_ack(req_id: u64, total: u64) -> [u8; 16] {
    encode_add_req(req_id, total)
}

pub fn decode_add_ack(raw: &[u8]) -> Option<(u64, u64)> {
    decode_add_req(raw)
}

#[derive(Debug, Default, Clone)]
pub struct DedupServerState {
    pub total: u64,
    /// 记录已执行过的 `req_id -> 执行该请求后的 total`
    pub seen: BTreeMap<u64, u64>,
}

impl DedupServerState {
    pub fn new() -> Self {
        Self::default()
    }
}

#[cfg(madsim)]
pub async fn run_add_cluster_session(deltas: &[u64]) -> Vec<u64> {
    use std::net::SocketAddr;
    use sim::{Duration, Endpoint, Handle};

    let handle = Handle::current();
    let srv_addr: SocketAddr = "10.0.0.1:9000".parse().unwrap();
    let cli_addr: SocketAddr = "10.0.0.2:9000".parse().unwrap();

    let srv = handle.create_node().name("rpc-srv").ip(srv_addr.ip()).build();
    let cli = handle.create_node().name("rpc-cli").ip(cli_addr.ip()).build();

    srv.spawn(async move {
        let ep = Endpoint::bind(srv_addr).await.unwrap();
        let mut state = DedupServerState::new();
        let mut buf = [0u8; 32];
        loop {
            if let Ok((n, peer)) = ep.recv_from(RPC_TAG, &mut buf).await {
                if let Some((req_id, delta)) = decode_add_req(&buf[..n]) {
                    let cur_total =
                        crate::task_a::server_apply_idempotent(&mut state, req_id, delta);
                    let ack = encode_add_ack(req_id, cur_total);
                    let _ = ep.send_to(peer, RPC_TAG, &ack).await;
                }
            }
        }
    });

    sim::sleep(Duration::from_millis(5)).await;
    let reqs = deltas.to_vec();
    cli.spawn(async move {
        let ep = Endpoint::bind(cli_addr).await.unwrap();
        let mut out = Vec::with_capacity(reqs.len());
        for (idx, delta) in reqs.into_iter().enumerate() {
            let req_id = (idx as u64) + 1;
            let total = crate::task_a::client_call_with_retry(
                &ep,
                srv_addr,
                req_id,
                delta,
                Duration::from_millis(80),
                64,
            )
            .await
            .expect("RPC exceeded max_attempts under packet loss");
            out.push(total);
        }
        out
    })
    .await
    .unwrap()
}

// ============================================================================
// 任务 B 协议与状态定义：网络分区脑裂与纪元栅栏存储节点
// ============================================================================

pub const FENCE_TAG: u64 = 0xB1;

#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
pub struct FencedStore {
    pub max_epoch: u64,
    pub value: u64,
}

impl FencedStore {
    pub fn new() -> Self {
        Self::default()
    }
}

pub fn encode_fenced_write(epoch: u64, value: u64) -> [u8; 16] {
    encode_add_req(epoch, value)
}

pub fn decode_fenced_write(raw: &[u8]) -> Option<(u64, u64)> {
    decode_add_req(raw)
}

pub fn encode_fenced_resp(accepted: bool, max_epoch: u64, value: u64) -> [u8; 17] {
    let mut out = [0u8; 17];
    out[0] = u8::from(accepted);
    out[1..9].copy_from_slice(&max_epoch.to_le_bytes());
    out[9..17].copy_from_slice(&value.to_le_bytes());
    out
}

pub fn decode_fenced_resp(raw: &[u8]) -> Option<(bool, u64, u64)> {
    if raw.len() != 17 {
        return None;
    }
    let accepted = raw[0] != 0;
    let max_epoch = u64::from_le_bytes(raw[1..9].try_into().ok()?);
    let value = u64::from_le_bytes(raw[9..17].try_into().ok()?);
    Some((accepted, max_epoch, value))
}

#[cfg(madsim)]
pub fn spawn_storage_node(
    store_addr: std::net::SocketAddr,
    shared: Arc<Mutex<FencedStore>>,
) -> sim::NodeHandle {
    let node = sim::Handle::current()
        .create_node()
        .name("fenced-store")
        .ip(store_addr.ip())
        .build();
    node.spawn(async move {
        let ep = sim::Endpoint::bind(store_addr).await.unwrap();
        let mut buf = [0u8; 32];
        loop {
            if let Ok((n, peer)) = ep.recv_from(FENCE_TAG, &mut buf).await {
                if let Some((epoch, val)) = decode_fenced_write(&buf[..n]) {
                    let (ok, cur_ep, cur_val) = {
                        let mut guard = shared.lock().unwrap();
                        crate::task_b::storage_accept_fenced_write(&mut guard, epoch, val)
                    };
                    let resp = encode_fenced_resp(ok, cur_ep, cur_val);
                    let _ = ep.send_to(peer, FENCE_TAG, &resp).await;
                }
            }
        }
    });
    node
}

#[cfg(madsim)]
pub async fn send_fenced_write(
    ep: &sim::Endpoint,
    store_addr: std::net::SocketAddr,
    epoch: u64,
    value: u64,
) -> (bool, u64, u64) {
    let pkt = encode_fenced_write(epoch, value);
    let mut buf = [0u8; 32];
    loop {
        ep.send_to(store_addr, FENCE_TAG, &pkt).await.unwrap();
        if let Ok(Ok((n, _))) =
            sim::timeout(sim::Duration::from_millis(60), ep.recv_from(FENCE_TAG, &mut buf)).await
        {
            if let Some(res) = decode_fenced_resp(&buf[..n]) {
                return res;
            }
        }
    }
}

// ============================================================================
// 任务 C 状态定义：节点断电重启（kill/restart）与持久化预写日志（DurableWal）
// ============================================================================

#[derive(Debug, Default, Clone)]
pub struct VolatileNodeMem {
    pub recovered: bool,
    pub kv: BTreeMap<u32, u64>,
}

impl VolatileNodeMem {
    pub fn new() -> Self {
        Self::default()
    }
}

#[derive(Debug, Default)]
pub struct DurableWal {
    entries: Mutex<Vec<(u32, u64)>>,
}

impl DurableWal {
    pub fn new() -> Self {
        Self::default()
    }

    /// 写入一条掉电不丢失的持久化预写日志记录。
    pub fn append(&self, key: u32, value: u64) {
        self.entries.lock().unwrap().push((key, value));
    }

    /// 读取磁盘上已持久化的全部 WAL 历史记录（按追加先后顺序）。
    pub fn replay_entries(&self) -> Vec<(u32, u64)> {
        self.entries.lock().unwrap().clone()
    }
}

// ============================================================================
// 权威只读验收桩（由 fvlab.py check 05-dst 定向驱动）
// ============================================================================

#[cfg(all(test, madsim))]
mod verify_dst_harnesses {
    use super::*;
    use std::net::SocketAddr;
    use sim::{Config, Duration, Endpoint, Handle, NetSim, Runtime};

    #[test]
    fn verify_a1_client_retry_and_stale_ack() {
        for seed in [3u64, 19, 42] {
            let mut cfg = Config::default();
            cfg.net.packet_loss_rate = 0.40;
            let mut rt = Runtime::with_seed_and_config(seed, cfg);
            rt.set_time_limit(Duration::from_secs(30));

            rt.block_on(async {
                let h = Handle::current();
                let srv_addr: SocketAddr = "10.0.1.1:9100".parse().unwrap();
                let cli_addr: SocketAddr = "10.0.1.2:9100".parse().unwrap();

                let srv = h.create_node().ip(srv_addr.ip()).build();
                let cli = h.create_node().ip(cli_addr.ip()).build();

                srv.spawn(async move {
                    let ep = Endpoint::bind(srv_addr).await.unwrap();
                    let mut buf = [0u8; 32];
                    while let Ok((n, peer)) = ep.recv_from(RPC_TAG, &mut buf).await {
                        if let Some((req_id, delta)) = decode_add_req(&buf[..n]) {
                            // 故意先混发一帧旧序号 req_id - 1 的干扰 ACK，检验客户端是否过滤旧包
                            if req_id > 1 {
                                let stale = encode_add_ack(req_id - 1, 999_999);
                                let _ = ep.send_to(peer, RPC_TAG, &stale).await;
                            }
                            let ok = encode_add_ack(req_id, delta * 10);
                            let _ = ep.send_to(peer, RPC_TAG, &ok).await;
                        }
                    }
                });

                sim::sleep(Duration::from_millis(5)).await;
                let out = cli
                    .spawn(async move {
                        let ep = Endpoint::bind(cli_addr).await.unwrap();
                        assert_eq!(
                            crate::task_a::client_call_with_retry(
                                &ep,
                                srv_addr,
                                1,
                                7,
                                Duration::from_millis(50),
                                0,
                            )
                            .await,
                            None
                        );
                        let r1 = crate::task_a::client_call_with_retry(
                            &ep,
                            srv_addr,
                            1,
                            7,
                            Duration::from_millis(50),
                            64,
                        )
                        .await;
                        let r2 = crate::task_a::client_call_with_retry(
                            &ep,
                            srv_addr,
                            2,
                            9,
                            Duration::from_millis(50),
                            64,
                        )
                        .await;
                        (r1, r2)
                    })
                    .await
                    .unwrap();
                assert_eq!(out, (Some(70), Some(90)));
            });
        }
    }

    #[test]
    fn verify_a2_server_idempotent_dedup() {
        let mut st = DedupServerState::new();
        assert_eq!(crate::task_a::server_apply_idempotent(&mut st, 1, 25), 25);
        // 模拟回程 ACK 丢包后客户端重传 req_id=1
        assert_eq!(crate::task_a::server_apply_idempotent(&mut st, 1, 25), 25);
        assert_eq!(crate::task_a::server_apply_idempotent(&mut st, 2, 15), 40);
        // 模拟迟到的旧重传包 req_id=1 再次到达：必须返回当初 req_id=1 对应的值 25，且总账保持 40！
        assert_eq!(crate::task_a::server_apply_idempotent(&mut st, 1, 25), 25);
        assert_eq!(st.total, 40);
    }

    #[test]
    fn verify_b1_fenced_storage() {
        let mut store = FencedStore::new();
        assert_eq!(
            crate::task_b::storage_accept_fenced_write(&mut store, 2, 200),
            (true, 2, 200)
        );
        // 旧主迟到的僵尸写 (epoch=1) 必须被拒绝
        assert_eq!(
            crate::task_b::storage_accept_fenced_write(&mut store, 1, 100),
            (false, 2, 200)
        );
        assert_eq!(store, FencedStore { max_epoch: 2, value: 200 });
        // 同纪元合法后续写与更高纪元写均应受理
        assert_eq!(
            crate::task_b::storage_accept_fenced_write(&mut store, 2, 250),
            (true, 2, 250)
        );
        assert_eq!(
            crate::task_b::storage_accept_fenced_write(&mut store, 5, 500),
            (true, 5, 500)
        );
    }

    #[test]
    fn verify_c1_check_determinism() {
        for seed in [11u64, 99, 2027] {
            let sample = vec![(30u32, 2u64), (10, 4), (20, 1), (10, 6)];
            let plan_a = Runtime::check_determinism(seed, Config::default(), || async {
                let s = vec![(30u32, 2u64), (10, 4), (20, 1), (10, 6)];
                let p1 = crate::task_c::deterministic_batch_plan(&s, 50);
                let step_ms = p1.first().map(|&(_, d)| (d % 50) + 1).unwrap_or(10);
                sim::sleep(Duration::from_millis(step_ms)).await;
                let p2 = crate::task_c::deterministic_batch_plan(&s, 100);
                (p1, p2)
            });
            // 独立重跑同一个 seed，返回值也必须逐元素完全相等
            let rt_b = Runtime::with_seed_and_config(seed, Config::default());
            let plan_b = rt_b.block_on(async {
                let p1 = crate::task_c::deterministic_batch_plan(&sample, 50);
                let step_ms = p1.first().map(|&(_, d)| (d % 50) + 1).unwrap_or(10);
                sim::sleep(Duration::from_millis(step_ms)).await;
                let p2 = crate::task_c::deterministic_batch_plan(&sample, 100);
                (p1, p2)
            });
            assert_eq!(
                plan_a, plan_b,
                "same seed {seed} produced different batch plans across two runs!"
            );

            let keys: Vec<u32> = plan_a.0.iter().map(|(k, _)| *k).collect();
            assert_eq!(
                keys,
                vec![10, 20, 30],
                "keys must be deduplicated in ascending BTreeMap order"
            );
            for &(id, delay) in &plan_a.0 {
                let w = match id {
                    10 => 6,
                    20 => 1,
                    30 => 2,
                    _ => unreachable!(),
                };
                let lo = 50 + w * 5;
                assert!(
                    (lo..lo + 10).contains(&delay),
                    "node {id} delay {delay} out of expected [{lo}, {})",
                    lo + 10
                );
            }
        }
    }

    #[test]
    fn verify_c2_crash_restart_wal_durability() {
        let mut cfg = Config::default();
        cfg.net.packet_loss_rate = 0.20;
        let mut rt = Runtime::with_seed_and_config(2026, cfg);
        rt.set_time_limit(Duration::from_secs(30));

        rt.block_on(async {
            let h = Handle::current();
            let srv_addr: SocketAddr = "10.0.3.1:9300".parse().unwrap();
            let cli_addr: SocketAddr = "10.0.3.2:9300".parse().unwrap();
            let wal = Arc::new(DurableWal::new());
            let wal_srv = wal.clone();

            // 使用 NodeBuilder::init 注册节点主程序：每次 Handle::restart 都会以全新空的 VolatileNodeMem 重新拉起
            let srv = h
                .create_node()
                .name("wal-srv")
                .ip(srv_addr.ip())
                .init(move || {
                    let wal_inner = wal_srv.clone();
                    async move {
                        let ep = Endpoint::bind(srv_addr).await.unwrap();
                        let mut mem = VolatileNodeMem::new();
                        // 启动即触发一次恢复检查
                        let _ = crate::task_c::wal_handle_and_recover(&mut mem, &wal_inner, None);
                        let mut buf = [0u8; 32];
                        while let Ok((n, peer)) = ep.recv_from(0xC2, &mut buf).await {
                            if n == 1 && buf[0] == 0xFF {
                                // 查询键 1 与键 2 的当前值
                                let snap = crate::task_c::wal_handle_and_recover(
                                    &mut mem,
                                    &wal_inner,
                                    None,
                                );
                                let v1 = snap.get(&1).copied().unwrap_or(0);
                                let v2 = snap.get(&2).copied().unwrap_or(0);
                                let reply = encode_add_ack(v1, v2);
                                let _ = ep.send_to(peer, 0xC2, &reply).await;
                            } else if let Some((k64, val)) = decode_add_req(&buf[..n]) {
                                let _ = crate::task_c::wal_handle_and_recover(
                                    &mut mem,
                                    &wal_inner,
                                    Some((k64 as u32, val)),
                                );
                                let ack = encode_add_ack(k64, val);
                                let _ = ep.send_to(peer, 0xC2, &ack).await;
                            }
                        }
                    }
                })
                .build();

            let cli = h.create_node().name("wal-cli").ip(cli_addr.ip()).build();
            sim::sleep(Duration::from_millis(5)).await;

            // 阶段 1：写入 key=1 -> 111 与 key=2 -> 222 并等待客户端收到成功 ACK
            cli.spawn(async move {
                let ep = Endpoint::bind(cli_addr).await.unwrap();
                let mut buf = [0u8; 32];
                for (k, v) in [(1u64, 111u64), (2, 222)] {
                    let pkt = encode_add_req(k, v);
                    loop {
                        ep.send_to(srv_addr, 0xC2, &pkt).await.unwrap();
                        if let Ok(Ok((n, _))) =
                            sim::timeout(Duration::from_millis(50), ep.recv_from(0xC2, &mut buf))
                                .await
                        {
                            if decode_add_ack(&buf[..n]) == Some((k, v)) {
                                break;
                            }
                        }
                    }
                }
            })
            .await
            .unwrap();

            // 阶段 2：注入硬断电崩溃并重启节点（易失内存 VolatileNodeMem 被彻底销毁重置！）
            NetSim::current().clog_node(srv.id());
            h.kill(srv.id());
            sim::sleep(Duration::from_millis(20)).await;
            h.restart(srv.id());
            NetSim::current().unclog_node(srv.id());
            sim::sleep(Duration::from_millis(10)).await;

            // 阶段 3：查询重启后的节点状态，已收到 ACK 的 (1->111, 2->222) 绝不能丢失！
            let (v1, v2) = cli
                .spawn(async move {
                    let ep = Endpoint::bind(cli_addr).await.unwrap();
                    let mut buf = [0u8; 32];
                    loop {
                        ep.send_to(srv_addr, 0xC2, &[0xFF]).await.unwrap();
                        if let Ok(Ok((n, _))) =
                            sim::timeout(Duration::from_millis(50), ep.recv_from(0xC2, &mut buf))
                                .await
                        {
                            if let Some(pair) = decode_add_ack(&buf[..n]) {
                                return pair;
                            }
                        }
                    }
                })
                .await
                .unwrap();

            assert_eq!(
                (v1, v2),
                (111, 222),
                "已收到 ACK 的写入在节点 kill + restart 后丢失（未持久化 WAL 或重启未回放 WAL）"
            );
        });
    }
}
