# fvLab

面向系统底层与操作系统研究者的渐进式形式化验证实验仓。本仓以 `MoonBit`（`v1.0-rc3` / `moon prove`）、`Rust`（`Kani` / `Verus`）与 `Rattle`（`rattle` / `AnTT` / `x86-model`）为主实践载体，辅以 `Z3`、`Quint`/`TLA+` 与 `Lean 4` 补齐理论底座，从零基础出发，逐关推进至能够源码级剖析端到端机器码证明并支撑系统安全与兼容验证论文研究。

## 阅读入口

- [第 0 讲：形式化验证全景总览与编译信任链](docs/intro.md) —— 为什么光推公式不跑测试就能确定正确、六大范式对照、从 `MoonBit` 引申的编译信任链比喻与核心概念字典
- [七阶实验地图与通关判据](docs/roadmap.md) —— 每关的学习目标、靶标对象、变异抓鬼验收标准及与底层系统研究的衔接点

## 实验进度

所有实验围绕统一的操作系统底层对象展开（整数回绕、`pipe` 环形缓冲、双锁死锁、契约擦除边界、依赖类型与 `Rattle` 机器码审计），后续关卡随通关节奏逐关解锁。

| 关卡目录 | 核心范式 | 主用语言与工具 | 靶标问题 | 状态 |
| :--: | :--: | :--: | :--: | :--: |
| [labs/01-smt](labs/01-smt/guide.md) | SMT 位向量与反证法 | Python `uv` / `z3-solver` | 整数回绕、区间暗桩与 `signalfd` 优先序 | 已开放 |
| `labs/02-bmc` | 有界模型检验 | Rust `Kani` / C `CBMC` | `pipe` 环形缓冲越界与回绕缺陷 | 待解锁 |
| `labs/03-model` | 并发状态机模型检验 | `Quint` / `TLA+` | 双线程唤醒丢失与 AB-BA 死锁 | 待解锁 |
| `labs/04-mbt` | 演绎契约与 `Why3` 拆解 | MoonBit `v1.0-rc3` `moon prove` | 契约证明、`.mlw` 中间式与后端擦除边界 | 待解锁 |
| `labs/05-verus` | 无界霍尔逻辑与 Ghost | Rust `Verus` | 二分查找与无界 `RingBuf` 证明 | 待解锁 |
| `labs/06-lean` | 依赖类型与定理证明 | `Lean 4` | `Vec α n`、归纳证明与迷你语义保持编译器 | 待解锁 |
| `labs/07-rattle` | 端到端机器码验证 | `anthropics/rattle` | `#[total]` 反汇编、`MIR`、`AnTT`、`x86-model` 与 `zlib` 审计 | 待解锁 |

## 打卡与双签提交规范

本仓使用两套独立提交身份区分脚手架与个人通关实验，均指向同一 GitHub 账户，并强制使用 `git commit -s -S` 签名留痕：

- 引导文档与关卡脚手架：`Haxxor Bunny <chengkelfan@qq.com>`
- 个人实验通关与思考记录：本仓已预设局部身份 `Leo Cheng <leo-cheng@vip.qq.com>`

通关单关后的标准打卡流程：

```bash
cd labs/01-smt
uv sync
uv run python verify.py
git add tasks.py
git commit -s -S -m "lab(smt): solve overflow, middle hole, and signalfd priority tasks."
git push
```

提交信息可附带简短 Markdown 正文，记录对 `guide.md` 思考题的个人判断，便于复盘与论文写作素材沉淀。
