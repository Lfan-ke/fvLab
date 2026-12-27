//! 只读参考示例：展示如何提取汇编助记符，以及如何对照源码证据判定组件 TCB 归属。

/// 玩具示例 1：把单行汇编拆出首枚真实指令助记符（自动跳过伪指令、注释与标号）。
pub fn example_0_parse_mnemonic(line: &str) -> Option<&str> {
    let trimmed = line.trim();
    // 跳过空行、汇编器伪指令（`.` 开头）、标号定义（`:` 结尾）与注释行
    if trimmed.is_empty()
        || trimmed.starts_with('.')
        || trimmed.starts_with('#')
        || trimmed.starts_with(';')
        || trimmed.starts_with("//")
        || trimmed.ends_with(':')
    {
        return None;
    }
    // 首空白前的词即为小写助记符，例如 `mov rax, qword ptr [rcx + 8*r8]` -> `Some("mov")`
    trimmed.split_whitespace().next()
}

/// 玩具示例 2：对比阶段 8 `Verus` 与阶段 10 `Rattle` 在编译器后端上的 TCB 差异。
/// `Verus` 的证明在移交 `LLVM` 前擦除，故 `LLVM` 优化遍在 TCB 内；
/// `Rattle` 的 O3 后端必须为产出二进制构造 `IsBuiltFrom` 证明交 `AnTT` 核验算，故不在 TCB 内。
pub fn example_0_is_backend_in_tcb(tool: &str) -> bool {
    match tool {
        "verus-llvm" => true,
        "rattle-o3" => false,
        _ => true,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn example_0_smoke() {
        assert_eq!(example_0_parse_mnemonic("\t.seh_proc foo"), None);
        assert_eq!(example_0_parse_mnemonic(".LBB0_2:"), None);
        assert_eq!(
            example_0_parse_mnemonic("\tmov\trax, qword ptr [rcx + 8*r8]"),
            Some("mov")
        );
        assert!(example_0_is_backend_in_tcb("verus-llvm"));
        assert!(!example_0_is_backend_in_tcb("rattle-o3"));
    }
}
