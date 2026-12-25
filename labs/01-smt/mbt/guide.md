# MoonBit 契约对照

本目录用 `MoonBit` 复现阶段 1 的 2 个模型：无溢出无符号边界检查与 `signalfd` 写错误优先序，用来直观对比“源码内嵌契约”和手写 Python `Z3` 公式的差异。

## 文件说明

- [moon.mod](moon.mod)：模块清单（`name = "fvlab/smt"`、`version = "0.1.0"`）。
- [moon.pkg](moon.pkg)：启用 `options( "proof-enabled": true )` 开启证明前端。
- [lib.mbt](lib.mbt)：带 `where { proof_require, proof_ensure }` 契约的函数实现。
- [lib_test.mbt](lib_test.mbt)：使用 `@smt.` 限定名调用的黑盒测试。

## 运行命令

```powershell
cd labs/01-smt/mbt
moon check
moon test
```

查看 `moon prove` 生成的 `Why3` 中间文件 `.mlw`，可直接复用上一级 `labs/01-smt/.venv` 中的 `z3` 可执行文件：

```bash
# Linux / macOS
Z3PATH="$(pwd)/../.venv/bin/z3" moon prove -v
cat _build/verif/*.mlw
```

```powershell
# Windows PowerShell
$env:Z3PATH = (Resolve-Path ..\.venv\*\z3.exe).Path
moon prove -v
Get-Content _build/verif/*.mlw
```

注：如果在 Windows 上运行 `moon prove` 遇到 `Why3` 路径报错，切到 Linux / WSL 运行完整证明流程即可（阶段 7 会专门展开）。

## 对照思考

- 对比 Python `Z3` 与 `MoonBit` `where` 契约：哪个更适合做跨内核差分参照，哪个更适合写自研内核组件？
- 观察生成的 `.mlw` 文件里的 `safe_bounds_check`：它证明了“实现与后置条件一致”，但如果缺少外层 65 位数学约束，它能单独发现“契约本身写错”吗？
- 这些 `where` 契约在 `moonc build` 编译时会被擦除，这正是总览里说的“审核图纸”和“按图施工”的接缝。
