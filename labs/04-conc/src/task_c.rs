//! 任务 C：使用 Jepsen Elle 对黑盒并发系统调用历史执行一致性依赖环检验。
//! 本文件需完成：run_atomic_dual_append（C1）、build_rw_cycle_history_edn（C2）。

use std::sync::{Arc, Barrier, Mutex};

use crate::specs::{DualLogFs, EventKind, ListMop, ListTxnEvent, LogKey};

/// C1: 修复双日志文件并发“追加 + 读取伙伴快照”事务的加锁协议，消除 Elle 检出的 G1c 循环信息流环。
///
/// 场景说明：
/// 进程 0 执行 `[:append :log_a 1]` 并读取 `:log_b`；进程 1 并发执行 `[:append :log_b 2]` 并读取 `:log_a`。
/// 当前实现写完第一个日志后**立刻释放了锁**再去锁第二个日志读取，导致两个进程互相读到对方的新写入，
/// 形成 `P0 <-wr- P1` 与 `P1 <-wr- P0` 的双向循环依赖环（违反 Read Committed / Serializable）！
///
/// 修复要求：
/// - 保持双线程并发发起（两个线程的 `Invoke` 事件仍通过 `start_barrier` 在加锁前记录，请勿删改 `Invoke` 记录逻辑）；
/// - 将临界区改为**两阶段加锁且按全局固定锁序加锁**（利用 `LogKey: Ord`：先锁 `min(w_key, r_key)`、再锁 `max(w_key, r_key)`；
///   注意切勿按各自 `(w_key, r_key)` 反序加双锁，否则触发 AB-BA 死锁！），在同一双锁保护期内完成追加与读取后再统一放锁。
pub fn run_atomic_dual_append(
    fs: &Arc<DualLogFs>,
    p0_op: (LogKey, u64, LogKey),
    p1_op: (LogKey, u64, LogKey),
) -> Vec<ListTxnEvent> {
    let history: Arc<Mutex<Vec<ListTxnEvent>>> = Arc::new(Mutex::new(Vec::with_capacity(4)));
    let start_barrier = Arc::new(Barrier::new(2));

    let mut handles = Vec::with_capacity(2);
    for (proc_id, (w_key, val, r_key)) in [(0usize, p0_op), (1usize, p1_op)] {
        let fs_ref = Arc::clone(fs);
        let hist_ref = Arc::clone(&history);
        let bar_ref = Arc::clone(&start_barrier);

        handles.push(std::thread::spawn(move || {
            // 两个客户端进程同时发起黑盒系统调用（记录 :invoke）
            hist_ref.lock().unwrap().push(ListTxnEvent {
                kind: EventKind::Invoke,
                process: proc_id,
                mops: vec![ListMop::Append(w_key, val), ListMop::ReadInvoke(r_key)],
            });
            bar_ref.wait();

            let (first_key, second_key) = if w_key <= r_key {
                (w_key, r_key)
            } else {
                (r_key, w_key)
            };
            let mut first_log = fs_ref.lock_log(first_key);
            let mut second_log = fs_ref.lock_log(second_key);

            let (w_log, r_log) = if w_key == first_key {
                (&mut *first_log, &*second_log)
            } else {
                (&mut *second_log, &*first_log)
            };
            w_log.push(val);
            let observed = r_log.clone();
            drop(second_log);
            drop(first_log);

            // 记录系统调用返回结果（:ok）
            hist_ref.lock().unwrap().push(ListTxnEvent {
                kind: EventKind::Ok,
                process: proc_id,
                mops: vec![
                    ListMop::Append(w_key, val),
                    ListMop::ReadOk(r_key, observed),
                ],
            });
        }));
    }

    for h in handles {
        h.join().expect("worker panicked");
    }
    Arc::try_unwrap(history).unwrap().into_inner().unwrap()
}

/// C2: 站在黑盒测试设计者角度，构造一段能被 `elle-cli --model rw-register -c serializable`
/// 判定为存在读写依赖环（`valid?: false`）的最小 Clojure EDN 并发历史（至少 4 行事件）。
///
/// 提示（以经典写偏序 G2-item 反依赖环为例，也可参考 `elle/example.edn` 的语法格式）：
/// - `:index 0`（`:process 0` `:invoke`）：`[[:w :x 1] [:r :y nil]]`
/// - `:index 1`（`:process 1` `:invoke`）：`[[:w :y 1] [:r :x nil]]`
/// - `:index 2`（`:process 0` `:ok`）    ：`[[:w :x 1] [:r :y nil]]`（P0 读到 :y 被 P1 覆写前的初始值 nil，产生 rw 边 P0 -> P1）
/// - `:index 3`（`:process 1` `:ok`）    ：`[[:w :y 1] [:r :x nil]]`（P1 读到 :x 被 P0 覆写前的初始值 nil，产生 rw 边 P1 -> P0）
pub fn build_rw_cycle_history_edn() -> String {
    // ===== 00 BEGIN =====
    [
        "{:index 0, :type :invoke, :process 0, :f :txn, :value [[:r :a nil] [:w :b 10]]}",
        "{:index 1, :type :invoke, :process 1, :f :txn, :value [[:r :b nil] [:w :c 20]]}",
        "{:index 2, :type :invoke, :process 2, :f :txn, :value [[:r :c nil] [:w :a 30]]}",
        "{:index 3, :type :ok,     :process 0, :f :txn, :value [[:r :a nil] [:w :b 10]]}",
        "{:index 4, :type :ok,     :process 1, :f :txn, :value [[:r :b nil] [:w :c 20]]}",
        "{:index 5, :type :ok,     :process 2, :f :txn, :value [[:r :c nil] [:w :a 30]]}",
    ]
    .join("\n")
    // ===== 00 END =====
}
