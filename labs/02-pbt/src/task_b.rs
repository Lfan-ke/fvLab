//! 任务 B：Bolero 统一测试入口与页对齐范围溢出检查。
//! 本文件需完成：align_range（B1）、bolero_align_range_invariants（B2）。

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[cfg_attr(not(miri), derive(bolero::TypeGenerator))]
pub struct AlignInput {
    pub addr: u64,
    pub len: u64,
    pub shift: u8,
}

/// B1: 修复页对齐范围计算函数，返回 Some((aligned_start, aligned_end)) 或 None。
/// 正确语义：
/// 1. page_size 必须是 2 的幂（page_size.is_power_of_two()），否则返回 None；
/// 2. len == 0 时返回 None；
/// 3. aligned_start = addr & !(page_size - 1)（向下对齐）；
/// 4. end = addr.checked_add(len)，再用 checked_add(page_size - 1) 并向下掩码对齐；
///    任何一步溢出都必须返回 None。
pub fn align_range(addr: u64, len: u64, page_size: u64) -> Option<(u64, u64)> {
    if (!page_size.is_power_of_two()) || len == 0 { return None; }
    let mask = page_size.wrapping_sub(1);
    let start = addr & !mask;
    let end = addr.checked_add(len)?.checked_add(mask) ?&! mask;
    Some((start, end))
}

#[cfg(all(test, not(miri)))]
#[allow(unused_imports, unreachable_code)]
mod tests {
    use super::*;

    /// B2: 使用 bolero::check!().with_type::<AlignInput>().for_each(...) 检验全部不变量：
    /// 1. 取 page_size = 1u64 << (inp.shift % 16)（范围 1..=32768，均为 2 的幂）；
    /// 2. 若 align_range(inp.addr, inp.len, page_size) 返回 Some((start, end))：
    ///    - start % page_size == 0 且 end % page_size == 0
    ///    - start <= inp.addr
    ///    - end > start 且 (end - inp.addr) >= inp.len（注意避免加法溢出）
    /// 3. 若 inp.len == 0，必须返回 None。
    #[test]
    fn bolero_align_range_invariants() {
        // todo!("TODO: write bolero::check! harness verifying align_range invariants");
        bolero::check!().with_type::<AlignInput>().for_each(|inp| {
            // 1. 取 page_size = 1u64 << (inp.shift % 16)（范围 1..=32768，均为 2 的幂）；
            let page_size = 1u64 << (inp.shift % 16);

            let result = align_range(inp.addr, inp.len, page_size);

            // 3. 若 inp.len == 0，必须返回 None。
            if inp.len == 0 {
                assert_eq!(result, None);
                return;
            }

            // 2. 一堆条件
            if let Some((start, end)) = result {
                assert_eq!(start % page_size, 0, "start not aligned");
                assert_eq!(end % page_size, 0, "end not aligned");

                assert!(start <= inp.addr, "start > addr");

                assert!(end > start, "end <= start");

                assert!(
                    end - inp.addr >= inp.len,
                    "end - addr < len"
                );
            }
        });

    }
}
