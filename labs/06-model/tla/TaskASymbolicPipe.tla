---- MODULE TaskASymbolicPipe ----
\* 任务 A2：用 Apalache（TLA+ 转 Z3 符号模型检验）验证大参数域（1..65536）管道块写入协议。
\* 本文件需修改：WriterWriteChunk（A2）。
\*
\* 为什么这里用 Apalache 而不是 TLC？
\* 每一步写者都可以任选 chunk \in 1..65536 字节，显式枚举 4 步的分叉数高达 65536^4 ≈ 1.8×10^19；
\* 而 Apalache 将 chunk 编译为单个 Z3 符号整数变量，亚秒级即可覆盖全部 65536 种块大小组合！
EXTENDS Integers

PIPE_MAX == 65536

VARIABLES
    \* @type: Int;
    buf_bytes,
    \* @type: Bool;
    reader_waiting

Init ==
    /\ buf_bytes = 0
    /\ reader_waiting = FALSE

\* 读者动作：若缓冲区为空则登记等待（reader_waiting = TRUE），否则一次性读空全部字节
ReaderWaitOrDrain ==
    IF buf_bytes = 0
    THEN /\ reader_waiting' = TRUE
         /\ UNCHANGED buf_bytes
    ELSE /\ buf_bytes' = 0
         /\ reader_waiting' = FALSE

\* A2: 修复大跨度符号块写入的容量上界守卫与读者唤醒逻辑。
\* 当前存在两处协议缺陷：
\* 1. 容量守卫只写了 buf_bytes < PIPE_MAX，未约束写入后的总长 buf_bytes + chunk <= PIPE_MAX；
\* 2. 写入正数块后写了 UNCHANGED reader_waiting，漏掉了将 reader_waiting' 置为 FALSE 唤醒等待中的读者。
\* @type: Int => Bool;
WriterWriteChunk(chunk) ==
    /\ chunk > 0
    /\ buf_bytes < PIPE_MAX
    /\ buf_bytes' = buf_bytes + chunk
    /\ UNCHANGED reader_waiting

Next ==
    \/ ReaderWaitOrDrain
    \/ \E chunk \in 1..PIPE_MAX : WriterWriteChunk(chunk)

SymbolicPipeInv ==
    /\ 0 <= buf_bytes
    /\ buf_bytes <= PIPE_MAX
    /\ ~(reader_waiting /\ buf_bytes > 0)
====
