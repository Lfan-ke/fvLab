//! 阶段 3 只读 Rust Kani 参考示例（请勿修改本文件）。
//! 本机运行单测：在 `labs/03-bmc` 下执行 `cargo test example`
//! 运行有界验证：在 Linux / macOS / WSL 下执行 `cargo kani --harness example_0_prove_clamp`

/// 示例函数 1：把任意请求窗口长度裁剪到 [0, hi] 闭区间内
pub fn clamp_window(req: u32, hi: u32) -> u32 {
    if req > hi {
        hi
    } else {
        req
    }
}

/// 示例函数 2：累加字节数组前 n 项（n <= 4），返回无溢出的 u16 总和
pub fn sum_prefix(buf: &[u8; 4], n: usize) -> u16 {
    let limit = if n > 4 { 4 } else { n };
    let mut acc: u16 = 0;
    let mut i: usize = 0;
    // 循环体最多执行 4 次；第 5 次检查 `i < limit` 为 false 后退出循环
    while i < limit {
        acc += buf[i] as u16;
        i += 1;
    }
    acc
}

#[cfg(kani)]
mod proofs {
    use super::*;

    /// 示例证明 1：不抽样、不碰运气，一次性穷举全部 2^32 × 合法 hi 组合
    #[kani::proof]
    fn example_0_prove_clamp() {
        // 步骤 1：用 kani::any() 创建全位宽符号输入（代表任意可能取值）
        let req: u32 = kani::any();
        let hi: u32 = kani::any();

        // 步骤 2：用 kani::assume() 限定合法前置条件（类似 Z3 里的前置约束）
        // 注意：只约束入参定义域，绝不要把待验证的结论写进 assume！
        kani::assume(hi >= 16 && hi <= 4096);

        // 步骤 3：直接调用真实 Rust 源码函数（无需像阶段 1 那样手工改写成 Z3 AST）
        let out = clamp_window(req, hi);

        // 步骤 4：用标准 assert! 声明性质；Kani 会连同溢出、越界检查一并译成 SAT 公式反证
        assert!(out <= hi);
        if req <= hi {
            assert_eq!(out, req);
        }
    }

    /// 示例证明 2：带循环的有界展开 —— 最多迭代 4 次，unwind 必须至少给 4 + 1 = 5！
    #[kani::proof]
    #[kani::unwind(5)]
    fn example_0_unwind_loop() {
        let buf: [u8; 4] = kani::any();
        let n: usize = kani::any();
        kani::assume(n <= 4);

        let total = sum_prefix(&buf, n);

        // 4 个 u8 最大和为 4 * 255 = 1020；若把上面 unwind(5) 改成 unwind(4)，
        // Kani 默认的展开完备性断言（unwinding assertion）会立刻报错阻止“浅展开假绿”。
        assert!(total <= 255 * (n as u16));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn example_0_native_smoke() {
        assert_eq!(clamp_window(5000, 4096), 4096);
        assert_eq!(clamp_window(128, 4096), 128);
        assert_eq!(sum_prefix(&[10, 20, 30, 40], 3), 60);
    }
}
