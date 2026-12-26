//! 任务 C：使用 Rust `Stateright` 状态机模型检验器穷举内核页缓存异步回写（Writeback）与 `fsync` 交错。
//! 本文件需完成：apply_cache_op（C1）、check_page_cache_fsync_safety（C2）。
//!
//! Leo Note：本阶的模型检验并非把完整生产源码自动编译为状态机，而是先做抽象简化建模（浓缩为纯状态转移），
//! 再交由框架执行 BFS 全可达状态检索（区别于 Kani/Loom/MadSim 靠条件编译零侵入直测生产代码）；其中 C 聚焦单节点内部事件交错。

use crate::specs::{CacheOp, PageCacheModel, PageCacheState};
#[allow(unused_imports)]
use stateright::{Checker, Model};

/// C1: 修复内核页缓存状态转移函数中的“在途回写盲目清脏位（`PG_dirty`）”协议漏洞。
///
/// 场景说明：
/// 1. `UserWrite`：用户写入内存页，`mem_ver += 1` 并标记 `dirty = true`；
/// 2. `FlushBegin`：后台刷盘线程拍下当前 `mem_ver` 放入 `inflight = Some(mem_ver)`，开始写磁盘；
/// 3. **并发交错窗口**：在磁盘 I/O 尚未完成时，用户**又执行了一次 `UserWrite`**，使 `mem_ver` 再次递增；
/// 4. `FlushComplete`：刚才那笔旧版本的磁盘 I/O 终于完成，`disk_ver` 更新为 `flushed_ver`。
///
/// 当前缺陷：
/// `FlushComplete` 无条件把 `next.dirty = false` 清零了！导致 `mem_ver > disk_ver` 的未落盘新数据伪装成“干净页”，
/// 紧接着 `FsyncReturnOk` 看到 `!dirty` 直接向用户承诺最新 `mem_ver` 已持久化——一旦此刻掉电即造成 `fsync` 丢数据！
///
/// 修复要求：
/// 在 `CacheOp::FlushComplete` 分支中，仅当 `next.mem_ver == flushed_ver`（刷盘期间无新写入覆盖）时才清除 `dirty`，
/// 否则必须保持 `next.dirty = true` 以便触发下一轮回写。
pub fn apply_cache_op(last: &PageCacheState, op: CacheOp) -> PageCacheState {
    let mut next = last.clone();
    match op {
        CacheOp::UserWrite => {
            next.mem_ver += 1;
            next.dirty = true;
        }
        CacheOp::FlushBegin => {
            next.inflight = Some(next.mem_ver);
        }
        CacheOp::FlushComplete => {
            if let Some(flushed_ver) = next.inflight.take() {
                next.disk_ver = flushed_ver;
                #[cfg(fvlab_mutant)]
                {
                    next.dirty = false;
                }
                #[cfg(not(fvlab_mutant))]
                {
                    // BUG: 未核对刷盘期间 `next.mem_ver` 是否已被后续 `UserWrite` 推进！
                    // next.dirty = false;
                    next.dirty = next.mem_ver != flushed_ver;
                }
            }
        }
        CacheOp::FsyncReturnOk => {
            next.fsynced_ver = next.mem_ver;
        }
    }
    next
}

/// C2: 编写 `Stateright` 广度优先（BFS）全状态空间检验函数，并返回穷举到的唯一可达状态总数。
///
/// 要求：
/// 1. 构造模型 `let model = PageCacheModel { max_writes: 3 };`；
/// 2. 调用 `let checker = model.checker().spawn_bfs().join();` 穷举所有读写、异步刷盘与 `fsync` 交错；
/// 3. 调用 `checker.assert_properties();` 验证所有安全性（Safety）与可达性（Sometimes）属性；
/// 4. 返回 `checker.unique_state_count()`（应大于 `10`）。
pub fn check_page_cache_fsync_safety() -> usize {
    let _model = PageCacheModel { max_writes: 3 };
    // panic!("FVLAB_TODO_C2: run Stateright spawn_bfs() on PageCacheModel, assert_properties(), and return unique_state_count()");
    let checker = _model.checker().spawn_bfs().join();
    checker.assert_properties();
    checker.unique_state_count()
}

#[cfg(test)]
mod proofs {
    use super::*;

    #[test]
    fn stateright_page_cache_bfs() {
        let states = check_page_cache_fsync_safety();
        assert!(
            states > 10,
            "expected > 10 reachable PageCacheState states, got {states}"
        );
    }
}
