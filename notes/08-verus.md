# 无界演绎验证与契约合成专题笔记

本篇沉淀阶段 8 学习过程中的四条核心脉络：`Kani` 有界展开与 `Verus` 无界归纳的本质分水岭、`Verus` 从 Rust 语句与契约一路降级到 `Z3` 的五级中间表示流水线、环形缓冲幽灵视图与帧条件的模块化契约合成原理，以及内嵌汇编外部信任桩的可信计算基边界。

## 有界展开枚举与无界归纳证明

### 两种验证范式的核心分歧

`Kani` 与 `Verus` 虽然都吃 Rust 源码并最终落到底层求解器，但处理循环与动态容量的方式完全正交：

| 对比维度 | `Kani` 有界模型检验 | `Verus` 无界演绎验证 |
| :--: | :--: | :--: |
| 循环处理 | `#[kani::unwind(k)]` 复制循环体 $k$ 次摊成无环直线代码 | 不展开循环，靠 `invariant` 一刀切成三条固定长度公式 |
| 容量规模 | 必须钉死具体常数（如 `PIPE_CAP = 4`、`[u64; 4]`） | 任意无界符号整数 `cap` 或 `v@.len()` |
| 操作步数 | 仅覆盖最多 $k$ 步内的执行树 | 单步契约经模块化组合覆盖任意步数 |
| 底层编码 | 静态单赋值（SSA）转定长位向量 SAT 公式 | 一阶逻辑与机器整数算术编码至 `AIR` / `SMT-LIB` 交 `Z3` |
| 覆盖边界 | 展开上界 $k$ 内完备，$k$ 步之外一概不知 | `Z3` 对三条归纳公式判 `unsat` 即一次证穿全部 $n \ge 0$ |
| 典型失败 | 步数超界触发 `unwinding assertion` 展开不足报错 | 不变量过弱导致单步保持或出口蕴含证败并吐出符号反例态 |
| 推理本质 | **枚举**：把有限深度的执行路径全部摊开逐条查 | **归纳**：用不变量把无穷步压缩进三条有限公式 |

### 无界累加循环的三段归纳切法

以计算 $1 + 2 + \dots + n = n(n+1)/2$ 的 `while` 循环为例，`Verus` 完全不复制循环体，而是直接利用 `invariant` 与 `decreases` 切出入口、单步、出口与终止性四项证明义务：

```rust
// 【入口成立 Init — 进入循环前待证】
// 初值 i = 0, acc = 0，结合函数前提 n >= 0：
// 1. 0 <= 0 <= n 成立；
// 2. 0 == 0 * (0 + 1) / 2 成立。
while i < n  // 循环守卫：继续迭代时已知 i < n；正常退出时已知 !(i < n) 即 i >= n
    invariant  // 循环归纳不变量块：把任意 n 次迭代压缩为入口、单步、出口三条固定公式
        0 <= i <= n,  // 下标界：单步靠 i < n 推 i + 1 <= n；出口靠 i >= n 合出 i == n
        acc == i * (i + 1) / 2,  // 累加关系：单步靠代数恒等式保持；出口代入 i == n 直接得证后置条件
    decreases n - i,  // 良基递减量：每轮 i 加 1 使 n - i 严格减小且非负，证死循环必然停机
{
    // 【单步保持 Preservation — 假设当前符号状态满足 invariant && i < n】
    i = i + 1;      // exec 域机器字加法（Verus 自动插入防溢出断言），符号状态更新为 i' = i + 1
    acc = acc + i;  // 更新后 acc' = i(i+1)/2 + (i + 1) = (i+1)(i+2)/2 = i'(i'+1)/2，不变量保持！
}
// 【出口充分 Exit — 完全不准回头看循环体代码】
// 仅凭 invariant (0 <= i <= n && acc == i(i+1)/2) 与退出条件 !(i < n) (即 i >= n)：
// 先合出 i == n，再代入得 acc == n * (n + 1) / 2，对宇宙间任意符号 n 一次得证！
```

### 二分查找中的全称量词与条件结论角色表

在 [task_a.rs](../labs/08-verus/src/task_a.rs) 的 `binary_search_u64` 中，两条全称量词不变量刻画了**已被排除在当前搜索窗口 `[lo, hi)` 之外的元素与 `key` 的严格大小关系**：

- **左半已排除区** `forall|k: int| 0 <= k < lo ==> v@[k] < key`：左游标 `lo` 左侧所有元素均已确认严格小于 `key`。当 `v[mid] < key` 执行 `lo = mid + 1` 时，配合 `is_sorted_u64(v@)` 的成对有序量词 `forall|i: int, j: int| 0 <= i < j < s.len() ==> s[i] <= s[j]`，`Z3` 直接实例化 `(i = k, j = mid)` 一步推出所有 $k \le \text{mid}$ 均满足 `v@[k] <= v@[mid] < key`（若写成相邻项 `s[i] <= s[i + 1]` 则缺乏一步跨距传递性）。
- **右半已排除区** `forall|k: int| hi <= k < v@.len() ==> key < v@[k]`：右游标 `hi` 右侧（含 `hi`）所有元素均严格大于 `key`。当循环以 `lo == hi` 正常退出至 `None` 时，任意下标 $k$ 要么满足 $k < \text{lo}$ 要么满足 $k \ge \text{hi}$，两路均排除 `v@[k] == key`，无需回看循环体即证完 `None` 分支。

同一段代码中的各个语法块在不同验证阶段扮演的“已知条件 vs 待证结论”角色如下：

| 语法块 | 所处验证切片 | 扮演角色 | 说明 |
| :--: | :--: | :--: | :--: |
| `requires is_sorted_u64(v@)` | 验证 `binary_search_u64` 入口 | **已知条件** | 调用方负责证明，函数体内直接作公理使用 |
| `ensures match res { ... }` | 函数所有 `return` 路径与出口 | **待证结论** | 实现方必须兑现的最终承诺 |
| `invariant` 四条命题 | 循环入口（Init） | **待证结论** | 必须由 `requires` 与 `lo = 0, hi = v.len()` 推出 |
| `invariant` 四条命题 | 循环单步（Preservation） | **先作条件，更新后作结论** | 注意函数 `requires` 不会自动带进循环体，须显式写入 `invariant` |
| `invariant` 四条命题 | 循环出口（Exit） | **已知条件** | 仅靠 `invariant && !(lo < hi)` 推出函数 `ensures` |
| `decreases hi - lo` | 循环单步迭代 | **终止性待证结论** | 每轮迭代必须保持非负并严格递减 |
| `lo + (hi - lo) / 2` 与 `v[mid]` | 循环体 `exec` 语句 | **隐含待证结论** | `Verus` 自动插入防算术溢出与切片下标越界验证条件 |

## 五级中间表示降级流水线

`Verus` 并不是只把契约翻译成公式，而是**将函数体内的每一条 Rust 执行语句（绑定、算术、分支、循环）连同契约一起逐级降级**，最终汇入同一份 `SMT-LIB` 查询交给 `Z3`（可通过 `verus --log vir --log air --log smt` 实地导出各层文件）。

以最简函数 `add_one` 为例走通完整五级降级：

```rust
use vstd::prelude::*;

verus! {
pub fn add_one(x: u64) -> (res: u64)
    requires x < u64::MAX,
    ensures res == x + 1,
{
    x + 1
}
}
```

### 第一级高层中间表示

`rustc` 完成词法解析与 `verus!` 宏展开后生成 Rust `HIR`，此时 `requires` 与 `ensures` 作为验证器内部属性挂载在函数节点上，表达式仍保留完整 Rust 嵌套语句结构：

```rust
fn add_one(x: u64) -> u64
    #[verifier::requires(x < u64::MAX)]
    #[verifier::ensures(res => res == x + 1)]
{
    x + 1
}
```

### 第二级验证抽象语法树

`rust_verify` 前端将受支持的 Rust `HIR` 子集降级为 `VIR-AST`（Verification IR AST）。由于 Rust 借用检查器已保证独占可变引用的无别名性质，`Box`、`Rc` 及常规借用生命周期在此层被剥离为纯粹的数学值类型与模式标签（`spec` / `proof` / `exec`）。

### 第三级语句导向语法树

`VIR-AST` 降级为 `VIR-SST`（Statement-oriented Syntax Tree）：将嵌套在表达式内部的控制流与副作用全部扁平化拎出，使所有表达式变为无副作用的纯项；同时在此层**为每一条 `exec` 机器整数运算自动织入防溢出断言**，并把契约映射为入口 `assume` 与出口 `assert`：

```text
fn add_one(x: u64) -> u64 {
    assume(x < u64::MAX);          // 来自 requires（作为已知前提注入）
    assert(x + 1 <= u64::MAX);     // 来自 exec 语句 x + 1 的自动防溢出待证断言！
    let res: u64 = x + 1;          // 来自 Rust 函数体语句本身的纯值绑定！
    assert(res == x + 1);          // 来自 ensures（作为返回前待证断言）
    return res;
}
```

### 第四级断言中间表示

`VIR-SST` 继续降级为贴近求解器的极简指令集 `AIR`（Assertion IR），整门语言只剩 `assume`、`assert`、`assign`、`havoc` 四种原语与一阶逻辑类型：

```text
assume (< x 18446744073709551615);
assert (<= (+ x 1) 18446744073709551615);
assign res (+ x 1);
assert (= res (+ x 1));
```

可以看到：**Rust 函数体里的 `x + 1` 在 `AIR` 中变成了 `assign res (+ x 1)`**——正因为业务语句本身也进了逻辑上下文，如果你把函数体错写成 `x + 2`，`AIR` 就会生成 `assign res (+ x 2)`，随后的 `assert (= res (+ x 1))` 立即撞出反例！

### 第五级求解器反证查询

`air` 后端对每条 `assert` 生成一条取反可满足性查询发给 `Z3`：

```smt2
; 验证条件 1：exec 加法不溢出
(declare-const x Int)
(assert (and (<= 0 x) (<= x 18446744073709551615)))
(assert (< x 18446744073709551615))                ; requires 前提
(assert (not (<= (+ x 1) 18446744073709551615)))   ; 取反待证溢出断言
(check-sat) ; -> unsat（全定义域无溢出）

; 验证条件 2：后置条件成立
(declare-const res Int)
(assert (= res (+ x 1)))                           ; 函数体 Rust 语句转译结果
(assert (not (= res (+ x 1))))                     ; 取反 ensures 待证结论
(check-sat) ; -> unsat（后置条件恒成立）
```

一旦删去 `requires x < u64::MAX`，第一条查询立刻返回 `sat` 并给出精确反例 `x = 18446744073709551615`，`Verus` 据此报出 `error: possible arithmetic underflow/overflow`。

## 幽灵视图与帧条件的模块化契约合成

### 为什么验证调用方时绝不展开被调函数体

这里最容易产生一个直觉疑问：既然验证 `add_one` 时把 `add_one` 的函数体翻译进了 `AIR`，为什么在 [specs.rs](../labs/08-verus/src/specs.rs) 里验证调用方 `verify_b2_ring_pop_and_frame` 时，`Verus` 却不把 `ring_pop` 的函数体展开进去看一眼它没改 `quota_tag`？

核心原因是**模块化契约合成（Contract Composition）**而非递归内联展开：

| 当前验证目标 | `ring_pop` 的 `requires` 角色 | `ring_pop` 的 `ensures` 角色 | 是否展开 `ring_pop` 函数体 |
| :--: | :--: | :--: | :--: |
| 验证 `ring_pop` 自身 | 已知假设（入口 `assume`） | 待证义务（出口 `assert`） | **展开** `ring_pop` 自身语句以证其兑现承诺 |
| 验证调用了 `ring_pop` 的上层函数 | 调用点待证义务（`assert`） | **调用点之后唯一的已知前提（`assume`）** | **绝不展开**（直接把 `ring_pop` 的状态 `havoc` 后仅灌入其 `ensures`） |

对应霍尔逻辑顺序合成律：若 $\{P_1\}\; C_1 \;\{Q_1\}$ 且 $\{P_2\}\; C_2 \;\{Q_2\}$，当 $Q_1 \implies P_2$ 时无需重拆 $C_1, C_2$ 即可合成为 $\{P_1\}\; C_1; C_2 \;\{Q_2\}$。如果每次调用都递归内联展开所有下游函数体，十万行内核的 `Z3` 公式会指数级爆炸，且底层改一行内部优化就会导致全系统重证失败。

因此得出一条铁律：**被调函数的 `ensures` 是它向调用方输送前提的唯一管道；漏写一条 `ensures`（比如函数体没碰 `quota_tag` 却漏写帧条件 `final(ring).quota_tag == old(ring).quota_tag`），在被别人调用时就等于给调用方漏写了前提**，`Verus` 会对未声明字段执行 `havoc`（视作可能被篡改为任意值），直接引发“单测全绿、集成失忆炸裂”。

### 环形缓冲五大机制与逐行三层精注

`KernelRing` 通过 `View::view` 语法糖 `ring@`（对标运行时的 `Vec::as_slice()`，但 `ring@` 纯属证明域幽灵投影、编译期彻底擦除），把物理折返的 `buf`、`head`、`len`、`cap` 映射为线性数学序列 `Seq<u8>`，使 `ring_push` 与 `ring_pop` 在契约层直接退化为标准 `Vec::push` 与 `VecDeque::pop_front`：

```rust
// ============================================================================
// B1：ring_push —— 物理折返入队在幽灵视图层精化为 Seq::push
// ============================================================================
pub fn ring_push(ring: &mut KernelRing, byte: u8) -> (ok: bool)
    // requires：调用方必须先证进门快照满足良构不变量（0 < cap, head < cap, len <= cap, buf@.len() == cap）
    requires
        old(ring).well_formed(),
    // ensures：实现方兑现给调用方的五条唯一前提（新版 Verus 强制用 old/final 区分 &mut 前后态）
    ensures
        final(ring).well_formed(),                       // 结构良构保持：改完 buf/len 后仍是合法环形缓冲
        final(ring).cap == old(ring).cap,                // 显式帧条件 1：锁死容量未变，防调用方对 cap 失忆
        final(ring).quota_tag == old(ring).quota_tag,    // 显式帧条件 2：锁死正交配额标签未变，防跨字段静默污染
        old(ring)@.len() < old(ring).cap ==> (ok && final(ring)@ =~= old(ring)@.push(byte)), // 未满：返回 true 且幽灵队列尾部追加 byte
        old(ring)@.len() == old(ring).cap ==> (!ok && final(ring)@ =~= old(ring)@),          // 已满：返回 false 且幽灵队列原封不动
{
    // 第 1 步：满队短路（此时未修改任何字段，final 与 old 完全一致，5 条 ensures 自动成立）
    if ring.len == ring.cap {
        return false;
    }

    // 第 2 步：无溢出跨尾折返计算（避免直接算 head + len 在大 cap 下触发 usize 算术溢出或越界）
    let rem = ring.cap - ring.head;  // 队头距物理数组末尾的剩余格数；由 head < cap 知 rem > 0 且减法不下溢
    let slot = if ring.len < rem {
        ring.head + ring.len         // 未跨末尾：len < cap - head 保证 head + len < cap，既不溢出也不越界
    } else {
        ring.len - rem               // 跨过末尾：折返至头部 len - (cap - head)，满足 0 <= slot < head < cap
    };

    // 第 3 步：物理槽位更新与有效长度递增
    ring.buf.set(slot, byte);        // Verus 标准 Vec 下标写入原语，由 0 <= slot < cap == buf@.len() 证出零越界
    ring.len = ring.len + 1;         // 由进入分支时 len < cap <= usize::MAX 证出 usize 加一零溢出

    // 第 4 步：幽灵证明块（编译期擦除）——用 =~= 外延相等触发 Z3 展开 view 定义逐下标核对新旧序列
    proof {
        assert(ring@ =~= old(ring)@.push(byte));
    }
    true
}

// ============================================================================
// B2：ring_pop —— 物理队头推进在幽灵视图层精化为 Seq::subrange(1, len)
// ============================================================================
pub fn ring_pop(ring: &mut KernelRing) -> (res: Option<u8>)
    requires
        old(ring).well_formed(),
    ensures
        final(ring).well_formed(),                       // 结构良构保持：新 head 仍在 [0, cap) 且新 len 仍在 [0, cap]
        final(ring).cap == old(ring).cap,                // 显式帧条件 1：容量守恒
        final(ring).quota_tag == old(ring).quota_tag,    // 显式帧条件 2：配额标签守恒（漏写此行会导致调用方集成验证直接失忆报错）
        old(ring)@.len() == 0 ==> (res.is_none() && final(ring)@ =~= old(ring)@), // 空队：返回 None 且队列不变
        old(ring)@.len() > 0 ==> (
            res == Some(old(ring)@[0])                                            // 非空：返回旧队列第 0 号队头元素
            && final(ring)@ =~= old(ring)@.subrange(1, old(ring)@.len() as int)   // 且新抽象队列外延等于旧队列切掉首元素后的 [1, len)
        ),
{
    // 第 1 步：空队短路
    if ring.len == 0 {
        return None;
    }

    // 第 2 步：读取当前物理队头（对应 old(ring)@[0]）
    let out = ring.buf[ring.head];   // 由 head < cap == buf@.len() 保证读取不越界

    // 第 3 步：物理队头前进一格，触底折返归零
    ring.head = if ring.head + 1 == ring.cap {
        0
    } else {
        ring.head + 1                // 由 head < cap <= usize::MAX 保证 head + 1 不溢出
    };
    ring.len = ring.len - 1;         // 由进入分支时 len > 0 保证减一不下溢

    // 第 4 步：触发外延相等——让 Z3 按“新序列第 i 项 == 旧序列第 i + 1 项”核验折返平移等价性
    proof {
        assert(ring@ =~= old(ring)@.subrange(1, old(ring)@.len() as int));
    }
    Some(out)
}
```

## 帧条件边界与内嵌汇编信任边界的统一视角

把任务 B 与任务 C 串联起来看，两者刻画的是模块化形式化验证中**两道不同位置的契约边界**：

- **已验证代码之间的契约边界（任务 B 帧条件）**：`ring_push`、`ring_pop` 与调用方全部都在 `Verus` + `Z3` 的严格数学监管之下。这里的风险不是“说谎”（说谎会被 `Z3` 当场拒签），而是**“说漏了”**——只要 `ensures` 漏写帧条件，调用方就会在契约合成处丢失状态前提。
- **已验证代码与未验证底层之间的信任边界（任务 C `#[verifier::external_body]`）**：由于 `Verus` 的 `VIR` 没有 `x86_64` 机器指令集语义，裸写 `core::arch::asm!` 会直接报 `Verus does not currently support inline-asm expressions`。打上 `#[verifier::external_body]` 后，`Verus` 彻底放弃检查该函数体、无条件采信头顶的 `ensures`。这里的风险从“说漏了”升级为**“契约与汇编实现脱节撒谎”**——哪怕内部汇编错写成 2KB 掩码 `-2048`，只要头顶 `ensures` 写了 4KB 对齐，`Verus` 静态证明依然全绿放行，只能靠原生编译运行或更底层的机器语义模型拦截。

这也直接引出了最后两个阶段的攻关目标：阶段 9 用 `Lean 4` 依赖类型亲手证明“编译器优化变换本身绝不篡改程序求值语义”，阶段 10 深入 `Rattle` 审计如何用 `AnTT` 证明核与 `x86-model` 把编译器 O3 后端和手写 `asm fn` 一并纳入端到端机器码证明。
