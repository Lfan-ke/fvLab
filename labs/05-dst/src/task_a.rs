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
    }
}
