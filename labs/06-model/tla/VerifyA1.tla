---- MODULE VerifyA1 ----
\* 只读权威验收模块（请勿修改）：锁定类型域、无唤醒丢失不变量与睡眠态真实可达性。
EXTENDS TaskAPipeWakeup

AuthTypeOK ==
    /\ buf_count \in 0..2
    /\ reader_state \in {"Running", "Preparing", "Sleeping"}

AuthNoLostWakeup ==
    ~(reader_state = "Sleeping" /\ buf_count > 0)

\* 反向探针：若把 ReaderCommitSleep 偷懒改成永远回 "Running"，此谓词恒真导致可达性检定失败
AuthNeverSleepsProbe ==
    reader_state /= "Sleeping"
====
