---- MODULE TaskAPipeWakeup ----
\* 任务 A1：用 TLA+ / TLC 显式穷举捕获内核管道阻塞读的“唤醒丢失”（Lost Wakeup）协议漏洞。
\* 本文件需修改：ReaderCommitSleep（A1）。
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
