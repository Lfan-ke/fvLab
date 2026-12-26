# 阶段导读

本册是阶段 4 的入门导读，梳理多核弱内存序模型检验工具 `Loom` 与黑盒并发历史检验器 `Elle` 的演进脉络、核心原理、语法接口与高频陷阱。动手前可先在「3 示例」页签阅读 [src/example.rs](src/example.rs) 与 [elle/example.edn](elle/example.edn)，再依次完成 [src/task_a.rs](src/task_a.rs)、[src/task_b.rs](src/task_b.rs) 与 [src/task_c.rs](src/task_c.rs)。

## 历史沿革与当下生态

### 从顺序一致性幻觉到白盒弱内存序穷举

- **x86 本机测试全绿的假象**：1979 年 Leslie Lamport 提出顺序一致性（Sequential Consistency），假定所有核心看到的内存读写像单开关轮流切入全局总线一样整齐。但现代多核处理器为了掩盖访存延迟，普遍引入写缓冲（Store Buffer）与失效队列（Invalidation Queue），加上编译器乱序优化，不同核心看到的读写顺序可以合法错位。x86-64 硬件采用较强的 TSO 模型（普通加载与存储自带获取/释放约束），导致大量写错内存序的无锁代码在 x86 开发机上跑十万次 `cargo test` 都全绿，一迁移到 ARM64 或 RISC-V（RVWMO 弱内存模型）多核板卡上就在高负载下偶发静默脏读或释放后使用（UAF）。
- **CDSChecker、DPOR 与 `Loom` 的诞生**：2005 年 Cormac Flanagan 与 Patrice Godefroid 提出动态偏序约简（DPOR），剪除等价的无关线程交错；2013 年 Brian Norris 与 Brandon Demsky 发表 **CDSChecker**（OOPSLA 2013），把 C11 弱内存模型的修改序（Modification Order）与读来源集合（Reads-From）做进确定性无状态模型检验。2019 年起，Tokio 核心作者 Carl Lerche 将这一路线引入 Rust 生态开源为 [tokio-rs/loom](https://github.com/tokio-rs/loom)，成为 `tokio`、`crossbeam` 与诸多 Rust 内核同步原语的标准门禁。

### 从指数级线性化搜索到 Elle 黑盒依赖图检测

- **无源码黑盒并发检验的痛点**：`Loom` 要求被测代码通过条件编译把底层原子类型替换为 `loom::sync::atomic`。但如果你测试的是外部编译好的操作系统内核、文件系统、驱动程序或分布式存储（无源码或无法替换内部原语），手里只有用户态多进程并发调用与返回的**黑盒历史日志**。
- **为什么单线程 Story / Scene 比对在多核并发下会失效**：在单线程场景式（Event / Scene / Story）测试中，剧本写定“先写 `A` 再写 `B`”，标准输出唯一确定为 `"AB"`。但进入多核并发后，进程 0 写 `"A"` 与进程 1 并发写 `"B"`，受硬件与内核调度影响，最终落盘 `"AB"` 或 `"BA"` 都完全合法——若强行拿某次参考执行跑出的 `"AB"` 去判 `"BA"` 错误，会产生海量误报。因此黑盒并发检验录制的不是“预设唯一答案的剧本”，而是多进程真实压测现场的“庭审笔录”（谁何时 `:invoke` 发起、何时 `:ok` 观察到什么结果）：完全不需要参考实现陪跑，直接核查所有进程的供词之间是否自相矛盾（拼出因果死环）。
- **从 `Knossos` 到 `Elle` 的算法飞跃**：早期 Jepsen 使用基于 Herlihy & Wing（1990）线性化定义的 `Knossos`，靠回溯搜索所有合法串行排列（NP 完全问题），并发客户端超过十几个就会指数爆炸超时。2020 年 Kyle Kingsbury 与 Peter Alvaro 在 VLDB 发表 [jepsen-io/elle](https://github.com/jepsen-io/elle)：只要测试端每次写入**互不重复的值**（或向列表追加元素），就能直接从外部读取到的结果逆向还原 Atul Adya（1999）事务依赖图，用 Tarjan 强连通分量算法在**线性时间**内揪出脏读、更新丢失与不可串行化依赖环。本关通过跨平台命令行前端 [ligurio/elle-cli](https://github.com/ligurio/elle-cli) 直接驱动原版 `jepsen.elle` 引擎。

## 工具分工与核心心智模型

| 维度 | `Kani` / `CBMC`（阶段 3） | `Loom`（白盒并发） | `Elle`（黑盒历史） |
| :--: | :--: | :--: | :--: |
| 检验对象 | 单线程 C/Rust 源码 | 接入 `loom::sync` 的无锁/锁原语 | 任意黑盒系统的外部调用返回历史 |
| 擅长抓的缺陷 | 算术回绕、数组越界、单线程分支分叉 | 弱内存序错配、TOCTOU 竞态、UAF 数据竞争 | 跨对象非原子更新、脏读、读写反依赖环 |
| 核心算法 | 循环展开转 SSA + SAT 求解 | C11 因果向量时钟 + DPOR 交错穷举 | 观测值反推 Adya 依赖图 + 强连通环检测 |
| 规模边界 | 单线程展开上界 $k$ | 2 至 4 线程、数步原子交互小核心 | 数万至数十万条已观测并发事务历史 |

### C11 原子内存序与双边同步法则

在 Rust 与 C11 内存模型中，原子内存序决定的不是“当前这一个原子变量准不准”，而是**它前后的普通内存（如 `UnsafeCell` 载荷、结构体字段）能不能越过它乱序漂移**：

| 内存序 | 核心语义 | 典型场景 |
| :--: | :--: | :--: |
| `Ordering::Relaxed` | 仅保证该原子变量自身读写不可撕裂，**不建立任何跨线程因果顺序** | 单纯统计计数器（不拿来保护其他内存） |
| `Ordering::Release` | **发布屏障**（用于写或读改写）：本线程在此之前的全部内存读写，绝不能漂移到该操作之后 | 写完共享载荷后置就绪位、引用计数递减释放前序访问 |
| `Ordering::Acquire` | **获取屏障**（用于读、读改写或 `fence`）：本线程在此之后的全部内存读写，绝不能漂移到该操作之前 | 看到就绪位后读载荷、最后一个引用计数归零后独占回收内存 |
| `Ordering::AcqRel` | 读改写操作（`fetch_sub`、`compare_exchange`）同时具备 `Acquire` 与 `Release` | 既要发布本线程前序修改，又要当场获取他线程前序修改 |
| `Ordering::SeqCst` | 在 `AcqRel` 基础上强制所有核心对全部 `SeqCst` 操作看到同一条全局总顺序 | 极少数多变量独立写后互读协议（如 Dekker 互斥），代价最高 |

- **双边配对铁律**：跨线程 `happens-before` 同步边必须由**写端的 `Release` 与读到该修改的 `Acquire` 双边配对**才能闭合。只写 `Release` 而对端用 `Relaxed`，或者对端写了 `Acquire` 而发布端用 `Relaxed`，因果边都会断裂，`Loom` 的 `UnsafeCell` 向量时钟会立即捕获并发数据竞争。

### Elle 的三类依赖边与异常环

`Elle` 把每个黑盒事务看作图上的一个顶点，从观测日志自动推导四类有向边：

- **写读边 `wr`（Write-Read）**：事务 $T_1$ 写入了唯一值 `v`，事务 $T_2$ 随后读到了 `v`，必有 $T_1 \to_{wr} T_2$。
- **写写边 `ww`（Write-Write）**：在 `list-append` 模型中若观察到列表为 `[1, 2]`，说明追加 `1` 的事务先于追加 `2` 的事务生效，即 $T_1 \to_{ww} T_2$。
- **读写反依赖边 `rw`（Read-Write Anti-dependency）**：事务 $T_1$ 读到了旧值（例如初始态 `nil` 或版本 `1`），而事务 $T_2$ 把该键覆写成了新版本 `2`，则在串行顺序中 $T_1$ 必须排在 $T_2$ 之前，即 $T_1 \to_{rw} T_2$。
- **会话与实时边 `process` / `realtime`**：同一客户端进程内先后发起的事务满足 $T_a \to_{p} T_b$。

一旦这些有向边拼出**有向环**（如 $T_0 \to T_1 \to T_0$），就证明世界上**不存在任何一种合法的串行执行顺序**能解释这份外部日志：

| 异常代号 | 环的构成特征 | 违反的最低隔离级别 | 操作系统对应场景 |
| :--: | :--: | :--: | :--: |
| `G0`（脏写环） | 纯由 `ww` 写写边构成的环 | 读未提交（Read Uncommitted） | 双文件写锁未按统一顺序持有，更新顺序交叉倒置 |
| `G1a` / `G1b` | 读到已中止事务或中间半成品脏值 | 读已提交（Read Committed） | 系统调用中途出错回滚前，中间页缓存已被他进程读走 |
| `G1c`（循环信息流） | 包含 `wr` 写读边（可混合 `ww`）的有向环 | 读已提交（Read Committed） | 进程 0 读到进程 1 的新写入，进程 1 同时也读到进程 0 的新写入 |
| `G-single` / `G2-item` | 必须包含至少一条 `rw` 反依赖边才闭合的环 | 可重复读 / 可串行化（Serializable） | 两个进程同时读到旧状态后各自写入不同对象（写偏序 Write Skew） |

## 基础语法与常用接口速查

### Loom 双轨条件编译与模型入口

生产代码既不能直接打入模型检验器（`loom` 为穷举弱内存序把多线程接管为单核协程并附加向量时钟，慢数百倍），也**绝不能靠“把生产 `std::sync` 代码复制一份改成 `loom::sync` 去测”**（两份代码一旦漂移就会漏检）。工业界（如 `tokio`、`crossbeam`）的标准做法是只写**唯一一份业务源码**，通过 20 行薄门面按 `#[cfg(loom)]` 切换同步原语（本关 [src/specs.rs](src/specs.rs) 已为你封装好统一的 `sync` 模块，并用内联 `.with` / `.with_mut` 抹平了 `std` 与 `loom` 在 `UnsafeCell` 上的唯一签名差异，配合 `Cargo.toml` 的 `[target.'cfg(loom)'.dependencies]` 实现生产构建零字节开销）：

| 接口 | 用法与说明 |
| :--: | :--: |
| `loom::model(\|\| { ... })` | 穷举闭包内所有线程交错与合法 C11 弱内存读取组合；闭包会被反复重跑数十至数千次 |
| `Builder::new()` + `preemption_bound` | 当线程或循环步数较多时，限制最大抢占切换次数（如 `Some(2)`）控制状态空间 |
| `UnsafeCell::with(\|ptr\| unsafe { *ptr })` | 登记一次非原子共享读；若存在无 `happens-before` 保护的并发写，`Loom` 当场 `panic!` |
| `UnsafeCell::with_mut(\|ptr\| unsafe { *ptr = v })` | 登记一次非原子共享写；若与任何未同步的读或写并发交叠，`Loom` 当场 `panic!` |
| `thread::yield_now()` | 在 `Loom` 下手工编写自旋等待循环时必须调用，主动让出调度权防模型死锁 |
| `RUSTFLAGS="--cfg loom" cargo test --release` | 开启 `loom` 编译开关并建议加 `--release` 提速交错搜索 |

### Elle 历史格式（EDN）与命令行参数

`Elle` 原生采用 Clojure EDN 格式（每行一条事件 Map，逗号可选，`;` 开头为注释）：

```clojure
{:index 0, :type :invoke, :process 0, :f :txn, :value [[:w :x 1] [:r :y nil]]}
{:index 1, :type :ok,     :process 0, :f :txn, :value [[:w :x 1] [:r :y 2]]}
```

- **字段契约**：
  - `:index`：从 `0` 递增的全局日志序号；`:process`：客户端进程/线程整数编号。
  - `:type`：调用发起时记 `:invoke`（此时读操作结果未知，必须填 `nil`）；调用成功返回时记 `:ok`（此时读操作填实际读到的值，如整数 `2`、空值 `nil` 或列表 `[1 2]`）。
  - `:value`：微操作向量——在 `rw-register` 模型下为 `[:r 键 值]` 与 `[:w 键 唯一整数]`；在 `list-append` 模型下为 `[:r 键 列表或nil]` 与 `[:append 键 唯一整数]`。
- **命令行调用**：
  - 寄存器读写检验：`java -jar elle-cli.jar --model rw-register -c serializable -v json history.edn`
  - 列表追加检验：`java -jar elle-cli.jar --model list-append -v json history.edn`

## 无剧透基础小例子

示例一——`Loom` 检验“写载荷 + `Release` 置位 / `Acquire` 读位 + 读载荷”单向发布：

```rust
// 在 #[cfg(loom)] 下穷举所有 C11 内存序交错
#[cfg(all(test, loom))]
#[test]
fn toy_release_acquire_flag() {
    use loom::cell::UnsafeCell;
    use loom::sync::Arc;
    use loom::sync::atomic::{AtomicBool, Ordering};
    use loom::thread;

    loom::model(|| {
        let data = Arc::new((UnsafeCell::new(0u64), AtomicBool::new(false)));
        let d2 = data.clone();

        let writer = thread::spawn(move || {
            d2.0.with_mut(|p| unsafe { *p = 42 });
            d2.1.store(true, Ordering::Release); // 发布前序写入
        });

        if data.1.load(Ordering::Acquire) {      // 若观察到 true，必已同步看到 42
            let v = data.0.with(|p| unsafe { *p });
            assert_eq!(v, 42);
        }
        writer.join().unwrap();
    });
}
```

示例二——一段合法可串行化的 `Elle` `rw-register` 历史（`T0` 写完后 `T1` 读到一致快照）：

```clojure
{:index 0, :type :invoke, :process 0, :f :txn, :value [[:w :inode_sz 4096] [:w :blocks 8]]}
{:index 1, :type :ok,     :process 0, :f :txn, :value [[:w :inode_sz 4096] [:w :blocks 8]]}
{:index 2, :type :invoke, :process 1, :f :txn, :value [[:r :inode_sz nil]  [:r :blocks nil]]}
{:index 3, :type :ok,     :process 1, :f :txn, :value [[:r :inode_sz 4096] [:r :blocks 8]]}
```

## 新手常见踩坑点

- **在 `loom::model` 闭包外部创建了 `loom::sync` 原语**：所有 `Atomic*`、`Arc`、`UnsafeCell` 都必须在 `loom::model(|| { ... })` 内部初始化，否则会因尚未进入调度上下文而直接报 `cannot access Loom execution state from outside a Loom model`。
- **误混用 `std::sync` 与 `loom::sync`**：如果被测结构体内部硬编码了 `std::sync::atomic::AtomicUsize`，`Loom` 完全看不见它的原子读写，只会当成单条盲盒路径跑一遍，产生致命“假绿”。务必统一从 `crate::specs::sync::*` 导入。
- **以为引用计数递减只写 `Ordering::Release` 就够了**：`fetch_sub(1, Release)` 只保证了“前一个线程在放弃引用前的读写被推出去”，但**最后一个线程**看到 `prev == 1` 准备销毁或独占修改底层对象时，如果不补上 `Acquire`（例如对 `prev == 1` 分支加 `atomic::fence(Ordering::Acquire)`，或直接用 `Ordering::AcqRel`），该线程的清理动作依然会往前乱序撞上前一线程的读写！
- **把“先 `load` 判断边界、再 `fetch_add` 扣减”当成原子操作**：两条独立的原子指令拼在一起**不是**原子的！多线程并发预留缓冲区槽位时，必须使用 `compare_exchange_weak` / `compare_exchange` 循环（CAS Loop）在同一拍完成“旧值未变才写入新值”。
- **在 `Loom` 模型里造太大循环或过多线程**：`Loom` 穷举交错树，线程数控制在 `2`～`3` 个、每个线程 `1`～`3` 次原子操作即可抓出几乎所有内存序与竞态漏洞。
- **`Elle` 历史中不同写操作复用了同一个数值**：如果在 `rw-register` 历史里两个事务都执行 `[:w :x 1]`，当第三个事务读出 `1` 时，`Elle` 无法唯一判定这个 `1` 来自谁，就无法建立精确的 `wr` 边。每个写操作对同一键应写入互不重复的值。
- **忘记 `:invoke` 与 `:ok` 微操作一一对应**：`:invoke` 中读操作的值位置必须写 `nil`（如 `[:r :x nil]`），而在对应的 `:ok` 事件中填写真实读到的值（如 `[:r :x 1]` 或未初始化时的 `[:r :x nil]`）。

## 进入实战

读完本册后，切到 TUI 的「2 题目」页签（或打开 [guide.md](guide.md)）查看 3 组并发验证实战任务。
