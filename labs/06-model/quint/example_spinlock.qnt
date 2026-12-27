// 只读参考示例：双线程自旋锁 Quint 规约（与 `tla/ExampleSpinlock.tla` 及 `src/example.rs` 完全同构）。
// 可直接用工程化的函数式/块语法书写 TLA+ 状态机，无需手写 LaTeX 符号与 UNCHANGED 列表。
module example_spinlock {
  var owner: int
  var pc: int -> str

  pure val THREADS = Set(1, 2)

  action init = all {
    owner' = 0,
    pc' = Map(1 -> "Idle", 2 -> "Idle"),
  }

  action request(t: int): bool = all {
    pc.get(t) == "Idle",
    pc' = pc.set(t, "Want"),
    owner' = owner,
  }

  action acquire(t: int): bool = all {
    pc.get(t) == "Want",
    owner == 0,
    owner' = t,
    pc' = pc.set(t, "Crit"),
  }

  action release(t: int): bool = all {
    pc.get(t) == "Crit",
    owner' = 0,
    pc' = pc.set(t, "Idle"),
  }

  action step = {
    nondet t = THREADS.oneOf()
    any {
      request(t),
      acquire(t),
      release(t),
    }
  }

  val mutual_exclusion: bool = not(pc.get(1) == "Crit" and pc.get(2) == "Crit")
}
