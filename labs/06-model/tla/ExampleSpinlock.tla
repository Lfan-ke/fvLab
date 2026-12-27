---- MODULE ExampleSpinlock ----
\* 只读参考示例：双线程自旋锁 TLA+ 规约（附带 Apalache Snowcat `@type:` 类型注解）。
\* 同一份文件可同时交由 TLC（显式状态枚举）与 Apalache（转 Z3 符号模型检验）验证！
EXTENDS Integers

Threads == {1, 2}

VARIABLES
    \* @type: Int;
    owner,
    \* @type: Int -> Str;
    pc

\* 初始状态：锁空闲（owner = 0），两个线程均处于 "Idle"
Init ==
    /\ owner = 0
    /\ pc = [t \in Threads |-> "Idle"]

\* 线程 t 从 Idle 发起加锁请求进入 Want
Request(t) ==
    /\ pc[t] = "Idle"
    /\ pc' = [pc EXCEPT ![t] = "Want"]
    /\ UNCHANGED owner

\* 当锁空闲（owner = 0）时，处于 Want 的线程 t 原子抢锁进入临界区 Crit
Acquire(t) ==
    /\ pc[t] = "Want"
    /\ owner = 0
    /\ owner' = t
    /\ pc' = [pc EXCEPT ![t] = "Crit"]

\* 线程 t 退出临界区并释放锁
Release(t) ==
    /\ pc[t] = "Crit"
    /\ owner' = 0
    /\ pc' = [pc EXCEPT ![t] = "Idle"]

Next ==
    \E t \in Threads :
        \/ Request(t)
        \/ Acquire(t)
        \/ Release(t)

\* 安全性不变量：两个线程绝不会同时处于临界区
MutualExclusion ==
    ~(pc[1] = "Crit" /\ pc[2] = "Crit")
====
