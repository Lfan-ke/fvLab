# 契约与中间式

> 第一次接触 `MoonBit` `where` 契约、`.mbtp` 规约文件或 `Why3` `.mlw` 验证条件？先读 [primer.md](primer.md)。

## 作答位置

- [specs.mbtp](specs.mbtp)：完成 `valid_ring_window`（A1）。
- [task_a.mbt](task_a.mbt)：完成 `ring_read_at`（A2）。
- [task_b.mbt](task_b.mbt)：完成 `sum_page_strides`（B1）、`count_zero_slots`（B2）。
- [task_c.mbt](task_c.mbt)：完成 `midpoint_tcb_gap`（C1）、`region_within_limit`（C2）。
- 只读参考与测试：[example.mbtp](example.mbtp)、[example.mbt](example.mbt)、[lib_test.mbt](lib_test.mbt)。

## 环形缓冲逻辑谓词与无界槽位契约

在阶段 3 中，受限于有界模型检验的展开机制，我们只能把环形缓冲区容量固定为 `PIPE_CAP = 4`。进入演绎验证后，`buf : FixedArray[Int]` 的长度 `buf.length()` 是**任意无界正整数** `cap`，证明一旦通过，无论线上缓冲区是 4 字节还是 4MB 都同时成立：

- **A1**（`specs.mbtp` 中的 `valid_ring_window`）：补全环形缓冲窗口合法性逻辑谓词，要求容量 `cap > 0`、队头 `0 <= head && head < cap`、有效长度 `0 <= len && len <= cap`。
- **A2**（`task_a.mbt` 中的 `ring_read_at`）：修复按逻辑偏移 `idx` 读取槽位时未跨尾折返的越界缺陷（用 `rem = cap - head` 区分 `idx < rem` 与折返分支），使 `Why3` 同时证通 `FixedArray.get_checked` 的 `[@expl:index in array bounds]` 验证条件与 `ring_phys_slot` 后置契约。

## 无界循环不变量归纳证明

证明器面对未知次数 `n` 的循环绝不会逐步展开，而是靠你提供的 `proof_invariant` 做数学归纳：

- **B1**（`task_b.mbt` 中的 `sum_page_strides`）：补全 `for` 循环的 `proof_invariant`，绑定循环变量范围 `0 <= i && i <= n` 与累加器等式 `acc == tri_pages(i)`，使 `Z3` 无需展开循环即可对全部 `n >= 0` 证出返回值恒等于 `n * (n + 1) / 2`。
- **B2**（`task_b.mbt` 中的 `count_zero_slots`）：补全遍历任意长度 `FixedArray[Int]` 前 `limit` 项统计零值的循环不变量（同时约束 `0 <= i && i <= limit` 与 `0 <= zeros && zeros <= i`），一次证通循环体内 `buf[i]` 永不越界且返回值满足 `0 <= res && res <= limit`。

## 证明擦除与机器整数信任边界

本组实验带你亲手验证《全景总览》中的核心命题——**源码证明在编译期被擦除后，模型假设与目标机器字语义之间的微小落差会如何击穿看似“100% 已验证”的系统**：

- **C1**（`task_c.mbt` 中的 `midpoint_tcb_gap`）：初始代码 `(lo + hi) / 2` 在默认无界数学整数前奏（`prelude_proof`）下**能全绿通过证明**！但擦除契约编译成 32 位有符号 `Int` 后，输入 `lo = 1073741824, hi = 1610612736` 会直接加法回绕算出负中点 `-805306368`。请将其改写为零溢出的 `lo + (hi - lo) / 2`，同时通过 32 位机器整数前奏（`prelude_proof_machine_int`）证明与黑盒单测。
- **C2**（`task_c.mbt` 中的 `region_within_limit`）：初始代码 `offset + length <= limit` 同样在默认数学整数前奏下“假绿”，但在 32 位机器整数下因 `0x5000_0000 + 0x5000_0000` 回绕成负数而错误放行越界区间。请利用 `0 <= limit` 且 `0 <= length` 时 `limit - length` 在 32 位有符号补码下永不溢出的性质，改写为零溢出的安全判定式。

## 运行与验收

在仓库根目录执行整体验收或单题定向验收（跨平台原生驱动 `moon check`、`moon test` 与 `Why3` + `Z3` 双前奏验证，并输出生成的 `.mlw` 关键片段）：

```bash
python fvlab.py check 07-mbt
python fvlab.py check 07-mbt --only A1
python fvlab.py check 07-mbt --only C1
```

若卡在某道子题的不变量或机器整数溢出条件上，可按需查看分级提示：

```bash
python fvlab.py hint 07-mbt b1
python fvlab.py hint 07-mbt c1 --level 2
```

## 阶段思考

1. 观察验收日志中打印出的 `.mlw` 中间式：`specs.mbtp` 里的 `predicate` 与 `task_b.mbt` 里的 `proof_invariant` 分别变成了 `WhyML` 中的什么结构？为什么 `moonc build` 生成的目标代码里彻底找不到它们的踪迹？
2. 即使像任务 C 这样切到了严格的 `prelude_proof_machine_int` 机器整数前奏，从 `.mbt` 源码最终变成 CPU 执行的机器指令，我们仍然无条件信任了哪些未经过形式化证明的软件组件？这正是阶段 8 `Verus`、阶段 9 `Lean 4` 与阶段 10 `Rattle` 将继续追问的主线。
