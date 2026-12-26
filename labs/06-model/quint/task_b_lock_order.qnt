// 任务 B：用现代规约语言 Quint 建模内核 VFS 跨目录 `rename` 双锁协议，消除 AB-BA 死锁并编写安全性不变量。
// 本文件需完成：t2_acquire_step（B1）、inv_lock_protocol（B2）。
module task_b_lock_order {
  // 0 表示锁空闲；1 表示被线程 1 持有；2 表示被线程 2 持有
  var lock_a: int
  var lock_b: int
  // 线程状态："Idle"（未持锁）、"HoldFirst"（已持第一把锁，等待第二把锁）、"Crit"（持双锁进入临界区）
  var t1_pc: str
  var t2_pc: str

  action init = all {
    lock_a' = 0,
    lock_b' = 0,
    t1_pc' = "Idle",
    t2_pc' = "Idle",
  }

  // 线程 1 遵循标准全局锁序：先拿 lock_a，再拿 lock_b，退出临界区时一并释放
  action t1_acquire_first = all {
    t1_pc == "Idle",
    lock_a == 0,
    lock_a' = 1,
    lock_b' = lock_b,
    t1_pc' = "HoldFirst",
    t2_pc' = t2_pc,
  }

  action t1_acquire_second = all {
    t1_pc == "HoldFirst",
    lock_b == 0,
    lock_a' = lock_a,
    lock_b' = 1,
    t1_pc' = "Crit",
    t2_pc' = t2_pc,
  }

  action t1_release_both = all {
    t1_pc == "Crit",
    lock_a' = 0,
    lock_b' = 0,
    t1_pc' = "Idle",
    t2_pc' = t2_pc,
  }

  // B1: 修复线程 2 的双锁获取顺序，消除与线程 1 之间的 AB-BA 环路死锁。
  //
  // HB Hint（Quint 动作语法与内核 VFS `lock_rename` 全局锁序解析）：
  // - `any { 分支1, 分支2 }` 对应 TLA+ 的 `\/`（非确定性选择任一当前可执行的分支）；
  // - `all { 守卫, 更新1, 更新2, ... }` 对应 TLA+ 的 `/\`（守卫成立时原子更新下一拍变量 `x'`，未改动变量显式写 `y' = y`）；
  // - Linux VFS 跨目录 `rename` 通过固定全局次序（先锁祖先或按 inode 指针全序先小后大）破除等待环：
  //   此处令线程 2 与线程 1 一样严格按 `lock_a -> lock_b` 顺序拿锁，谁赢下 `lock_a` 谁就能无阻碍拿到 `lock_b` 跑完释放。
  action t2_acquire_step = any {
    all {
      t2_pc == "Idle",
      lock_a == 0,
      lock_a' = 2,
      lock_b' = lock_b,
      t1_pc' = t1_pc,
      t2_pc' = "HoldFirst",
    },
    all {
      t2_pc == "HoldFirst",
      lock_b == 0,
      lock_a' = lock_a,
      lock_b' = 2,
      t1_pc' = t1_pc,
      t2_pc' = "Crit",
    },
  }

  action t2_release_both = all {
    t2_pc == "Crit",
    lock_a' = 0,
    lock_b' = 0,
    t1_pc' = t1_pc,
    t2_pc' = "Idle",
  }

  action step = any {
    t1_acquire_first,
    t1_acquire_second,
    t1_release_both,
    t2_acquire_step,
    t2_release_both,
  }

  // 当前状态下是否存在至少一条可推进的合法动作（死锁时为 false）
  val can_progress: bool = or {
    and { t1_pc == "Idle", lock_a == 0 },
    and { t1_pc == "HoldFirst", lock_b == 0 },
    t1_pc == "Crit",
    and { t2_pc == "Idle", lock_a == 0 },
    and { t2_pc == "HoldFirst", lock_b == 0 },
    t2_pc == "Crit",
  }

  // B2: 编写双锁协议安全性与无死锁不变量 `inv_lock_protocol`。
  //
  // HB Hint（Quint 纯状态不变量 `val` 语法解析）：
  // - `val` 里不含任何带撇号 `'` 的下一状态变量，因此使用纯布尔组合子 `and { ... }`、`implies`、`not(...)`；
  // - 四条子性质分别锁死：临界区互斥、T1/T2 进临界区时双锁所有权完整、绝无交叉持锁（AB-BA）且全局永远存在可推进行动 `can_progress`。
  val inv_lock_protocol: bool = and {
    not(t1_pc == "Crit" and t2_pc == "Crit"),
    (t1_pc == "Crit") implies (lock_a == 1 and lock_b == 1),
    (t2_pc == "Crit") implies (lock_a == 2 and lock_b == 2),
    not(lock_a == 1 and lock_b == 2),
    not(lock_a == 2 and lock_b == 1),
    can_progress,
  }
}
