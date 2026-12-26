// 只读权威验收模块（请勿修改）：用于独立检验 B1 的无死锁互斥锁序与 B2 不变量的反例检出能力。
module verify_b {
  import task_b_lock_order.* from "./task_b_lock_order"

  val auth_b1_lock_safety: bool = and {
    not(t1_pc == "Crit" and t2_pc == "Crit"),
    (t1_pc == "Crit") implies (lock_a == 1 and lock_b == 1),
    (t2_pc == "Crit") implies (lock_a == 2 and lock_b == 2),
    not(lock_a == 1 and lock_b == 2),
    not(lock_a == 2 and lock_b == 1),
    can_progress,
  }

  // 反向可达性探针：确保修复后的线程 2 确实能拿到双锁进入 "Crit"（防止把 t2_acquire_step 删空造成假绿）
  val auth_t2_never_crit_probe: bool = (t2_pc != "Crit")
}
