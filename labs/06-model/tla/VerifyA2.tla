---- MODULE VerifyA2 ----
\* 只读权威验收模块（请勿修改）：由 Apalache 转 Z3 符号检验 1..65536 块写入不变量与满缓冲可达性。
EXTENDS TaskASymbolicPipe

AuthSymbolicPipeInv ==
    /\ 0 <= buf_bytes
    /\ buf_bytes <= 65536
    /\ ~(reader_waiting /\ buf_bytes > 0)

\* 反向可达性探针：若把 WriterWriteChunk 改死为永不触发，则此谓词不会被证伪
AuthCanFillMaxProbe ==
    buf_bytes /= 65536
====
