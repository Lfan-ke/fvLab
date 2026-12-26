//! 任务 C：使用 Jepsen Elle 对黑盒并发系统调用历史执行一致性依赖环检验。
//! 本文件需完成：run_atomic_dual_append（C1）、build_rw_cycle_history_edn（C2）。
//!
//! HB Hint（单线程 Event/Scene/Story 剧本/剧场式模拟 vs 多核并发 EDN 事后笔录）：
//! - 在单线程场景式（Event / Scene / Story）测试中，剧本写好“先 write("A") 再 write("B")”，标准参考答案唯一确定为 "AB"；
//!   但进入多核并发后，进程 0 调 `write("A")` 与进程 1 并发调 `write("B")`，无论落盘是 "AB" 还是 "BA" 都完全合法——
//!   若强行拿某次参考运行跑出的 "AB" 去判跑出 "BA" 的实现错误，会产生海量假阳性误报。
//! - `Elle` 吃的 `.edn` 历史不是预设唯一答案的剧本，而是并发压测现场录下的“黑匣子庭审笔录”（谁何时 `:invoke`、何时拿到什么 `:ok`）：
//!   1. 主力实战用法（对应下方 C1）：开多线程对黑盒系统真实并发施压，自动录下 `:invoke` / `:ok` 历史丢给 `Elle`；
//!      无需任何参考系统在旁陪跑，`Elle` 直接像核对不在场证词一样检查所有进程的观测值是否拼出因果死环。
//!   2. 辅助校准用法（对应下方 C2）：测试设计者人工手写 4 行极简矛盾微故事，用来标定检查器对特定隔离异常的捕获边界。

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

            // ===== 01 BEGIN =====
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
            // ===== 01 END =====

            // ===== HB 02 BEGIN =====
            // HB Hint（兼容自别名参数 `w_key == r_key` 的防自死锁两阶段锁——类比内核 `rename` 同目录判断）：
            // 标准库与内核自旋锁均不可重入；若调用方传入 `(LogA, 1, LogA)`，连锁两次同一把锁会自死锁，故先判相等走单锁分支。
            // let observed = if w_key == r_key {
            //     let mut guard = fs_ref.lock_log(w_key);
            //     guard.push(val);
            //     guard.clone()
            // } else {
            //     let (lo, hi) = (w_key.min(r_key), w_key.max(r_key));
            //     let mut g_lo = fs_ref.lock_log(lo);
            //     let mut g_hi = fs_ref.lock_log(hi);
            //     if w_key == lo {
            //         g_lo.push(val);
            //         g_hi.clone()
            //     } else {
            //         g_hi.push(val);
            //         g_lo.clone()
            //     }
            // };
            // ===== HB 02 END =====

            // ===== HB 03 BEGIN =====
            // HB Hint（利用 `cmp::Ordering` 三路模式匹配统一单锁与正反序双锁）：
            // 通过 `w_key.cmp(&r_key)` 穷举 `Less` / `Equal` / `Greater` 三分支，在块尾由 Rust RAII 自动逆序放锁，无需手写 `drop`。
            // let observed = match w_key.cmp(&r_key) {
            //     std::cmp::Ordering::Equal => {
            //         let mut g = fs_ref.lock_log(w_key);
            //         g.push(val);
            //         g.clone()
            //     }
            //     std::cmp::Ordering::Less => {
            //         let mut gw = fs_ref.lock_log(w_key);
            //         let gr = fs_ref.lock_log(r_key);
            //         gw.push(val);
            //         gr.clone()
            //     }
            //     std::cmp::Ordering::Greater => {
            //         let gr = fs_ref.lock_log(r_key);
            //         let mut gw = fs_ref.lock_log(w_key);
            //         gw.push(val);
            //         gr.clone()
            //     }
            // };
            // ===== HB 03 END =====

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
    // HB 说明（三进程轮转写偏序环 `G2-item`）：
    // P0 读 `:a=nil` 后 P2 写 `:a=30`（`P0 -rw(:a)-> P2`）；
    // P2 读 `:c=nil` 后 P1 写 `:c=20`（`P2 -rw(:c)-> P1`）；
    // P1 读 `:b=nil` 后 P0 写 `:b=10`（`P1 -rw(:b)-> P0`）。
    // 三条 `rw` 反依赖边闭合成 `P0 -> P2 -> P1 -> P0` 有向环，违反 Repeatable Read / Serializable。
    [
        "{:index 0, :type :invoke, :process 0, :f :txn, :value [[:r :a nil] [:w :b 10]]}",
        "{:index 1, :type :invoke, :process 1, :f :txn, :value [[:r :b nil] [:w :c 20]]}",
        "{:index 2, :type :invoke, :process 2, :f :txn, :value [[:r :c nil] [:w :a 30]]}",
        "{:index 3, :type :ok,     :process 0, :f :txn, :value [[:r :a nil] [:w :b 10]]}",
        "{:index 4, :type :ok,     :process 1, :f :txn, :value [[:r :b nil] [:w :c 20]]}",
        "{:index 5, :type :ok,     :process 2, :f :txn, :value [[:r :c nil] [:w :a 30]]}",
    ]
    .join("\n")

    // HB Hint 其他答案与全异常谱系对照：
    // ===== HB 01 BEGIN =====
    // 说明（双进程最小对称写偏序环 `G2-item`）：
    // P0 读到 `:y` 覆写前的 `nil`（`P0 -rw(:y)-> P1`），P1 读到 `:x` 覆写前的 `nil`（`P1 -rw(:x)-> P0`）；
    // 仅需 2 个进程、4 条事件即可构成最小反依赖二元环（注意：此历史可通过 `-c read-committed`，但被 `-c serializable` 拦截）。
    // r#"
    // {:index 0, :type :invoke, :process 0, :f :txn, :value [[:w :x 1] [:r :y nil]]}
    // {:index 1, :type :invoke, :process 1, :f :txn, :value [[:w :y 1] [:r :x nil]]}
    // {:index 2, :type :ok,     :process 0, :f :txn, :value [[:w :x 1] [:r :y nil]]}
    // {:index 3, :type :ok,     :process 1, :f :txn, :value [[:w :y 1] [:r :x nil]]}
    // "#.trim().to_string()
    // ===== HB 01 END =====

    // ===== HB 02 BEGIN =====
    // 说明（四进程菊花链反依赖环 `G2-item`）：
    // 四个并发事务各自“读前邻旧值 `nil`、写后邻新值”，形成 `P0 -rw(:k0)-> P3 -rw(:k3)-> P2 -rw(:k2)-> P1 -rw(:k1)-> P0` 四元长环，
    // 验证 Tarjan 强连通分量（SCC）算法对任意长度 $N$ 阶反依赖环同样线性时间捕获。
    // r#"
    // {:index 0, :type :invoke, :process 0, :f :txn, :value [[:r :k0 nil] [:w :k1 1]]}
    // {:index 1, :type :invoke, :process 1, :f :txn, :value [[:r :k1 nil] [:w :k2 2]]}
    // {:index 2, :type :invoke, :process 2, :f :txn, :value [[:r :k2 nil] [:w :k3 3]]}
    // {:index 3, :type :invoke, :process 3, :f :txn, :value [[:r :k3 nil] [:w :k0 4]]}
    // {:index 4, :type :ok,     :process 0, :f :txn, :value [[:r :k0 nil] [:w :k1 1]]}
    // {:index 5, :type :ok,     :process 1, :f :txn, :value [[:r :k1 nil] [:w :k2 2]]}
    // {:index 6, :type :ok,     :process 2, :f :txn, :value [[:r :k2 nil] [:w :k3 3]]}
    // {:index 7, :type :ok,     :process 3, :f :txn, :value [[:r :k3 nil] [:w :k0 4]]}
    // "#.trim().to_string()
    // ===== HB 02 END =====

    // ===== HB 03 BEGIN =====
    // 说明（多键批量事务交叉写偏序 `G2-item`）：
    // P0 批量读取 `{:p, :q}` 后批量写入 `{:r, :s}`；P1 反向批量读取 `{:r, :s}` 后写入 `{:p, :q}`，
    // 两顶点之间同时张开多条平行 `rw` 边（`:p/:q` 与 `:r/:s`），模拟内核复合系统调用跨多对象快照撕裂。
    // r#"
    // {:index 0, :type :invoke, :process 0, :f :txn, :value [[:r :p nil] [:r :q nil] [:w :r 11] [:w :s 12]]}
    // {:index 1, :type :invoke, :process 1, :f :txn, :value [[:r :r nil] [:r :s nil] [:w :p 21] [:w :q 22]]}
    // {:index 2, :type :ok,     :process 0, :f :txn, :value [[:r :p nil] [:r :q nil] [:w :r 11] [:w :s 12]]}
    // {:index 3, :type :ok,     :process 1, :f :txn, :value [[:r :r nil] [:r :s nil] [:w :p 21] [:w :q 22]]}
    // "#.trim().to_string()
    // ===== HB 03 END =====

    // ===== HB 04 BEGIN =====
    // 说明（带只读旁观噪声进程的依赖环提取 `G2-item`）：
    // P2 只读 `:m=nil`，仅产生单向出边 `P2 -rw(:m)-> P0`（入度为 0，不在环上）；
    // Elle 的强连通分量分解会自动剥离 P2 这类旁观噪声节点，精准定位核心异常环 `P0 <-> P1`。
    // r#"
    // {:index 0, :type :invoke, :process 0, :f :txn, :value [[:w :m 7] [:r :n nil]]}
    // {:index 1, :type :invoke, :process 1, :f :txn, :value [[:w :n 8] [:r :m nil]]}
    // {:index 2, :type :ok,     :process 0, :f :txn, :value [[:w :m 7] [:r :n nil]]}
    // {:index 3, :type :invoke, :process 2, :f :txn, :value [[:r :m nil]]}
    // {:index 4, :type :ok,     :process 1, :f :txn, :value [[:w :n 8] [:r :m nil]]}
    // {:index 5, :type :ok,     :process 2, :f :txn, :value [[:r :m nil]]}
    // "#.trim().to_string()
    // ===== HB 04 END =====

    // ===== HB 05 BEGIN =====
    // 说明（64 位无符号上界 `u64::MAX` 大整数 EDN 自动升阶 `G2-item`）：
    // `18446744073709551615`（$2^{64}-1$）超出 JVM 有符号 `Long::MAX_VALUE`（$2^{63}-1$），
    // Clojure EDN 读取器会自动无损提升为任意精度 `BigInt` 参与唯一值追踪，不会发生 64 位截断碰撞。
    // r#"
    // {:index 0, :type :invoke, :process 0, :f :txn, :value [[:w :u 18446744073709551615] [:r :v nil]]}
    // {:index 1, :type :invoke, :process 1, :f :txn, :value [[:w :v 1234567890123456789] [:r :u nil]]}
    // {:index 2, :type :ok,     :process 0, :f :txn, :value [[:w :u 18446744073709551615] [:r :v nil]]}
    // {:index 3, :type :ok,     :process 1, :f :txn, :value [[:w :v 1234567890123456789] [:r :u nil]]}
    // "#.trim().to_string()
    // ===== HB 05 END =====

    // ===== HB 06 BEGIN =====
    // 说明（HB 修正版——读写角色彻底分离的四进程分叉观测环 `G-nonadjacent-item` / Long Fork）：
    // 原草稿让只读进程 P0、P1 全读 `nil`，导致图上只有 `{P0, P1} -rw-> {P2, P3}` 的二分有向无环图（串行序 P0->P1->P2->P3 完全合法，`valid?: true`）！
    // 修正后：P2 只写 `:x=501`、P3 只写 `:y=502`（两个写者互不碰对方的键）；
    // 只读观察者 P0 看到 `:x=501, :y=nil`（断言 P2 先于 P3：`P2 -wr(:x)-> P0 -rw(:y)-> P3`），
    // 只读观察者 P1 却看到 `:y=502, :x=nil`（断言 P3 先于 P2：`P3 -wr(:y)-> P1 -rw(:x)-> P2`），
    // 四节点交替 `wr -> rw -> wr -> rw` 闭合成非相邻反依赖环 `G-nonadjacent-item`！
    // r#"
    // {:index 0, :type :invoke, :process 0, :f :txn, :value [[:r :x nil] [:r :y nil]]}
    // {:index 1, :type :invoke, :process 1, :f :txn, :value [[:r :y nil] [:r :x nil]]}
    // {:index 2, :type :invoke, :process 2, :f :txn, :value [[:w :x 501]]}
    // {:index 3, :type :invoke, :process 3, :f :txn, :value [[:w :y 502]]}
    // {:index 4, :type :ok,     :process 0, :f :txn, :value [[:r :x 501] [:r :y nil]]}
    // {:index 5, :type :ok,     :process 1, :f :txn, :value [[:r :y 502] [:r :x nil]]}
    // {:index 6, :type :ok,     :process 2, :f :txn, :value [[:w :x 501]]}
    // {:index 7, :type :ok,     :process 3, :f :txn, :value [[:w :y 502]]}
    // "#.trim().to_string()
    // ===== HB 06 END =====

    // ===== HB 07 BEGIN =====
    // 说明（`G1c` 双向写读循环信息流环 `wr + wr`——比 `G2-item` 更严重的读已提交违例）：
    // P0 写 `:x=1` 并读到 P1 写的 `:y=2`（`P1 -wr(:y)-> P0`）；P1 写 `:y=2` 并读到 P0 写的 `:x=1`（`P0 -wr(:x)-> P1`）。
    // 纯由 `wr` 因果边构成闭环，意味着两事务互以对方已生效为前提，连最低的 `read-committed` 隔离级别都直接击穿。
    // r#"
    // {:index 0, :type :invoke, :process 0, :f :txn, :value [[:w :x 1] [:r :y nil]]}
    // {:index 1, :type :invoke, :process 1, :f :txn, :value [[:w :y 2] [:r :x nil]]}
    // {:index 2, :type :ok,     :process 0, :f :txn, :value [[:w :x 1] [:r :y 2]]}
    // {:index 3, :type :ok,     :process 1, :f :txn, :value [[:w :y 2] [:r :x 1]]}
    // "#.trim().to_string()
    // ===== HB 07 END =====

    // ===== HB 08 BEGIN =====
    // 说明（`G-single-item` 单反依赖读偏序环 `wr + rw`——撕裂多对象原子快照）：
    // P0 在同一事务内原子更新 `:x=1` 与 `:y=1`；只读进程 P1 却读到了旧的 `:x=nil`（`P1 -rw(:x)-> P0`）和新的 `:y=1`（`P0 -wr(:y)-> P1`）！
    // 全环仅含 1 条 `rw` 反依赖边与 1 条 `wr` 写读边，典型对应内核修改文件数据页与 inode 元数据时未加统一读写锁导致的半新半旧观测。
    // r#"
    // {:index 0, :type :invoke, :process 0, :f :txn, :value [[:w :x 1] [:w :y 1]]}
    // {:index 1, :type :invoke, :process 1, :f :txn, :value [[:r :x nil] [:r :y nil]]}
    // {:index 2, :type :ok,     :process 0, :f :txn, :value [[:w :x 1] [:w :y 1]]}
    // {:index 3, :type :ok,     :process 1, :f :txn, :value [[:r :x nil] [:r :y 1]]}
    // "#.trim().to_string()
    // ===== HB 08 END =====

    // ===== HB 09 BEGIN =====
    // 说明（读改写交叉覆盖环 `G1c`）：
    // P0 与 P1 均先读后写 `:x` 和 `:y`：P1 在 `:x` 上读到了 P0 写的 `1` 并覆写为 `2`（`P0 -wr(:x)-> P1`），
    // P0 却在 `:y` 上读到了 P1 写的 `2` 并覆写为 `1`（`P1 -wr(:y)-> P0`），直接抓出两个复合更新在两个资源上加锁次序颠倒。
    // r#"
    // {:index 0, :type :invoke, :process 0, :f :txn, :value [[:r :x nil] [:w :x 1] [:r :y nil] [:w :y 1]]}
    // {:index 1, :type :invoke, :process 1, :f :txn, :value [[:r :x nil] [:w :x 2] [:r :y nil] [:w :y 2]]}
    // {:index 2, :type :ok,     :process 0, :f :txn, :value [[:r :x nil] [:w :x 1] [:r :y 2]   [:w :y 1]]}
    // {:index 3, :type :ok,     :process 1, :f :txn, :value [[:r :x 1]   [:w :x 2] [:r :y nil] [:w :y 2]]}
    // "#.trim().to_string()
    // ===== HB 09 END =====

    // ===== HB 10 BEGIN =====
    // 说明（`G1b` 事务内未提交中间态脏读 Intermediate Read——单键即可触发）：
    // P0 在同一个原子操作内先向 `:x` 写入临时值 `1`、随后覆写为最终值 `2`；
    // 外部进程 P1 竟然观测到了本该被事务内部覆盖隐藏的中间半成品 `1`，无需多键成环即被 Elle 判定违反 `read-committed`！
    // r#"
    // {:index 0, :type :invoke, :process 0, :f :txn, :value [[:w :x 1] [:w :x 2]]}
    // {:index 1, :type :invoke, :process 1, :f :txn, :value [[:r :x nil]]}
    // {:index 2, :type :ok,     :process 0, :f :txn, :value [[:w :x 1] [:w :x 2]]}
    // {:index 3, :type :ok,     :process 1, :f :txn, :value [[:r :x 1]]}
    // "#.trim().to_string()
    // ===== HB 10 END =====
}
