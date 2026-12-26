//! 任务 C：使用 `Runtime::check_determinism` 根除宿主非确定性泄漏，并在节点 `kill` + `restart` 断电故障下实现 WAL 恢复。
//! 本文件需完成：deterministic_batch_plan（C1）、wal_handle_and_recover（C2）。

#[allow(unused_imports)]
use std::collections::{BTreeMap, HashMap};
#[allow(unused_imports)]
use std::time::{SystemTime, UNIX_EPOCH};

#[allow(unused_imports)]
use crate::specs::sim::rand_below;  // 受控确定性随机数 - 在 --cfg madsim 下它直通 madsim::rand::thread_rng().gen_range(0..bound)，也就是完全绑定到当前 Runtime 的 seed
use crate::specs::{
    DurableWal,    // 模拟“持久化介质上的预写日志 - 它和 Handle::kill(id) 的语义配合：kill 会清空节点的易失内存，但不会清 DurableWal，所以 kill + restart 后还能从 WAL 回放恢复。
    VolatileNodeMem     // 模拟节点上的易失内存状态，kill 时会整个被销毁。
};

/// C1: 消除调度计划生成函数中的两处宿主非确定性污染，通过 `Runtime::check_determinism` 双跑逐比特校验。
///
/// 契约：
/// - 输入 `targets: &[(node_id, weight)]` 可能包含重复 `node_id`，后出现的覆盖先出现的 `weight`；
/// - 必须按 `node_id` **严格升序**遍历（提示：用 `BTreeMap<u32, u64>` 替代随机哈希种子的 `HashMap`）；
/// - 对每个升序排列后的 `(node_id, weight)`，调用受控随机源 `let jitter = rand_below(10);`（底层即 `madsim::rand::thread_rng().gen_range(0..10)`），
///   计算延迟 `base_ms + weight * 5 + jitter`，收集为 `Vec<(u32, u64)>` 返回。
pub fn deterministic_batch_plan(targets: &[(u32, u64)], base_ms: u64) -> Vec<(u32, u64)> {
    // BUG 1: `HashMap` 遍历序并非按 `node_id` 升序规范排列，且依赖线程随机哈希种子！
    let mut table = BTreeMap::new();  // HashMap::new();
    for &(node_id, weight) in targets {
        table.insert(node_id, weight);
    }

    let mut out = Vec::with_capacity(table.len());
    for (node_id, weight) in table {
        // BUG 2: 读取宿主物理墙钟（及线程栈地址熵）干扰伪随机调用轨迹与抖动值，彻底破坏单种子可重放性！
        // let ticks = (SystemTime::now()
        //     .duration_since(UNIX_EPOCH)
        //     .unwrap_or_default()
        //     .as_nanos() as u64
        //     / 100)
        //     ^ ((&out as *const _ as usize as u64) >> 6);
        // let jitter = if ticks.is_multiple_of(2) {
        //     rand_below(10)
        // } else {
        //     ticks % 10
        // };
        let jitter = rand_below(10);
        out.push((node_id, base_ms + weight * 5 + jitter));
    }
    out
}

/// C2: 修复节点硬断电（`Handle::kill` + `Handle::restart`）下的预写日志（WAL）恢复与落盘顺序。
///
/// 契约：
/// 1. 启动恢复：若 `!mem_state.recovered`，先遍历 `wal.replay_entries()` 将历史 `(k, v)` 依次写入 `mem_state.kv`，
///    并将 `mem_state.recovered` 置为 `true`；
/// 2. 写入处理：若 `incoming` 为 `Some((key, val))`，必须**先调用 `wal.append(key, val)` 持久化预写日志**，
///    再更新 `mem_state.kv.insert(key, val)`（确保一旦对外回复 ACK，即便下一微秒遭遇断电强杀重启也不会丢数据）；
/// 3. 返回 `mem_state.kv.clone()` 快照。
pub fn wal_handle_and_recover(
    mem_state: &mut VolatileNodeMem,
    wal: &DurableWal,
    incoming: Option<(u32, u64)>,
) -> BTreeMap<u32, u64> {
    // BUG 1: 重启后未从 `wal.replay_entries()` 回放恢复历史键值！
    // let _ = wal;
    // mem_state.recovered = true;
    if !mem_state.recovered {
        for (k, v) in wal.replay_entries() {
            mem_state.kv.insert(k, v);
        }
        mem_state.recovered = true;
    }

    // BUG 2: 只写了易失内存 `mem_state.kv`，未先调用 `wal.append(key, val)` 落盘！
    if let Some((key, val)) = incoming {
        // mem_state.kv.insert(key, val);
        wal.append(key, val);
        mem_state.kv.insert(key, val);
    }
    mem_state.kv.clone()
}
