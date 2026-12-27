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
  // 当前缺陷：线程 2 在 "Idle" 时先抢了 lock_b，在 "HoldFirst" 时再去等 lock_a！
  // 一旦 T1 拿到 lock_a、T2 拿到 lock_b，双方就会互相死等对方手里的锁，导致全局 `can_progress == false` 死锁！
  // 修复要求：让线程 2 同样按“先拿 lock_a（置为 2）进入 HoldFirst，再拿 lock_b（置为 2）进入 Crit”的全局顺序加锁。
  action t2_acquire_step = any {
    all {
      t2_pc == "Idle",
      lock_b == 0,
      lock_a' = lock_a,
      lock_b' = 2,
      t1_pc' = t1_pc,
      t2_pc' = "HoldFirst",
    },
    all {
      t2_pc == "HoldFirst",
      lock_a == 0,
      lock_a' = 2,
      lock_b' = lock_b,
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
  // 要求同时覆盖以下 4 条核心性质（可使用 `and { 条件1, 条件2, ... }` 组合）：
  // 1. 临界区互斥：T1 与 T2 绝不会同时处于 `"Crit"`；
  // 2. T1 持锁一致性：若 `t1_pc == "Crit"`，则必须同时满足 `lock_a == 1` 且 `lock_b == 1`；
  // 3. T2 持锁一致性：若 `t2_pc == "Crit"`，则必须同时满足 `lock_a == 2` 且 `lock_b == 2`；
  // 4. 全局无死锁：绝不陷入双方交叉持锁互等（可直接包含 `can_progress`，并排除 `lock_a == 1 and lock_b == 2` 与 `lock_a == 2 and lock_b == 1` 的互锁态）。
  val inv_lock_protocol: bool = {
    val todo_marker = "FVLAB_TODO_B2"
    todo_marker == ""
  }
}
