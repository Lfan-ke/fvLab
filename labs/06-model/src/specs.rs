//! 只读公共状态类型、Actor 网络脚手架与权威验收桩（请勿修改本文件）。

use std::borrow::Cow;
use std::sync::Arc;

use stateright::actor::register::{RegisterActor, RegisterMsg};
use stateright::actor::{Actor, ActorModel, ActorModelState, Id, Network, Out};
use stateright::semantics::register::Register;
use stateright::semantics::LinearizabilityTester;
use stateright::{Checker, Model, Property};

// ============================================================================
// 任务 C 公共定义：内核页缓存脏页异步回写（Writeback）与 fsync 状态机
// ============================================================================

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub struct PageCacheState {
    /// 内存中页面当前最新修改版本号（每次用户 `write` 递增）
    pub mem_ver: u8,
    /// 磁盘上已完成持久化的版本号
    pub disk_ver: u8,
    /// 后台回写线程正在刷盘中的快照版本号（`None` 表示当前无在途回写 I/O）
    pub inflight: Option<u8>,
    /// 内核页描述符上的 `PG_dirty` 脏页标志
    pub dirty: bool,
    /// 最近一次 `fsync` 成功返回向用户承诺“已安全落盘”的版本号
    pub fsynced_ver: u8,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum CacheOp {
    /// 用户进程向内存页写入新数据（版本 +1，置 `dirty = true`）
    UserWrite,
    /// 内核回写线程拍下当前 `mem_ver` 快照发起异步磁盘写入
    FlushBegin,
    /// 在途磁盘写入完成，更新 `disk_ver` 并尝试清除 `dirty`
    FlushComplete,
    /// 用户调用 `fsync`：当且仅当 `!dirty && inflight.is_none()` 时直接承诺当前 `mem_ver` 已落盘
    FsyncReturnOk,
}

#[derive(Clone, Copy, Debug)]
pub struct PageCacheModel {
    pub max_writes: u8,
}

impl Model for PageCacheModel {
    type State = PageCacheState;
    type Action = CacheOp;

    fn init_states(&self) -> Vec<Self::State> {
        vec![PageCacheState {
            mem_ver: 0,
            disk_ver: 0,
            inflight: None,
            dirty: false,
            fsynced_ver: 0,
        }]
    }

    fn actions(&self, state: &Self::State, actions: &mut Vec<Self::Action>) {
        if state.mem_ver < self.max_writes {
            actions.push(CacheOp::UserWrite);
        }
        if state.dirty && state.inflight.is_none() {
            actions.push(CacheOp::FlushBegin);
        }
        if state.inflight.is_some() {
            actions.push(CacheOp::FlushComplete);
        }
        if !state.dirty && state.inflight.is_none() {
            actions.push(CacheOp::FsyncReturnOk);
        }
    }

    fn next_state(&self, last: &Self::State, action: Self::Action) -> Option<Self::State> {
        Some(crate::task_c::apply_cache_op(last, action))
    }

    fn properties(&self) -> Vec<Property<Self>> {
        vec![
            Property::<Self>::always("clean page must match disk version", |_, s| {
                s.dirty || s.disk_ver == s.mem_ver
            }),
            Property::<Self>::always("fsynced version must never exceed disk version", |_, s| {
                s.fsynced_ver <= s.disk_ver
            }),
            Property::<Self>::sometimes(
                "multi-write concurrent flush eventually reaches synced state",
                |m, s| s.mem_ver == m.max_writes && !s.dirty && s.fsynced_ver == m.max_writes,
            ),
        ]
    }
}

// ============================================================================
// 任务 D 公共定义：主从复制寄存器的 Wing & Gong 严格线性一致性检验
// ============================================================================

pub type ReqId = u64;

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub enum ReplMsg {
    /// 主节点（`Id::from(0)`）发往备节点（`Id::from(1)`）的同步复制请求
    Sync {
        req_id: ReqId,
        client: Id,
        val: char,
    },
    /// 备节点写完本地状态后回给主节点的复制确认
    SyncAck {
        req_id: ReqId,
        client: Id,
    },
}

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub struct ReplicaState {
    pub val: char,
}

#[derive(Clone, Debug)]
pub struct PrimaryBackupActor {
    pub primary_id: Id,
    pub backup_id: Id,
}

impl Actor for PrimaryBackupActor {
    type Msg = RegisterMsg<ReqId, char, ReplMsg>;
    type State = ReplicaState;
    type Timer = ();
    type Random = ();
    type Storage = ();

    fn on_start(&self, _id: Id, _storage: &Option<Self::Storage>, _o: &mut Out<Self>) -> Self::State {
        ReplicaState { val: '?' }
    }

    fn on_msg(
        &self,
        id: Id,
        state: &mut Cow<Self::State>,
        src: Id,
        msg: Self::Msg,
        o: &mut Out<Self>,
    ) {
        crate::task_d::replica_on_msg(self, id, state, src, msg, o);
    }
}

pub type ReplicatedRegActorModel = ActorModel<
    RegisterActor<PrimaryBackupActor>,
    (),
    LinearizabilityTester<Id, Register<char>>,
>;

/// 构造包含 1 主（`Id::from(0)`）、1 备（`Id::from(1)`）与 2 个并发客户端（1 写主、1 读备）的线性化检验模型。
pub fn build_replicated_reg_model() -> ReplicatedRegActorModel {
    let primary_id = Id::from(0);
    let backup_id = Id::from(1);
    let proto = PrimaryBackupActor {
        primary_id,
        backup_id,
    };

    ActorModel::new((), LinearizabilityTester::new(Register('?')))
        .actor(RegisterActor::Server(proto.clone()))
        .actor(RegisterActor::Server(proto))
        // 客户端 Id(2)：先向主节点 Id(0) 发起 Put('A')，收到 PutOk 后立即向备节点 Id(1) 发起 Get 读取！
        .actor(RegisterActor::Client {
            put_count: 1,
            server_count: 2,
        })
        .init_network(Network::new_unordered_nonduplicating([]))
        .record_msg_out(RegisterMsg::record_invocations)
        .record_msg_in(RegisterMsg::record_returns)
        .property(
            stateright::Expectation::Always,
            "linearizable register",
            |_, state: &ActorModelState<RegisterActor<PrimaryBackupActor>, LinearizabilityTester<Id, Register<char>>>| {
                state.history.serialized_history().is_some()
            },
        )
        .property(
            stateright::Expectation::Sometimes,
            "backup serves updated value",
            |_, state| {
                state
                    .actor_states
                    .get(1)
                    .map(|s: &Arc<_>| matches!(**s, stateright::actor::register::RegisterActorState::Server(ref rs) if rs.val != '?'))
                    .unwrap_or(false)
            },
        )
}

#[cfg(test)]
mod verify_stateright_harnesses {
    use super::*;

    #[test]
    fn verify_c1_page_cache_writeback_model() {
        let checker = PageCacheModel { max_writes: 3 }
            .checker()
            .spawn_bfs()
            .join();
        checker.assert_properties();
    }

    #[test]
    fn verify_d1_primary_backup_linearizability() {
        let checker = build_replicated_reg_model()
            .checker()
            .spawn_bfs()
            .join();
        checker.assert_properties();
    }
}
