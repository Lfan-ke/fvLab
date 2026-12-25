# fvLab

面向系统底层与操作系统研究者的渐进式形式化验证与高保证测试实验仓。本仓以 `MoonBit v1.0-rc3`（`moon prove`）、`Rust` 生态（`Proptest`、`Bolero`、`Miri`、`Kani`、`Loom`、`MadSim`、`Stateright`、`Verus`）与 `Rattle` 为主实践载体，辅以 `Z3`、`Elle`、`TLA+`/`Apalache`/`Quint` 与 `Lean 4`，按十个阶段从入门直推至端到端机器码证明源码审计。

## 阅读入口

- [第 0 讲：形式化验证全景总览与编译信任链](docs/intro.md) —— 为什么光推公式不跑测试就能确定正确、六大范式对照、从 `MoonBit` 引申的编译信任链比喻与核心概念字典
- [工具全景图：十二个核心工具五维剖析](docs/landscape.md) —— 逐一拆解 `Z3`、`TLA+`、`Apalache`、`Stateright`、`Verus`、`Kani`、`Loom`、`Miri`、`Bolero`、`Proptest`、`MadSim`、`Elle` 与五个伴生工具
- [十阶实验地图与通关判据](docs/roadmap.md) —— 每关的学习目标、靶标对象、变异抓鬼验收标准及对底层系统研究的直接反哺

## 伴学运行器

仓库根目录提供零第三方依赖的 Rustlings 风格命令行工具 `fvlab.py`，仅需 Python 3.11+ 标准库即可运行：

```bash
python fvlab.py list
python fvlab.py intro 01-smt
python fvlab.py primer 01-smt
python fvlab.py primer 01-smt --full
python fvlab.py task 01-smt
python fvlab.py hint 01-smt a1
python fvlab.py hint 01-smt a1 --level 2
python fvlab.py primer 02-pbt
python fvlab.py task 02-pbt
python fvlab.py check 02-pbt
```

## 实验进度

所有实验围绕统一的操作系统底层对象展开（整数回绕、`pipe` 环形缓冲、原子并发与锁序、异步故障注入、契约擦除边界、依赖类型与 `Rattle` 机器码审计），后续关卡随通关节奏逐关解锁。

| 关卡目录 | 主用工具 | 核心维度 | 状态 |
| :--: | :--: | :--: | :--: |
| [labs/01-smt](labs/01-smt/guide.md) | `Z3` + [MoonBit `v1.0-rc3` 引申](labs/01-smt/mbt/guide.md) | SMT 位向量反证与契约初探（[课前导读](labs/01-smt/primer.md)） | 已开放 |
| [labs/02-pbt](labs/02-pbt/guide.md) | `Proptest` + `Bolero` + `Miri` | 随机性质、统一 harness 与 UB 解释（[课前导读](labs/02-pbt/primer.md)） | 已开放 |
| `labs/03-bmc` | `Kani` + `CBMC` | 位精确有界模型检验 | 待解锁 |
| `labs/04-conc` | `Loom` + `Elle` | 原子内存序交错与黑盒历史检测 | 待解锁 |
| `labs/05-dst` | `MadSim` | 确定性离散事件仿真与故障注入 | 待解锁 |
| `labs/06-model` | `TLA+` + `Apalache` + `Quint` + `Stateright` | 抽象协议与 Rust 状态机模型检验 | 待解锁 |
| `labs/07-mbt` | `MoonBit v1.0-rc3` `moon prove` | `Why3` `.mlw` 拆解与证明擦除边界 | 待解锁 |
| `labs/08-verus` | `Verus` | 无界霍尔逻辑与 Ghost 状态 | 待解锁 |
| `labs/09-lean` | `Lean 4` | 依赖类型与迷你语义保持编译器 | 待解锁 |
| `labs/10-rattle` | `anthropics/rattle` | `MIR`、`AnTT`、O3 后端与 `zlib` 四连审计 | 待解锁 |

## 单关标准学习流与双签规范

本机可直接用 VS Code 打开本仓边读导读边写题：

```powershell
code "c:\Users\heke\AllProjects\RustProjects\KernTest\fvLab"
```

每一关固定按“零空降”五步推进，避免上来直接写题：

1. 读该关的 `primer.md`（工具由来、历史沿革、现状定位、核心心智模型、基础语法速查与无剧透小例子）。
2. 读该关的 `guide.md` 明确任务与验收判据。
3. 先看该关的只读带注释示例（如 `example.py`），再按主题依次打开短小的作答文件（如 `task_a.py`、`task_b.py`、`task_c.py`），卡壳时依次看 `hint --level 1` 与 `--level 2`。
4. 运行 `python fvlab.py check <lab>` 验证全部检查通过。
5. 以仓库局部预设身份 `Leo Cheng <leo-cheng@vip.qq.com>` 执行 `git commit -s -S` 并推送；若做完后忘记提交，可让伴学助手在核验通过后按同一身份代为补签提交并推送。

本仓使用两套独立提交身份区分脚手架与个人通关实验，均指向同一 GitHub 账户，并强制使用 `git commit -s -S` 签名留痕：

- 引导文档与关卡脚手架：`Haxxor Bunny <chengkelfan@qq.com>`
- 个人实验通关与思考记录：本仓已预设局部身份 `Leo Cheng <leo-cheng@vip.qq.com>`

通关第一关后的标准打卡流程：

```bash
cd labs/01-smt
uv sync
uv run python verify.py
cd ../..
python fvlab.py check 01-smt
git add labs/01-smt/task_a.py labs/01-smt/task_b.py labs/01-smt/task_c.py
git commit -s -S -m "lab(smt): solve overflow, middle hole, and signalfd priority tasks."
git push
```

提交信息可附带简短 Markdown 正文，记录对 `guide.md` 思考题的个人判断，便于复盘与论文写作素材沉淀。
