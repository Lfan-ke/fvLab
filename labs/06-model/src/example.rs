//! 只读参考示例：用 Rust `Stateright` 建模双线程自旋锁（与 `tla/ExampleSpinlock.tla` 及 `quint/example_spinlock.qnt` 完全同构）。
//! 建议在 TUI「3 示例」页签中切换对比同一状态机在三种语言中的写法。

use stateright::{Checker, Model, Property};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Pc {
    Idle,
    Want,
    Crit,
}

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub struct SpinlockState {
    /// `0` 表示锁空闲，`1` 或 `2` 表示当前持有锁的线程编号
    pub owner: u8,
    pub pc: [Pc; 2],
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum SpinAct {
    Request(usize),
    Acquire(usize),
    Release(usize),
}

pub struct SpinlockModel;

impl Model for SpinlockModel {
    type State = SpinlockState;
    type Action = SpinAct;

    fn init_states(&self) -> Vec<Self::State> {
        vec![SpinlockState {
            owner: 0,
            pc: [Pc::Idle, Pc::Idle],
        }]
    }

    fn actions(&self, state: &Self::State, actions: &mut Vec<Self::Action>) {
        for tid in 0..2 {
            match state.pc[tid] {
                Pc::Idle => actions.push(SpinAct::Request(tid)),
                Pc::Want if state.owner == 0 => actions.push(SpinAct::Acquire(tid)),
                Pc::Want => {}
                Pc::Crit => actions.push(SpinAct::Release(tid)),
            }
        }
    }

    fn next_state(&self, last: &Self::State, action: Self::Action) -> Option<Self::State> {
        let mut s = last.clone();
        match action {
            SpinAct::Request(tid) => s.pc[tid] = Pc::Want,
            SpinAct::Acquire(tid) => {
                s.owner = (tid as u8) + 1;
                s.pc[tid] = Pc::Crit;
            }
            SpinAct::Release(tid) => {
                s.owner = 0;
                s.pc[tid] = Pc::Idle;
            }
        }
        Some(s)
    }

    fn properties(&self) -> Vec<Property<Self>> {
        vec![
            // 安全性（Safety）：两个线程在任何可达状态下绝不能同时处于临界区
            Property::<Self>::always("mutual exclusion", |_, s| {
                !(s.pc[0] == Pc::Crit && s.pc[1] == Pc::Crit)
            }),
            // 可达性（Reachability）：线程 2 确实存在进入临界区的合法路径（防止守卫写死造成假绿）
            Property::<Self>::sometimes("thread 2 can enter critical section", |_, s| {
                s.pc[1] == Pc::Crit
            }),
        ]
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn example_0_stateright_spinlock_bfs() {
        let checker = SpinlockModel.checker().spawn_bfs().join();
        checker.assert_properties();
        assert_eq!(checker.unique_state_count(), 8);
    }
}
