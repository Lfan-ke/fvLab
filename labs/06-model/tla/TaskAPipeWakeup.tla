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
\* 当前缺陷：读者在 "Preparing" 态未复查 buf_count 是否仍为 0 就盲目切入 "Sleeping"！
\* 一旦写者在 ReaderPrepareSleep 与 ReaderCommitSleep 之间抢先写入数据（此时读者还不是 "Sleeping"，唤醒落空），
\* 读者紧接着无条件睡下，就会陷入“缓冲区有数据（buf_count > 0）却永远睡死”的唤醒丢失故障！
\* 修复要求：当 buf_count = 0 时令 reader_state' = "Sleeping"，否则取消睡眠恢复为 "Running"。
ReaderCommitSleep ==
    /\ reader_state = "Preparing"
    /\ reader_state' = "Sleeping"
    /\ UNCHANGED buf_count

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
