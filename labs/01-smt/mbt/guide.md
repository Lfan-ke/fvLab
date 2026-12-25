# MoonBit 原生契约引申实验

本目录用本机已安装的 `MoonBit v1.0-rc3`（实测 `moon 0.1.20261218`）复现第一关的两个核心模型——无溢出无符号边界检查与 `signalfd` 写错误优先序，让你在入门阶段就直观感受“把公式直接写进源码契约”与手写 Python `Z3` 的差异。

## 配置文件说明

实测在 `moon 0.1.20261218` 上已移除 `moon.mod.json` 支持，必须使用新版清单格式：

- [moon.mod](moon.mod)：模块元信息（`name = "fvlab/smt"`、`version = "0.1.0"`）。
- [moon.pkg](moon.pkg)：通过 `options( "proof-enabled": true )` 开启契约证明前端。
- [lib.mbt](lib.mbt)：带 `where { proof_require, proof_ensure }` 契约的函数实现。
- [lib_test.mbt](lib_test.mbt)：使用 `@smt.` 限定名调用的黑盒测试。

## 本机实测运行命令

```powershell
cd labs/01-smt/mbt
moon check
moon test
```

若想亲眼查看 `moon prove` 生成的 `Why3` 中间文件 `.mlw`，可直接复用 `labs/01-smt/.venv` 里由 `z3-solver` 附带的 `z3.exe`：

```powershell
$env:Z3PATH = "C:\Users\heke\AllProjects\RustProjects\KernTest\fvLab\labs\01-smt\.venv\bin\z3.exe"
moon prove -v
Get-Content _build/verif/*.mlw
```

## 本机 Windows 实测限制说明

在 `moon 0.1.20261218` 的 Windows 原生环境下，实测观测到以下真实行为：

- 不设 `Z3PATH` 时，`moon prove` 报错提示在 `PATH` 中找不到 `alt-ergo`、`cvc5` 或 `z3`。
- 指向 `.venv\bin\z3.exe`（`Z3 5.5.0`）后，`moon prove` 成功完成语法检查并生成 `_build/verif/*.mlw`（含完整 `requires` / `ensures` 与 `moonbit_builtin_prelude.UInt64` 调用），但随后在调用内建 `Why3` 创建临时目录时触发上游路径缺陷：

```text
anomaly: Unix.Unix_error(Unix.EINVAL, "mkdir", "\\\\?")
```

这一现象即使传入相对路径 `--target-dir` 仍会复现。因此本关在 Windows 端以 `moon check`、`moon test` 通过加手读 `_build/verif/*.mlw` 为目标；完整的 `Why3` + SMT 求解闭环安排在第七关（`labs/07-mbt`）于 WSL `Ubuntu-26.04` 中运行。

## 对照思考

- 对比 Python `Z3` 与 `MoonBit` `where` 契约：你觉得哪个更适合做跨内核差分参照，哪个更适合写自研内核组件？
- 观察生成的 `.mlw` 文件里 `safe_bounds_check`：它证明了“实现与后置条件一致”，但如果没有外层 `offset + length <= buf_size` 的 65 位数学约束，它能单独发现“契约本身写错”吗？
- 注意 `moon prove` 的这些 `where` 契约在 `moonc build` 编译时会被擦除，这正是第 0 讲所说“图纸审核局 vs 施工队”的真实接缝。
