//! 任务 D：使用 `Stateright` Actor 网络与 `LinearizabilityTester` 穷举主从复制寄存器的严格线性一致性。
//! 本文件需完成：replica_on_msg（D1）、verify_linearizable_register（D2）。
//!
//! Leo Note：D 同样是对核心协议做简化抽象建模并由底层 BFS 检索，但从 C 的单节点内部交错升级为多节点/多 Actor 并发交互与网络消息乱序重排。
//!
//! HB Hint（问答留存——D 的底层也是同一台 BFS 吗？这套 Actor 代码能不能直接跑生产？）：
//! 1. 同一台 BFS 引擎：`ActorModel` 自己实现了 `Model` trait，它把“所有节点本地状态 `actor_states` + 半空中尚未送达的网络报文池
//!    `network` + `LinearizabilityTester`”打包成一个全局大状态；每步 `Action` 就是从半空报文池任挑一封信投递给目标节点，
//!    从而将多机并发与网络乱序无缝归约为单棵状态树上的 BFS 分叉。
//! 2. 生产落地折中：`Stateright` 虽内置了 `stateright::actor::spawn` 可把同一份 `Actor` 直接绑到操作系统真 UDP 端口上线，
//!    但高性能内核与数据库受限于零拷贝与 `Clone + Eq + Hash` 冲突极少直用其运行时，而是采用 **Functional Core, Imperative Shell**——
//!    把几十行最易脑裂的状态决策核剥成纯 Rust 结构体交给 `Stateright` 穷举，外层异步磁盘/网卡壳交给第 5 阶 `MadSim` 扫种子。

use std::borrow::Cow;

use stateright::actor::register::RegisterMsg;
use stateright::actor::{Id, Out};
#[allow(unused_imports)]
use stateright::{Checker, Model};

use crate::specs::{PrimaryBackupActor, ReplMsg, ReplicaState, ReqId, build_replicated_reg_model};

/// D1: 修复主从寄存器协议中的“未等备节点确认即提前返回 `PutOk`”线性一致性违例。
///
/// 拓扑约定：
/// - `actor.primary_id`（`Id::from(0)`）为主节点；`actor.backup_id`（`Id::from(1)`）为备节点；
/// - 写客户端向主节点发 `RegisterMsg::Put(req_id, val)`；读客户端可能向备节点发 `RegisterMsg::Get(req_id)`。
///
/// 当前缺陷：
/// 主节点收到 `Put(req_id, val)` 后，给备节点发 `ReplMsg::Sync` 的**同时立刻向客户端回复了 `PutOk(req_id)`**！
/// 在异步乱序网络中，若 `PutOk` 已到达写客户端，而 `Sync` 尚未到达备节点，此时读客户端从备节点 `Get` 会读到旧值 `'?'`——
/// 先完成的写操作却对后发起的读操作不可见，直接违反严格线性一致性（Linearizability）！
///
/// 修复要求：
/// 1. `RegisterMsg::Put(req_id, val)`（仅在 `id == actor.primary_id` 处理）：
///    更新主节点本地 `state.to_mut().val = val`，向 `actor.backup_id` 发送
///    `RegisterMsg::Internal(ReplMsg::Sync { req_id, client: src, val })`，**此时不要提前向 `src` 回复 `PutOk`**！
/// 2. `RegisterMsg::Internal(ReplMsg::Sync { req_id, client, val })`（备节点收到）：
///    更新备节点本地 `state.to_mut().val = val`，向 `actor.primary_id` 回复
///    `RegisterMsg::Internal(ReplMsg::SyncAck { req_id, client })`；
/// 3. `RegisterMsg::Internal(ReplMsg::SyncAck { req_id, client })`（主节点收到）：
///    确认主备均已落位后，由主节点向原发起方 `client` 发送 `RegisterMsg::PutOk(req_id)`；
/// 4. `RegisterMsg::Get(req_id)`：任意副本直接回复当前 `RegisterMsg::GetOk(req_id, state.val)`。
pub fn replica_on_msg(
    actor: &PrimaryBackupActor,
    id: Id,
    state: &mut Cow<ReplicaState>,
    src: Id,
    msg: RegisterMsg<ReqId, char, ReplMsg>,
    o: &mut Out<PrimaryBackupActor>,
) {
    match msg {
        RegisterMsg::Put(req_id, val) if id == actor.primary_id => {
            state.to_mut().val = val;
            o.send(
                actor.backup_id,
                RegisterMsg::Internal(ReplMsg::Sync {
                    req_id,
                    client: src,
                    val,
                }),
            );
            #[cfg(fvlab_mutant)]
            {
                o.send(src, RegisterMsg::PutOk(req_id));
            }
            #[cfg(not(fvlab_mutant))]
            {
                // BUG: 备节点尚未确认同步就提前向客户端宣称写入完成！
                // o.send(src, RegisterMsg::PutOk(req_id));
            }
        }
        RegisterMsg::Put(_, _) => {}
        RegisterMsg::Get(req_id) => {
            o.send(src, RegisterMsg::GetOk(req_id, state.val));
        }
        RegisterMsg::Internal(ReplMsg::Sync {
            req_id,
            client,
            val,
        }) if id == actor.backup_id => {
            state.to_mut().val = val;
            o.send(
                actor.primary_id,
                RegisterMsg::Internal(ReplMsg::SyncAck { req_id, client }),
            );
        }
        RegisterMsg::Internal(ReplMsg::SyncAck { req_id, client }) if id == actor.primary_id => {
            // let _ = (req_id, client);
            // 修复上方提前回复缺陷后，请在此处向 `client` 发送 `RegisterMsg::PutOk(req_id)`
            o.send(client, RegisterMsg::PutOk(req_id));
        }
        RegisterMsg::Internal(_) | RegisterMsg::PutOk(_) | RegisterMsg::GetOk(_, _) => {}
    }

    // ===== HB 01 BEGIN =====
    // HB Hint（按 `(节点角色 is_primary, 消息类型)` 二维表格正交匹配——写 Raft / 主备复制协议防主备角色串台的标准写法）：
    // match (id == actor.primary_id, id == actor.backup_id, msg) {
    //     (true, _, RegisterMsg::Put(req_id, val)) => {
    //         state.to_mut().val = val;
    //         o.send(
    //             actor.backup_id,
    //             RegisterMsg::Internal(ReplMsg::Sync { req_id, client: src, val }),
    //         );
    //         if cfg!(fvlab_mutant) {
    //             o.send(src, RegisterMsg::PutOk(req_id));
    //         }
    //     }
    //     (true, _, RegisterMsg::Internal(ReplMsg::SyncAck { req_id, client })) => {
    //         if !cfg!(fvlab_mutant) {
    //             o.send(client, RegisterMsg::PutOk(req_id));
    //         }
    //     }
    //     (_, true, RegisterMsg::Internal(ReplMsg::Sync { req_id, client, val })) => {
    //         state.to_mut().val = val;
    //         o.send(
    //             actor.primary_id,
    //             RegisterMsg::Internal(ReplMsg::SyncAck { req_id, client }),
    //         );
    //     }
    //     (_, _, RegisterMsg::Get(req_id)) => {
    //         o.send(src, RegisterMsg::GetOk(req_id, state.val));
    //     }
    //     _ => {}
    // }
    // ===== HB 01 END =====
}

/// D2: 驱动 `Stateright` BFS 穷举全部网络消息乱序，验证主从寄存器满足严格线性一致性并返回唯一状态数。
///
/// 要求：
/// 1. 调用 `let model = build_replicated_reg_model();`；
/// 2. 调用 `let checker = model.checker().spawn_bfs().join();`；
/// 3. 调用 `checker.assert_properties();` 并返回 `checker.unique_state_count()`。
pub fn verify_linearizable_register() -> usize {
    let _model = build_replicated_reg_model();
    // panic!("FVLAB_TODO_D2: run build_replicated_reg_model().checker().spawn_bfs().join(), assert_properties(), and return unique_state_count()");
    let checker = _model.checker().spawn_bfs().join();
    checker.assert_properties();
    checker.unique_state_count()

    // ===== HB 01 BEGIN =====
    // HB Hint（多线程并行 BFS 搭配显式 `assert_no_discovery("linearizable register")` 细粒度属性核查）：
    // let checker = build_replicated_reg_model()
    //     .checker()
    //     .threads(2)
    //     .spawn_bfs()
    //     .join();
    // checker.assert_no_discovery("linearizable register");
    // checker.assert_properties();
    // checker.unique_state_count()
    // ===== HB 01 END =====
}

#[cfg(test)]
mod proofs {
    use super::*;

    #[test]
    fn stateright_replicated_register_linearizability() {
        let states = verify_linearizable_register();
        assert!(
            states >= 6,
            "expected >= 6 reachable ActorModel states, got {states}"
        );
    }
}
