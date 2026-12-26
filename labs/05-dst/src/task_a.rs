//! 任务 A：35% 高丢包网络下的客户端超时重传、旧 ACK 过滤与服务端幂等去重。
//! 本文件需完成：client_call_with_retry（A1）、server_apply_idempotent（A2）、sim_lossy_rpc_seed_sweep（A3）。

use std::net::SocketAddr;

#[allow(unused_imports)]
use crate::specs::sim::{Duration, Endpoint, timeout};
use crate::specs::{DedupServerState, RPC_TAG, decode_add_ack, encode_add_req};

/// A1: 实现带超时重传（RTO）与过期序号过滤的客户端 RPC 调用。
///
/// 要求：
/// 1. 若 `max_attempts == 0` 直接返回 `None`；最多尝试发送 `max_attempts` 轮；
/// 2. 每轮调用 `ep.send_to(srv, RPC_TAG, &pkt).await` 发送请求后，使用 `timeout(rto, ep.recv_from(RPC_TAG, &mut buf)).await` 等待响应：
///    - 若超时，进入下一轮重发；
///    - 若在超时前收到报文但 `ack_id != req_id`（上一轮迟到的旧 ACK），**忽略该旧包并继续等待当前轮剩余响应**（或继续收包，切勿把旧包当成功结果返回！）；
///    - 若 `ack_id == req_id`，立即返回 `Some(total)`。
pub async fn client_call_with_retry(
    ep: &Endpoint,
    srv: SocketAddr,
    req_id: u64,
    delta: u64,
    rto: Duration,
    max_attempts: usize,
) -> Option<u64> {
    if max_attempts == 0 {
        return None;
    }

    // BUG: 只发了一次且没有用 `timeout(rto, ...)` 包裹接收，也没核对 `ack_id == req_id`！
    // 一旦该包在 35% 丢包网络中丢失，客户端永久挂起，MadSim 立即判定死锁！
    // let _ = rto;
    // let pkt = encode_add_req(req_id, delta);
    // ep.send_to(srv, RPC_TAG, &pkt).await.ok()?;
    // let mut buf = [0u8; 32];
    // let (n, _) = ep.recv_from(RPC_TAG, &mut buf).await.ok()?;
    // let (_ack_id, total) = decode_add_ack(&buf[..n])?;
    // Some(total)

    let pkt = encode_add_req(req_id, delta);
    let mut buf = [0u8; 32];

    for _ in 0..max_attempts {
        ep.send_to(srv, RPC_TAG, &pkt).await.ok()?;

        let outcome = timeout(rto, async {
            loop {
                let (n, _) = ep.recv_from(RPC_TAG, &mut buf).await.ok()?;
                let (ack_id, total) = decode_add_ack(&buf[..n])?;
                if ack_id == req_id {
                    return Some(total);
                }
                // 旧 ACK：忽略，继续在当前轮剩余时间内等
            }
        })
        .await;

        match outcome {
            Ok(Some(total)) => return Some(total),
            _ => continue,
        }
    }

    None

    // ===== HB 01 BEGIN =====
    // HB Hint（同窗口同时滤除迟到旧 ACK 与损坏残帧，避免 `?` 提前跳出白白消耗重传名额）：
    // 上方写法中 `decode_add_ack(&buf[..n])?` 若撞上链路上的半截损坏包会返回 `None` 结束当前轮并立刻触发重发；
    // 改用 `if let Some(...)` 可把畸形噪声帧与旧序号帧一并在同轮 `rto` 窗口内静默丢弃。
    // let pkt = encode_add_req(req_id, delta);
    // let mut buf = [0u8; 32];
    // for _ in 0..max_attempts {
    //     ep.send_to(srv, RPC_TAG, &pkt).await.ok()?;
    //     let wait_valid = async {
    //         loop {
    //             let (n, _) = ep.recv_from(RPC_TAG, &mut buf).await.ok()?;
    //             if let Some((ack_id, total)) = decode_add_ack(&buf[..n])
    //                 && ack_id == req_id
    //             {
    //                 return Some(total);
    //             }
    //         }
    //     };
    //     if let Ok(Some(total)) = timeout(rto, wait_valid).await {
    //         return Some(total);
    //     }
    // }
    // None
    // ===== HB 01 END =====

    // ===== HB 02 BEGIN =====
    // HB Hint（显式截止时刻 Deadline 扣减剩余窗口——与内核 `poll`/`epoll_wait` 被伪唤醒后重算剩余 `timeout` 同构）：
    // 不嵌套内层 `async` 块，而是用虚拟时钟 `Instant::now() + rto` 锁定本轮截止点，收到旧包后只等待 `deadline - now` 剩余时长。
    // let pkt = encode_add_req(req_id, delta);
    // let mut buf = [0u8; 32];
    // for _ in 0..max_attempts {
    //     ep.send_to(srv, RPC_TAG, &pkt).await.ok()?;
    //     let deadline = crate::specs::sim::Instant::now() + rto;
    //     loop {
    //         let rem = deadline.saturating_duration_since(crate::specs::sim::Instant::now());
    //         if rem.is_zero() {
    //             break;
    //         }
    //         let Ok( io_res ) = timeout(rem, ep.recv_from(RPC_TAG, &mut buf)).await else {
    //             break;
    //         };
    //         let (n, _) = io_res.ok()?;
    //         if let Some((ack_id, total)) = decode_add_ack(&buf[..n])
    //             && ack_id == req_id
    //         {
    //             return Some(total);
    //         }
    //     }
    // }
    // None
    // ===== HB 02 END =====

    // ===== HB 03 BEGIN =====
    // HB Hint（确定性有界退避 + 受控随机抖动 Backoff with Jitter）：
    // 真实分布式存储与内核网络栈为防分区恢复瞬间所有客户端同拍重发引发“惊群共振”，会在基础 `rto` 上叠加受 `seed` 控制的微小抖动。
    // let pkt = encode_add_req(req_id, delta);
    // let mut buf = [0u8; 32];
    // for attempt in 0..max_attempts {
    //     ep.send_to(srv, RPC_TAG, &pkt).await.ok()?;
    //     let jitter_ms = crate::specs::sim::rand_below(8);
    //     let step_rto = rto + Duration::from_millis(((attempt.min(3) as u64) * 10) + jitter_ms);
    //     if let Ok(Some(total)) = timeout(step_rto, async {
    //         loop {
    //             let (n, _) = ep.recv_from(RPC_TAG, &mut buf).await.ok()?;
    //             if let Some((ack_id, total)) = decode_add_ack(&buf[..n])
    //                 && ack_id == req_id
    //             {
    //                 return Some(total);
    //             }
    //         }
    //     })
    //     .await
    //     {
    //         return Some(total);
    //     }
    // }
    // None
    // ===== HB 03 END =====
}

/// A2: 实现服务端幂等累加——防止“请求已执行、回程 ACK 丢包”触发的客户端重传重复扣款。
///
/// 要求：
/// - 查询 `state.seen`（`BTreeMap<u64, u64>`）：若 `req_id` 已存在，不修改 `state.total`，直接返回当初记录的结果；
/// - 若首次处理该 `req_id`，令 `state.total += delta`，将 `(req_id, state.total)` 记入 `state.seen` 并返回 `state.total`。
pub fn server_apply_idempotent(state: &mut DedupServerState, req_id: u64, delta: u64) -> u64 {
    #[cfg(fvlab_mutant)]
    {
        let _ = req_id;
        state.total += delta;
        return state.total;
    }

    #[cfg(not(fvlab_mutant))]
    {
        // BUG: 未检查 `state.seen`，每次收到重传包都重复累加 `delta`！
        // let _ = req_id;
        // state.total += delta;
        // state.total

        if let Some(&cached) = state.seen.get(&req_id) {
            return cached;
        }
        state.total += delta;
        state.seen.insert(req_id, state.total);
        state.total

        // ===== HB 01 BEGIN =====
        // HB Hint（`BTreeMap::entry` 单次树查找零二次遍历）：
        // `get` + `insert` 会沿 B 树向下搜索两次；利用 `entry(req_id).or_insert_with(...)` 只查一次槽位即可原地写入并返回。
        // *state.seen.entry(req_id).or_insert_with(|| {
        //     state.total += delta;
        //     state.total
        // })
        // ===== HB 01 END =====
    }
}

#[cfg(all(test, madsim))]
#[allow(unused_imports)]
mod proofs {
    use super::*;
    use crate::specs::run_add_cluster_session;
    use crate::specs::sim::{Config, Duration, Runtime};

    /// A3: 编写多种子高丢包确定性扫测桩。
    ///
    /// 要求：
    /// 1. 遍历种子 `for seed in 1..=8u64`；
    /// 2. 配置 `let mut cfg = Config::default(); cfg.net.packet_loss_rate = 0.35;`；
    /// 3. 创建 `let mut rt = Runtime::with_seed_and_config(seed, cfg);`（建议设 `rt.set_time_limit(Duration::from_secs(30));`）；
    /// 4. 在 `rt.block_on(async { ... })` 中调用 `run_add_cluster_session(&[10, 20, 30, 40, 50]).await`，
    ///    断言返回序列严格等于 `vec![10, 30, 60, 100, 150]`。
    #[test]
    fn sim_lossy_rpc_seed_sweep() {
        // panic!("FVLAB_TODO_A3: sweep seeds 1..=8 with 35% packet loss and assert exact cumulative totals");
        for seed in 1..=8u64 {
            let mut cfg = Config::default();
            cfg.net.packet_loss_rate = 0.35;
            let mut rt = Runtime::with_seed_and_config(seed, cfg);
            rt.set_time_limit(Duration::from_secs(30));

            let result = rt.block_on(async {
                run_add_cluster_session(&[10, 20, 30, 40, 50]).await
            });

            assert_eq!(
                result,
                vec![10, 30, 60, 100, 150],
                "seed {} produced wrong cumulative totals: {:?}",
                seed,
                result
            );
        }

        // ===== HB 01 BEGIN =====
        // HB Hint（扫测高丢包正确性的同时，直接套上 `Runtime::check_determinism` 连整个异步集群的双跑确定性一并锁死）：
        // for seed in 1..=8u64 {
        //     let mut cfg = Config::default();
        //     cfg.net.packet_loss_rate = 0.35;
        //     let out = Runtime::check_determinism(seed, cfg, || async {
        //         run_add_cluster_session(&[10, 20, 30, 40, 50]).await
        //     });
        //     assert_eq!(out, vec![10, 30, 60, 100, 150], "seed {seed} mismatch");
        // }
        // ===== HB 01 END =====
    }
}
