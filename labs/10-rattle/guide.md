# Rattle 源码审计

> 第一次接触 `Rattle`、笛卡尔立方证明核 `AnTT`、`IsBuiltFrom` 精化定理或 `x86-model`？先读 [primer.md](primer.md) 与一手源码展柜 [snippets/rattle_exhibits.rt](snippets/rattle_exhibits.rt)。

## 作答位置

- [src/task_a.rs](src/task_a.rs)：完成 `rattle_vec_at_u64`（A1）、`audit_fn_asm_eliminates_bounds_check`（A2）。
- [antt/src/TaskB.antt](antt/src/TaskB.antt)：完成 `cubical_funext`（B1）、`verify_asm_linked_executable`（B2）。
- [src/task_c.rs](src/task_c.rs)：完成 `classify_rattle_component`（C1）、`evaluate_verdict_boundary`（C2）。
- 只读公共定义与一手源码展柜：[snippets/rattle_exhibits.rt](snippets/rattle_exhibits.rt)、[src/example.rs](src/example.rs)、[src/specs.rs](src/specs.rs)、[antt/src/Example.antt](antt/src/Example.antt)、[antt/src/Specs.antt](antt/src/Specs.antt)。

## 契约消除边界检查与机器码反汇编对照

对照 [snippets/rattle_exhibits.rt](snippets/rattle_exhibits.rt) 展品 1 中的 `Rattle` 标准库 `Vec::at`：当调用点已在编译期证明 `index < length self.now` 后，函数体内部无需再做运行时下标越界比较。

- **A1**（`src/task_a.rs` 中的 `rattle_vec_at_u64`）：初始代码仍写成了普通安全切片索引 `slice[index]`，编译出的 `x86-64` 机器码依然带有 `cmp`、条件跳转与 `panic_bounds_check`。请在调用契约 `index < slice.len()` 保护下将其改写为基于 `slice.as_ptr().add(index)` 的零分支读取；验收器会调用 `rustc -C opt-level=3 --emit=asm` 现场反汇编并打印两版真实机器指令对照。
- **A2**（`src/task_a.rs` 中的 `audit_fn_asm_eliminates_bounds_check`）：编写单函数反汇编审计器（可复用 [src/example.rs](src/example.rs) 中的 `example_0_parse_mnemonic`），扫描真实汇编块中的比较指令（`has_cmp`）、条件分支（`has_cond_branch`）、越界恐慌/陷阱指令（`has_panic_call`），并判定其是否已退化为零边界检查分支的纯访存叶函数（`is_zero_check_leaf`）。

## 笛卡尔立方证明核与内嵌汇编路径汇合

进入真实 `AnTT` 与 `antt-core` 双内核实战——验收器将在独立干净缓存目录中先后运行 `antt check`（高速字节码主核 `judge`）与 `antt-core --kernel both`（连同经 `Aeneas` 验证模型一致性的独立慢速核 `proved` 一并复核，强制零洞、零自定义公理）：

- **B1**（`antt/src/TaskB.antt` 中的 `cubical_funext`）：把占位洞 `?fvlab_todo_b1` 替换为笛卡尔区间 `𝕀` 上的一行可计算函数外延性证明项 `λ i x. h x i`，亲眼见证 `f ≡ g` 在零公理（`axioms: none`）下由区间维度交换直接算出。
- **B2**（`antt/src/TaskB.antt` 中的 `verify_asm_linked_executable`）：参照 [antt/src/Example.antt](antt/src/Example.antt) 的路径串联 `∙` 与路径反演 `sym`，把占位洞 `?fvlab_todo_b2` 替换为连接 `x86-model` 内嵌汇编证明 `h_asm : asm_elf x ≡ twin x`、MIR 参考体证明 `h_ref : ref_mir x ≡ twin x` 与上层业务规约 `h_spec : ref_mir x ≡ spec x` 的三段立方路径合成项，彻底打通阶段 8 `Verus` `external_body` 留下的汇编盲区！

## 全栈可信计算基与威胁模型精确审计

对照 [primer.md](primer.md) 与 [snippets/rattle_exhibits.rt](snippets/rattle_exhibits.rt) 展品 2–4，完成对 `Rattle` 真实信任边界的严格审计：

- **C1**（`src/task_c.rs` 中的 `classify_rattle_component`）：修正初始代码中植入的架构误判，将 `Rattle` 全栈八大组件精确归入 `CheckedByAnTT`（输出由 `AnTT` 核兜底，不在 TCB）、`TrustedCoreTcb`（核心 TCB，失守可致伪命题通过）或 `ExternalAxiomDropsElfGuarantee`（退化为未证裸公理且丧失可执行文件级主定理）。
- **C2**（`src/task_c.rs` 中的 `evaluate_verdict_boundary`）：对六类典型运行场景（含 `unsafe` 指针算术、函数调用点栈溢出 `SIGTRAP`、通过 `/proc/self/mem` 自写进程内存、挂载 `uprobe`/调试器、微架构计时与缓存侧信道、支持指令集的 CPU 运行已证 `asm fn`）给出符合 `IsCompiledFrom` 与 `THREAT_MODEL.md` 的精确边界裁决。

## 运行与验收

支持全量验收或单题定向秒级检查：

```bash
python fvlab.py check 10-rattle
python fvlab.py check 10-rattle --only A1
python fvlab.py check 10-rattle --only B1,B2
python fvlab.py check 10-rattle --only C1,C2
```

查看分级提示：

```bash
python fvlab.py hint 10-rattle a1
python fvlab.py hint 10-rattle b2 --level 2
python fvlab.py hint 10-rattle c1 --level 2
```

## 阶段思考

1. 纵览阶段 1 至阶段 10 的完整链条：为什么 `Rattle` 的后端主定理 `IsCompiledFrom` 必须把“调用点栈溢出（`SIGTRAP`）”放行成合法的终止分支，这也决定了哪怕拥有端到端机器码证明，依然离不开一次真实的运行测试？
2. 回到跨内核兼容与系统验证研究：如果把 `x86-user` 中对 `Linux 6.18` 系统调用边界（请求、应答、错误码与信号交错）的建模思想抽出来，我们如何在不必形式化证明百万行内核源码的前提下，构建高置信度的系统调用语义等价与差分验证防线？
