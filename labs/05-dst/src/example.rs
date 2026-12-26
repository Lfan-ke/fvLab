//! 只读参考示例：展示 MadSim 如何用虚拟时钟在亚毫秒内跑完 1 小时休眠，并在单线程内驱动双虚拟节点收发报文。

#[allow(unused_imports)]
use crate::specs::{decode_add_ack, decode_add_req, encode_add_ack, encode_add_req};

#[cfg(all(test, not(madsim)))]
mod native_tests {
    use super::*;

    #[test]
    fn example_0_native_codec_smoke() {
        let pkt = encode_add_req(7, 42);
        assert_eq!(decode_add_req(&pkt), Some((7, 42)));
        let ack = encode_add_ack(7, 142);
        assert_eq!(decode_add_ack(&ack), Some((7, 142)));
    }
}

#[cfg(all(test, madsim))]
mod madsim_examples {
    use super::*;
    use std::net::SocketAddr;
    use crate::specs::sim::{Config, Duration, Endpoint, Handle, Instant, Runtime, sleep};

    /// 演示 1：虚拟时钟零等待跳变 + 双节点确定性 Ping-Pong。
    /// 在真实操作系统里 `sleep(3600s)` 要等整整 1 小时；在 MadSim 离散事件调度器里只需不到 1 毫秒。
    #[test]
    fn example_0_virtual_clock_and_ping_pong() {
        let rt = Runtime::with_seed_and_config(2026, Config::default());
        rt.block_on(async {
            let t0 = Instant::now();
            sleep(Duration::from_secs(3600)).await;
            assert!(t0.elapsed() >= Duration::from_secs(3600));

            let handle = Handle::current();
            let srv_addr: SocketAddr = "10.0.0.1:8800".parse().unwrap();
            let cli_addr: SocketAddr = "10.0.0.2:8800".parse().unwrap();

            let srv = handle.create_node().name("ex-srv").ip(srv_addr.ip()).build();
            let cli = handle.create_node().name("ex-cli").ip(cli_addr.ip()).build();

            let srv_task = srv.spawn(async move {
                let ep = Endpoint::bind(srv_addr).await.unwrap();
                let mut buf = [0u8; 16];
                let (n, peer) = ep.recv_from(1, &mut buf).await.unwrap();
                let (req_id, delta) = decode_add_req(&buf[..n]).unwrap();
                let ack = encode_add_ack(req_id, 1000 + delta);
                ep.send_to(peer, 1, &ack).await.unwrap();
            });

            sleep(Duration::from_millis(5)).await;
            cli.spawn(async move {
                let ep = Endpoint::bind(cli_addr).await.unwrap();
                ep.send_to(srv_addr, 1, &encode_add_req(1, 24)).await.unwrap();
                let mut buf = [0u8; 16];
                let (n, _) = ep.recv_from(1, &mut buf).await.unwrap();
                assert_eq!(decode_add_ack(&buf[..n]), Some((1, 1024)));
            })
            .await
            .unwrap();

            srv_task.await.unwrap();
        });
    }
}
