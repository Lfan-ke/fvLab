//! 任务 B：利用 NetSim 网络分区故障注入复现旧主迟到“僵尸写`zombie write`”脑裂`split-brain`，并用纪元栅栏令牌（Fencing Token）防御。
//! 本文件需完成：storage_accept_fenced_write（B1）、sim_partition_zombie_leader（B2）。

use crate::specs::FencedStore;

/// B1: 实现存储节点的纪元栅栏写入守卫，返回 `(accepted, current_max_epoch, current_value)`。
///
/// 规则：
/// - 若 `epoch < store.max_epoch`：拒绝该过期纪元的“僵尸写”，不修改 `store`，返回 `(false, store.max_epoch, store.value)`；
/// - 若 `epoch >= store.max_epoch`：更新 `store.max_epoch = epoch` 与 `store.value = value`，返回 `(true, store.max_epoch, store.value)`。
pub fn storage_accept_fenced_write(
    store: &mut FencedStore,
    epoch: u64,
    value: u64,
) -> (bool, u64, u64) {
    #[cfg(fvlab_mutant)]
    {
        store.max_epoch = store.max_epoch.max(epoch);
        store.value = value;
        return (true, store.max_epoch, store.value);
    }

    #[cfg(not(fvlab_mutant))]
    {
        // BUG: 盲目接受任何到达的写入请求，未拦截 `epoch < store.max_epoch` 的旧主迟到包！
        // store.max_epoch = epoch;
        // store.value = value;
        // (true, store.max_epoch, store.value)

        if epoch < store.max_epoch {
            return (false, store.max_epoch, store.value);
        }
        store.max_epoch = epoch;
        store.value = value;
        (true, store.max_epoch, store.value)

        // ===== HB 01 BEGIN =====
        // HB Hint（用 `cmp::Ordering` 显式区分“纪元晋升 / 同纪元续写 / 过期僵尸写”三态，便于内核或存储层挂载审计计数）：
        // match epoch.cmp(&store.max_epoch) {
        //     std::cmp::Ordering::Less => (false, store.max_epoch, store.value),
        //     std::cmp::Ordering::Equal | std::cmp::Ordering::Greater => {
        //         store.max_epoch = epoch;
        //         store.value = value;
        //         (true, store.max_epoch, store.value)
        //     }
        // }
        // ===== HB 01 END =====
    }
}

#[cfg(all(test, madsim))]
#[allow(unused_imports)]
mod proofs {
    use super::*;
    use std::net::SocketAddr;
    use std::sync::{Arc, Mutex};
    use crate::specs::sim::{Config, Duration, Endpoint, Handle, NetSim, Runtime, sleep};
    use crate::specs::{send_fenced_write, spawn_storage_node};

    /// B2: 编写网络分区（`clog_node`）与愈合（`unclog_node`）脑裂注入仿真桩。
    ///
    /// 步骤提示：
    /// 1. 在 `Runtime::with_seed_and_config(7, Config::default())` 的 `block_on` 中：
    ///    - 创建共享状态 `let state = Arc::new(Mutex::new(FencedStore::new()));`；
    ///    - 调用 `spawn_storage_node("10.0.2.10:9001".parse().unwrap(), state.clone())` 启动存储节点；
    ///    - 用 `Handle::current().create_node()` 创建 `old_leader`（`10.0.2.11`）和 `new_leader`（`10.0.2.12`）；
    /// 2. 调 `NetSim::current().clog_node(old_leader.id());` 隔离旧主，并在 `old_leader` 上 `spawn` 异步任务：
    ///    绑定 `10.0.2.11:9001` 后调用 `send_fenced_write(&ep, store_addr, 1, 100).await`（此时因断网会在后台不断超时重传）；
    /// 3. `sleep(Duration::from_millis(100)).await;` 后，在 `new_leader` 上绑定 `10.0.2.12:9001`
    ///    调用 `send_fenced_write(&ep, store_addr, 2, 200).await`，断言返回 `(true, 2, 200)`；
    /// 4. 调 `NetSim::current().unclog_node(old_leader.id());` 愈合网络，让旧主重传包送达存储节点，
    ///    `await` 旧主任务拿到返回值后断言其 `accepted == false`，且 `state.lock().unwrap()` 最终仍为 `(max_epoch: 2, value: 200)`！
    #[test]
    fn sim_partition_zombie_leader() {
        // panic!("FVLAB_TODO_B2: inject clog_node/unclog_node partition and verify zombie leader write is fenced out");
        let rt = Runtime::with_seed_and_config(7, Config::default());
        rt.block_on(async {
            let store_addr: SocketAddr = "10.0.2.10:9001".parse().unwrap();
            let old_addr: SocketAddr = "10.0.2.11:9001".parse().unwrap();
            let new_addr: SocketAddr = "10.0.2.12:9001".parse().unwrap();

            let state = Arc::new(Mutex::new(FencedStore::new()));
            let _store_node = spawn_storage_node(store_addr, state.clone());

            let h = Handle::current();
            let old_leader = h.create_node().ip(old_addr.ip()).build();
            let new_leader = h.create_node().ip(new_addr.ip()).build();

            NetSim::current().clog_node(old_leader.id());

            let old_task = old_leader.spawn(async move {
                let ep = Endpoint::bind(old_addr).await.unwrap();
                send_fenced_write(&ep, store_addr, 1, 100).await
            });

            sleep(Duration::from_millis(100)).await;

            let new_task = new_leader.spawn(async move {
                let ep = Endpoint::bind(new_addr).await.unwrap();
                send_fenced_write(&ep, store_addr, 2, 200).await
            });
            let new_res = new_task.await.unwrap();
            assert_eq!(new_res, (true, 2, 200));

            NetSim::current().unclog_node(old_leader.id());
            let old_res = old_task.await.unwrap();
            assert_eq!(old_res.0, false);

            let guard = state.lock().unwrap();
            assert_eq!(guard.max_epoch, 2);
            assert_eq!(guard.value, 200);
        });

        // ===== HB 01 BEGIN =====
        // HB Hint（单向非对称黑洞 `clog_link`——模拟现实机房最阴险的“半双工断流”）：
        // `clog_node` 是整台机器拔网线，而 `clog_link(old_leader.id(), store_node.id())` 只掐断“旧主 -> 存储”单向去程链路
        // （回程甚至其他节点心跳仍通，最容易诱发旧主自以为还活着而持续重发僵尸写）。
        // let mut rt = Runtime::with_seed_and_config(7, Config::default());
        // rt.set_time_limit(Duration::from_secs(30));
        // rt.block_on(async {
        //     let store_addr: SocketAddr = "10.0.2.10:9001".parse().unwrap();
        //     let old_addr: SocketAddr = "10.0.2.11:9001".parse().unwrap();
        //     let new_addr: SocketAddr = "10.0.2.12:9001".parse().unwrap();
        //     let state = Arc::new(Mutex::new(FencedStore::new()));
        //     let store_node = spawn_storage_node(store_addr, state.clone());
        //     let h = Handle::current();
        //     let old_leader = h.create_node().ip(old_addr.ip()).build();
        //     let new_leader = h.create_node().ip(new_addr.ip()).build();
        //     sleep(Duration::from_millis(5)).await;
        //     NetSim::current().clog_link(old_leader.id(), store_node.id());
        //     let old_task = old_leader.spawn(async move {
        //         let ep = Endpoint::bind(old_addr).await.unwrap();
        //         send_fenced_write(&ep, store_addr, 1, 100).await
        //     });
        //     sleep(Duration::from_millis(100)).await;
        //     let new_res = new_leader
        //         .spawn(async move {
        //             let ep = Endpoint::bind(new_addr).await.unwrap();
        //             send_fenced_write(&ep, store_addr, 2, 200).await
        //         })
        //         .await
        //         .unwrap();
        //     assert_eq!(new_res, (true, 2, 200));
        //     NetSim::current().unclog_link(old_leader.id(), store_node.id());
        //     let old_res = old_task.await.unwrap();
        //     assert_eq!(old_res, (false, 2, 200));
        //     assert_eq!(*state.lock().unwrap(), FencedStore { max_epoch: 2, value: 200 });
        // });
        // ===== HB 01 END =====
    }
}
