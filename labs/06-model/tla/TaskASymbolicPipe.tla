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
\*
\* HB Hint（Apalache Snowcat 类型注解与 Z3 符号归约解析）：
\* 1. 下方紧贴算子的 Snowcat 类型签名（TLC 会当普通注释忽略，注意注释内不要重复出现多余的 at-type 标记）：
\*    声明算子入参 `chunk` 是整数 `Int`，返回状态转移布尔谓词 `Bool`；
\* 2. 下方 `Next` 中的 `\E chunk \in 1..PIPE_MAX : WriterWriteChunk(chunk)` 读作“存在 1..65536 中的某个 chunk”：
\*    - 若交给 TLC，它会傻傻循环枚举 65536 个具体整数分支；
\*    - 交给 Apalache，它直接声明一个 Z3 符号变量 `chunk` 加上 `1 <= chunk /\ chunk <= 65536`，一步到位求解！
\* 3. `buf_bytes + chunk <= PIPE_MAX` 守住任意块大小写入后的总字节数不溢出 65536；
\* 4. `reader_waiting' = FALSE` 确保一旦写入正数块（`chunk > 0`），任何正在等待的读者立即脱离等待态。
\* @type: Int => Bool;
WriterWriteChunk(chunk) ==
    /\ chunk > 0
    /\ buf_bytes + chunk <= PIPE_MAX
    /\ buf_bytes' = buf_bytes + chunk
    /\ reader_waiting' = FALSE

\* ===== HB 01 BEGIN =====
\* HB Hint（移项减法守卫写法——与第一阶无符号防回绕 `chunk <= PIPE_MAX - buf_bytes` 思维一脉相承，切换时保留上方单条类型签名即可）：
\* WriterWriteChunk(chunk) ==
\*     /\ chunk \in 1..(PIPE_MAX - buf_bytes)
\*     /\ buf_bytes' = buf_bytes + chunk
\*     /\ reader_waiting' = IF reader_waiting THEN FALSE ELSE reader_waiting
\* ===== HB 01 END =====

Next ==
    \/ ReaderWaitOrDrain
    \/ \E chunk \in 1..PIPE_MAX : WriterWriteChunk(chunk)

SymbolicPipeInv ==
    /\ 0 <= buf_bytes
    /\ buf_bytes <= PIPE_MAX
    /\ ~(reader_waiting /\ buf_bytes > 0)
====
