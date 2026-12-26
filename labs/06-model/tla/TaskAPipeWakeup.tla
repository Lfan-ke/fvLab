---- MODULE TaskAPipeWakeup ----
\* 任务 A1：用 TLA+ / TLC 显式穷举捕获内核管道阻塞读的“唤醒丢失”（Lost Wakeup）协议漏洞。
\* 本文件需修改：ReaderCommitSleep（A1）。
\*
\* HB Hint（课堂问答留存——TLA+ / Quint 是不是把源码编译为状态机？算不算“模拟主要逻辑”？）：
\* 1. 问：TLC / Quint 是不是把 C / Rust 代码编译成状态机？
\*    答：恰恰相反，它们完全不吃业务源码！真实内核代码（如 Linux `fs/pipe.c`）含页数组、锁、信号与分配器，状态位宽数万比特，
\*    直接做状态枚举一秒爆内存。TLA+ 与 Quint 是由人脑脱开代码，把核心总线握手或同步协议手工降维成只有两三个变量的“数学沙盘图纸”，
\*    专杀返工代价最高的架构级先天缺陷；软肋则是留有“图纸对、转写代码手抖错”的规约-实现鸿沟。
\* 2. 问：换句话说就是抽出主要逻辑先“模拟”一下确保可用？
\*    答：抽出主要逻辑完全精准，但比第 5 阶 MadSim 的有限种子“模拟（挑几百条路走走）”狠得多——模型检验是洪水漫灌式把主要逻辑迷宫的
\*    每一条并发岔路全部走穿，既用可达性探针确认主干“正常可用”，又在数学全集上封死任何极端交错的死锁与唤醒丢失。
EXTENDS Integers

PIPE_CAP == 2

VARIABLES
    \* @type: Int;
    buf_count,
    \* @type: Str;
    reader_state

Init ==
    /\ buf_count = 0
    /\ reader_state = "Running"

\* 管道非空时，运行态读者消费 1 字节
ReaderConsume ==
    /\ reader_state = "Running"
    /\ buf_count > 0
    /\ buf_count' = buf_count - 1
    /\ UNCHANGED reader_state

\* 管道为空时，读者第一步准备入睡（尚未真正挂起）
ReaderPrepareSleep ==
    /\ reader_state = "Running"
    /\ buf_count = 0
    /\ reader_state' = "Preparing"
    /\ UNCHANGED buf_count

\* A1: 修复读者入睡前的二次条件复查（对应 Linux prepare_to_wait 后的复检协议）。
\*
\* HB Hint（逐行语法与协议原理解析）：
\* 1. `/\ reader_state = "Preparing"` 是动作触发的“守卫条件”（无撇号读旧状态）：只有处于准备入睡态才能走这一步；
\* 2. `/\ reader_state' = IF buf_count = 0 THEN "Sleeping" ELSE "Running"`（带撇号 `'` 约束下一拍新状态）：
\*    - 若此刻复查 `buf_count = 0`（写者没在窗口期插队写数据），才真正挂起为 `"Sleeping"`；
\*    - 若此刻发现 `buf_count > 0`（写者刚在 `ReaderPrepareSleep` 之后插队写了数据，且因当时读者还不是 `"Sleeping"` 导致唤醒落空），
\*      读者立刻自救切回 `"Running"` 自行消费，彻底封死“带数据睡死”的 Lost Wakeup！
\* 3. `/\ UNCHANGED buf_count` 等价于 `buf_count' = buf_count`；在 TLA+ 里绝不能省略，否则下一拍 `buf_count` 会变成宇宙任意值。
ReaderCommitSleep ==
    /\ reader_state = "Preparing"
    /\ reader_state' = IF buf_count = 0 THEN "Sleeping" ELSE "Running"
    /\ UNCHANGED buf_count

\* ===== HB 01 BEGIN =====
\* HB Hint（拆成两个互斥析取子动作 `\/` 的等价写法，在大型 TLA+ 规约里更利于 TLC 统计各分支覆盖次数）：
\* ReaderCommitSleep ==
\*     /\ reader_state = "Preparing"
\*     /\ \/ /\ buf_count = 0
\*           /\ reader_state' = "Sleeping"
\*        \/ /\ buf_count > 0
\*           /\ reader_state' = "Running"
\*     /\ UNCHANGED buf_count
\* ===== HB 01 END =====

\* 写者写入 1 字节，并在读者已处于 "Sleeping" 时将其唤醒为 "Running"
WriterProduce ==
    /\ buf_count < PIPE_CAP
    /\ buf_count' = buf_count + 1
    /\ reader_state' = IF reader_state = "Sleeping" THEN "Running" ELSE reader_state

Next ==
    \/ ReaderConsume
    \/ ReaderPrepareSleep
    \/ ReaderCommitSleep
    \/ WriterProduce

TypeOK ==
    /\ buf_count \in 0..PIPE_CAP
    /\ reader_state \in {"Running", "Preparing", "Sleeping"}

\* 核心安全性不变量：绝不允许缓冲区已有可读数据而读者却处于永久睡眠态
NoLostWakeup ==
    ~(reader_state = "Sleeping" /\ buf_count > 0)
====
