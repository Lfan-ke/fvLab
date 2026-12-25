# 第一关课前导读

本册是动手编辑 [task_a.py](task_a.py)、[task_b.py](task_b.py)、[task_c.py](task_c.py) 前的零基础导读（可先运行 [example.py](example.py) 看带逐行注释的玩具示例）。它依次补齐 `Z3` 与 `MoonBit` 契约前端的历史沿革、当下生态位置、核心心智模型、基础语法接口、无剧透完整小例子以及新手高频踩坑点，读完即可平滑切入实战。

## 历史沿革与当下生态

### 从布尔可满足到模理论求解

现代自动化验证并不是凭空冒出来的，它踩在四次关键演进之上：

- **布尔可满足性**：最早可追溯至二十世纪七十年代的 Cook-Levin 定理，证明了布尔可满足性问题是首个 NP 完全问题。此后 Davis-Putnam-Logemann-Loveland 算法（DPLL）奠定了回溯搜索骨架，九十年代末诞生的冲突驱动子句学习（CDCL）让求解器能处理百万级布尔变量。
- **模理论扩展**：系统代码里装的不只是布尔开关，还有定长机器字、加减乘除、内存数组与数据结构。单纯把 64 位乘法全部拆成比特门会严重失真且膨胀。SMT 把 CDCL 搜索内核与专用领域理论求解器（位向量、算术、数组、未解释函数）耦合在一起，这套通用架构称为 DPLL(T)。
- **统一交换标准**：随着不同求解器百花齐放，学界与工业界共同确立了 SMT-LIB 2 标准语言，让上层验证工具可以像切换数据库驱动一样切换底层求解器。
- **`Z3` 的诞生与现状**：2007 年微软研究院的 Leonardo de Moura 与 Nikolaj Bjørner 发布 `Z3`（[Z3Prover/z3](https://github.com/Z3Prover/z3)），最初作为研究与内部程序分析底座，2012 年以 MIT 许可全面开源。它凭极强的工程稳定性、丰富的理论支持与开箱即用的 Python 绑定成为事实上的默认底座；本仓 `labs/01-smt` 通过 `uv` 实际安装的是 `z3-solver 5.5.0.0`。

### 为什么主流系统验证工具都依赖求解器

日常写程序时，你是在**求解器之上**还是**直接写公式**？今天主流验证生态大多呈现两层分工：

- **同台竞争的三大主流求解器**：`Z3` 综合能力最均衡、生态最广；`CVC5` 在字符串、代数数据类型与量化理论及证据证书方面表现突出；`Bitwuzla` 专攻定长位向量与浮点理论，在硬件与低层二进制验证中速度极快。
- **站在 SMT 肩膀上的上层工具**：[Kani](https://github.com/model-checking/kani) 与 `CBMC` 把 Rust/C 源码展开为位向量公式再交底层求解器；[Verus](https://github.com/verus-lang/verus) 把 Rust 契约与幽灵状态编译为验证条件发给 `Z3`；[Apalache](https://github.com/apalache-mc/apalache) 把 `TLA+` 规约符号编码到 `Z3`；`UC-KLEE`、`Alive2` 等符号执行与编译优化校验工具同样把等价判定卸载给 SMT。

### 契约前端与中间语言由来

直接手写 Python `Z3` 公式适合理解原理与做原型差分，但遇到大型模块仍需要“把数学断言写进源码里”的契约语言。法国国家信息与自动化研究所（Inria）长期维护的 `Why3` 平台提出了中间验证语言 `WhyML`（`.mlw`），专门负责把源码契约翻译成验证条件（VC），再派发给 `Z3`、`CVC5` 或 `Alt-Ergo`。

[MoonBit](https://github.com/moonbitlang/moonbit) `v1.0-rc3` 的 `moon prove` 正是沿袭了这条工程路线：前端读取源码中的 `where` 契约，降级生成 `.mlw` 文件，再交给外部 SMT 求解器核验；而编译正式产物时契约被擦除。它让你在第一关就能亲眼看到“手写 Z3 公式”和“编译器自动生成的公式”其实是同一种东西。

## 核心心智模型

### 符号抽象语法树与真实执行

初学者最容易混淆的一件事，是以为 `x = BitVec("x", 64)` 后写下 `x + 1` 会立刻算出一个数字。实际上并不会。

- 普通 Python 变量存的是**具体值**，表达式当场算出结果。
- `Z3` 变量是**符号占位符**，你写的 `x + 1`、`ULE(x, 10)`、`And(a, b)` 只是在内存里拼装一棵**抽象语法树（AST）**，直到你把约束塞进 `Solver()` 并调用 `check()`，求解器才开始真正推演。

### 求解器约束栈与三种判定结果

`Solver` 对象内部维护一组按逻辑“且”关系叠加的断言约束，并支持 `push()` / `pop()` 临时入栈与回滚，便于复用公共前提连续检验多个命题。调用 `solver.check()` 只会返回三种结果：

- `sat`：存在至少一组满足当前全部约束的赋值。此时可调用 `solver.model()` 取出一组具体反例或见证解。
- `unsat`：在数学上**不存在**任何一组赋值同时满足当前全部约束。
- `unknown`：求解器触发超时、资源上限，或遇到了当前策略无法判定的量化/非线性难题，既不算通过也不算有反例。

### 找反例与反证等价对照

| 目标 | 你问求解器的问题 | 预期返回值 | 结果含义 |
| :--: | :--: | :--: | :--: |
| 找漏洞或反例 | 是否存在 `x` 触发错误条件 `Bad(x)` | `sat` | 找到精确触发值，可从 `model()` 读取 |
| 证全称性质 `P(x)` | 是否存在 `x` 让 `Not(P(x))` 成立 | `unsat` | 无反例存在，全部合法输入上 `P(x)` 恒真 |
| 证两实现等价 | 是否存在 `x` 让 `f(x) != g(x)` | `unsat` | 覆盖整个位向量定义域，两者输入输出完全一致 |

## Z3 基础语法与常用接口速查

### 排序类型与变量构造

在 `Z3` 里类型称为排序（Sort），不同排序之间不能随意混算：

| 构造函数 | 含义 | 典型用途 |
| :--: | :--: | :--: |
| `Bool("flag")` | 布尔符号变量 | 建模权限位、指针是否合法、条件开关 |
| `BoolVal(True)` | 布尔符号常量 | 明确构造符号层真或假 |
| `Int("n")` | 无限精度数学整数 | 抽象计数、无溢出算术建模 |
| `BitVec("x", 64)` | 64 位定长位向量 | 建模 `u64`/`i64` 地址、长度与错误码 |
| `BitVecVal(42, 64)` | 64 位定长常量 | 固定掩码、阈值与负错误码（如 `-22`） |
| `Array("mem", BitVecSort(64), BitVecSort(8))` | 函数式数组排序 | 建模抽象字节内存或表映射 |

### 逻辑组合与条件表达式

| 函数 | 含义 | 说明 |
| :--: | :--: | :--: |
| `And(p, q)` | 逻辑与 | 可传任意多个参数，等价于同时成立 |
| `Or(p, q)` | 逻辑或 | 至少一个条件成立 |
| `Not(p)` | 逻辑非 | 对布尔公式取反 |
| `Implies(p, q)` | 逻辑蕴含 | 若 `p` 成立则 `q` 必成立，等价于 `Or(Not(p), q)` |
| `Xor(p, q)` | 逻辑异或 | 两者布尔值不同 |
| `If(cond, a, b)` | 符号条件分支 | 按符号条件返回 `a` 或 `b`，两分支排序必须一致 |

### 位向量比较与位宽操作

`BitVec` 本身只是一串比特，没有“有符号”还是“无符号”的标签，语义完全取决于你调用的运算符：

| 操作 | 有符号写法 | 无符号写法 | 常见用途 |
| :--: | :--: | :--: | :--: |
| 小于 | `a < b` | `ULT(a, b)` | 无符号长度与地址上界检查 |
| 小于等于 | `a <= b` | `ULE(a, b)` | 区间闭合边界检查 |
| 大于 | `a > b` | `UGT(a, b)` | 溢出后真实和对比 |
| 大于等于 | `a >= b` | `UGE(a, b)` | 最小容量或对齐下界检查 |
| 右移 | `a >> k` | `LShR(a, k)` | 算术右移保留符号位，逻辑右移补零 |

位宽调整常用函数：

| 函数 | 含义 | 典型场景 |
| :--: | :--: | :--: |
| `ZeroExt(k, x)` | 高位补 `k` 个零 | 把 64 位无符号数扩到 65 位计算无溢出真实和 |
| `SignExt(k, x)` | 高位复制符号位 `k` 次 | 有符号窄整数扩宽 |
| `Extract(hi, lo, x)` | 截取闭区间比特 `[hi:lo]` | 拆分寄存器位域或字节 |
| `Concat(a, b)` | 高位接低位拼接 | 组合多字节字段 |

### 无剧透完整小例子

下面两个例子刻意使用无关的 8 位玩具领域（饱和加法与权限标志），你可以直接在 `labs/01-smt` 下用 `uv run python -c` 原样运行感受完整工作流。

示例一——寻找 `sat` 反例并安全取出 Python `int` 与 `bool`：

```python
from z3 import And, BitVec, BitVecVal, Bool, Not, Solver, UGT, ULE, ZeroExt, is_true, sat

# 8-bit unsigned toy: check when a + b wraps past 255 while write_en is disabled.
a = BitVec("a", 8)
b = BitVec("b", 8)
write_en = Bool("write_en")

solver = Solver()
solver.add(Not(write_en))
solver.add(ULE(a, BitVecVal(200, 8)))
solver.add(UGT(ZeroExt(1, a) + ZeroExt(1, b), 255))

assert solver.check() == sat
model = solver.model()
val_a = model[a].as_long()
val_b = model[b].as_long()
val_w = is_true(model.evaluate(write_en, model_completion=True))
print(f"counterexample: a={val_a}, b={val_b}, write_en={val_w}")
```

示例二——用 `unsat` 反证两个 8 位函数等价，并演示 `push()` / `pop()` 复用约束栈：

```python
from z3 import BitVec, BitVecVal, If, Solver, ULE, sat, unsat

def clamp_spec(x):
    return If(ULE(x, 100), x, BitVecVal(100, 8))

def clamp_impl(x):
    return If(x <= 100, x, BitVecVal(100, 8))  # BUG: signed <= treats 200 as -56

x = BitVec("x", 8)
s = Solver()

s.push()
s.add(clamp_spec(x) != clamp_impl(x))
assert s.check() == sat
print("signed bug caught at x =", s.model()[x].as_long())
s.pop()

def clamp_fixed(x):
    return If(ULE(x, 100), x, BitVecVal(100, 8))

s.push()
s.add(clamp_spec(x) != clamp_fixed(x))
assert s.check() == unsat
print("fixed version proven equivalent across all 256 byte values")
s.pop()
```

### 新手七个常见踩坑点

- **误用 Python `and`/`or`/`not`/`if`**：它们会立刻尝试把符号表达式转成真假值，直接报错或悄悄短路丢掉分支。公式内一律使用 `And`、`Or`、`Not`、`If`。
- **误用 `bool(...)` 强转符号布尔值**：在 `z3-solver 5.5.0.0` 里，对未求值的符号布尔表达式（如 `bool(Bool("x"))`）调用 `bool(...)` 会抛出 `Z3Exception: Symbolic expressions cannot be cast to concrete Boolean values`；即使从 `model[flag]` 取出，若变量未参与约束也可能为 `None`。安全且通用的写法一律是 `is_true(model.evaluate(flag, model_completion=True))`。
- **忘写 `model_completion=True`**：如果某个变量没有出现在决定可满足性的核心约束里，`model[v]` 可能返回 `None` 或未化简表达式；`model.evaluate(v, model_completion=True)` 会强制补全为具体值。
- **把 `BitVec` 当无符号却写了 `<`/`<=`/`>`/`>=`**：默认全部是有符号补码比较，`0xFFFFFFFFFFFFFFFF` 会被当成 `-1`，几乎必然造成隐蔽错误。无符号场景一律使用 `ULT`/`ULE`/`UGT`/`UGE`。
- **混用 `Int` 与 `BitVec`**：`Int` 不会按 $2^{64}$ 回绕，也无法直接与 `BitVec` 做 `==` 或相加；若要比较无限精度和与定长和，统一使用 `ZeroExt` 把两边扩到同一更宽位向量。
- **直接对 `BitVecRef` 做 `int()`**：必须先经过 `model[x].as_long()` 或 `model.evaluate(x, model_completion=True).as_long()` 转为 Python 整数。
- **忘记 `unsat` 才是证明通过**：检查 `a != b` 时，返回 `sat` 说明找到差异、`unsat` 才说明全部输入等价；如果返回 `unknown`，绝不能当成“没有反例”。

## MoonBit 原生契约基础速查

本关的 [mbt/guide.md](mbt/guide.md) 用本机 `MoonBit v1.0-rc3`（实测 `moon 0.1.20261218`）展示了同一问题的源码契约写法，只需掌握下面几个极简要素即可看懂。

### 清单配置与核心语法

- **`moon.mod`**：模块级清单（本机新版已移除 `moon.mod.json`），记录 `name` 与 `version`。
- **`moon.pkg`**：包级清单，通过 `options( "proof-enabled": true )` 开启证明前端。
- **基础类型与字面量**：`Bool`、`Int`（默认 32 位）、`UInt64`（无符号 64 位字面量带 `UL` 后缀，例如 `0UL`、`128UL`）。
- **导出定义**：`pub const` 定义公开常量，`pub fn` 定义公开函数；形参前缀 `_` 表示显式未使用。
- **黑盒测试**：`lib_test.mbt` 中使用 `@包名.函数名`（例如 `@smt.safe_bounds_check`）避免未限定调用告警。

### 契约写法与中间文件查看

MoonBit 在函数签名与函数体之间通过 `where` 块挂载形式化契约：

```moonbit
pub fn clamp_byte(x : UInt) -> UInt
where {
  proof_require: x <= 255U,
  proof_ensure: result => result <= 100U,
} {
  if x <= 100U {
    x
  } else {
    100U
  }
}
```

- `proof_require`：前置条件，由调用方负责满足。
- `proof_ensure`：后置条件，接收 `result` 并约束返回值性质。
- 查看 `Why3` 中间式：在 `labs/01-smt/mbt` 下执行 `moon check`、`moon test`，并通过 `$env:Z3PATH` 指向 `labs/01-smt/.venv/bin/z3.exe` 后运行 `moon prove -v`，即可在 `_build/verif/*.mlw` 亲眼读到编译器生成的 `requires` 与 `ensures`（Windows 原生调用内建 `Why3` 遇上游 `\\?` 路径缺陷详见 [mbt/guide.md](mbt/guide.md)）。

## 进入实战

读完本册后，继续阅读 [guide.md](guide.md) 了解三道实战任务与验收标准，并在需要时运行 `python fvlab.py hint 01-smt <任务名>` 获取分级提示。
