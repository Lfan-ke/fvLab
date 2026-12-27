# 依赖类型编译器

> 第一次接触 `Lean 4`、Curry-Howard 同构、依赖索引类型 `Vec α n` 或策略证明 `by`？先读 [primer.md](primer.md)。

## 作答位置

- [TaskA.lean](TaskA.lean)：完成 `vecGet`（A1）、`vecMap_id`（A2）。
- [TaskB.lean](TaskB.lean)：完成 `constFold`（B1）、`constFold_sound`（B2）。
- [TaskC.lean](TaskC.lean)：完成 `compile`（C1）、`compile_exec_append` 与 `compileOpt_sound`（C2）。
- 只读公共定义与参考示例：[Specs.lean](Specs.lean)、[Example.lean](Example.lean)。

## 依赖类型长度索引向量

在 [Specs.lean](Specs.lean) 中，向量类型 `Vec α n` 直接把长度自然数 `n : Nat` 编码进类型签名。配合有界下标 `Fin n`（值严格小于 `n` 的依赖自然数），可以在编译期彻底消灭运行时数组越界分支：

- **A1**（`TaskA.lean` 中的 `vecGet`）：实现全函数下标读取 `def vecGet : Vec α n → Fin n → α`。对空向量 `.nil` 用 `nomatch idx` 静态消去不可能分支；对 `.cons x xs` 按下标是 `⟨0, _⟩` 还是 `⟨k + 1, h⟩`（利用 `Nat.lt_of_succ_lt_succ h` 缩小上界证明）递归返回对应元素。
- **A2**（`TaskA.lean` 中的 `vecMap_id`）：对任意无界长度 `n` 的依赖向量 `v : Vec α n` 实施结构归纳（`induction v`），删掉 `sorry` 证死恒等映射定理 `vecMap (fun x => x) v = v`。

## 常量折叠优化器与求值语义保持

进入“编译器优化自身绝不改坏程序语义”的核心训练——[Specs.lean](Specs.lean) 定义了源算术表达式 `Expr`（含字面量、变量、加法、乘法）及求值金标 `eval env e`：

- **B1**（`TaskB.lean` 中的 `constFold`）：修复常量折叠优化器中被故意植入的**误编译缺陷**——初始代码在加法分支误把 `e + 0` 折叠成了 `.lit 0`（把乘零湮灭律错抄到了加法上，导致 `x + 0` 被错编为 `0`！），同时补齐乘法的单位元（`* 1`）与零元（`* 0`）折叠规则。
- **B2**（`TaskB.lean` 中的 `constFold_sound`）：删去 `sorry`，用结构归纳（`induction e` 搭配 `simp` / `split`）证明对任意变量环境 `env` 与任意语法树 `e`，恒有 `eval env (constFold e) = eval env e`。验收器在通过后还会自动对你的 `constFold` 注入误编译变异，核验类型检查器能否当场拒编！

## 栈机指令生成与端到端编译正确性

把优化后的语法树一路降级到栈式虚拟机指令流 `List Instr`，并证明指令流在目标机操作语义 `execProg` 下既永不触发栈下溢（`none`），也不破坏调用栈帧，且计算结果与源语言 `eval` 完全一致：

- **C1**（`TaskC.lean` 中的 `compile`）：修复后端指令生成器在 `.mul e1 e2` 分支误发了加法指令 `[.addTop]` 的代码生成缺陷，将其修正为正确的后缀栈机指令序列。
- **C2**（`TaskC.lean` 中的 `compile_exec_append` 与 `compileOpt_sound`）：删去两处 `sorry`，先对语法树归纳证通任意后续指令流 `rest` 与任意初始栈 `stk` 上的通用组合引理 `execProg env (compile e ++ rest) stk = execProg env rest (eval env e :: stk)`，再串联 `constFold_sound` 两行证毕优化编译器端到端正确性定理 `execProg env (compileOpt e) [] = some [eval env e]`！

## 运行与验收

支持全量验收或单题秒级定向类型检查（所有题目均强制零 `sorry`、零自定义 `axiom`）：

```bash
python fvlab.py check 09-lean
python fvlab.py check 09-lean --only A1
python fvlab.py check 09-lean --only B2
python fvlab.py check 09-lean --only C2
```

查看分级提示：

```bash
python fvlab.py hint 09-lean b2
python fvlab.py hint 09-lean c2 --level 2
```

## 阶段思考

1. 对比阶段 8 `Verus`（源码证明在传给 `rustc` + `LLVM` 前擦除）与本阶段的 `compileOpt_sound`：当优化器 `constFold` 或指令生成器 `compile` 写错哪怕一个字节的操作码时，`Lean 4` 是在运行测试时报错，还是在类型检查器编译定理时直接拒绝通过？
2. 本阶段的栈机只有 4 条玩具指令；如果要把这套“中间表示操作语义 + 依赖类型证明核 + 每一遍 O3 后端优化附带语义保持定理 + 真实 `x86-64` Linux 机器模型”放大成能编真实系统库（含手写 AVX-512 汇编 `zlib`）的工业级类 Rust 编译器，架构应该怎么搭？下一站——阶段 10 `Rattle` 终章揭晓。
