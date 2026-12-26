//! 任务 C：使用 `Runtime::check_determinism` 根除宿主非确定性泄漏，并在节点 `kill` + `restart` 断电故障下实现 WAL 恢复。
//! 本文件需完成：deterministic_batch_plan（C1）、wal_handle_and_recover（C2）。
//!
//! HB Hint（平行故障宇宙的采样本质与第五阶通向第六阶的分水岭）：
//! - `MadSim` 的精髓是“把不可控的异步调度、时钟、丢包与断电全部坍缩为受单个 `seed: u64` 支配的确定性函数”，
//!   从而能在亚毫秒内精确走完一幕混沌剧本、并在报错时凭一个数字 100% 复现现场；
//! - 但诚如你所洞见：扫种子本质仍是**在无限（或天文数字级）交错空间里做有限点采样**，不可能靠 `for seed in -inf..inf`
//!   代替数学全称推理。想要在协议层彻底封死死锁与脑裂，就必须跨入下一阶的状态机模型检验（穷举状态转移图）与演绎归纳证明。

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

    // ===== HB 01 BEGIN =====
    // HB Hint（`FromIterator` 流式归并：标准库 `collect::<BTreeMap<_, _>>()` 保证后出现的同键自动覆盖旧值，并按 `Ord` 升序产出）：
    // targets
    //     .iter()
    //     .copied()
    //     .collect::<BTreeMap<u32, u64>>()
    //     .into_iter()
    //     .map(|(node_id, weight)| (node_id, base_ms + weight * 5 + rand_below(10)))
    //     .collect()
    // ===== HB 01 END =====

    // ===== HB 02 BEGIN =====
    // HB Hint（零树节点分配的原地 `Vec` 逆序去重写法——适合 `no_std` 内核或固定缓冲热路径）：
    // 逆序扫描输入后按 `node_id` 稳定排序（使同一 `node_id` 的最后一次赋值排在同组最前），再 `dedup_by_key` 一次压平。
    // let mut deduped: Vec<(u32, u64)> = targets.iter().rev().copied().collect();
    // deduped.sort_by_key(|&(node_id, _)| node_id);
    // deduped.dedup_by_key(|&mut (node_id, _)| node_id);
    // for (_, slot) in &mut deduped {
    //     *slot = base_ms + (*slot) * 5 + rand_below(10);
    // }
    // deduped
    // ===== HB 02 END =====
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

    // ===== HB 01 BEGIN =====
    // HB Hint（`core::mem::replace` 单次翻转恢复标志 + `extend` 批量回放）：
    // 注意上方 `init` 断电重启机制：`Handle::kill` 会将节点全部协程与 `VolatileNodeMem` 销毁，
    // `Handle::restart` 重新调用 `NodeBuilder::init` 闭包创建全新的 `recovered == false` 实例，故先落 WAL 再写内存是持久化的唯一铁律。
    // if !core::mem::replace(&mut mem_state.recovered, true) {
    //     mem_state.kv.extend(wal.replay_entries());
    // }
    // if let Some((key, val)) = incoming {
    //     wal.append(key, val);
    //     mem_state.kv.insert(key, val);
    // }
    // mem_state.kv.clone()
    // ===== HB 01 END =====
}
