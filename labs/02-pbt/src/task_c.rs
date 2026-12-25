//! 任务 C：用 Miri 捕获隐藏的 unsafe 未定义行为（对齐 UB 与 Stacked Borrows 借用违例）。
//! 本文件需完成：read_u32_unaligned（C1）、swap_adjacent_in_slice（C2）。

/// C1: 修复未对齐读取中的 UB。
/// 当前 bug：直接强转 *(bytes.as_ptr().add(offset) as *const u32)。
/// 在关闭调试检查的 x86-64 构建（如 --release）中常会静默放过，而 Miri 会严格按抽象机规则报告对齐 UB。
/// 提示：保留越界检查，改用显式未对齐读取或安全字节拼装。
pub fn read_u32_unaligned(bytes: &[u8], offset: usize) -> Option<u32> {
    let end = offset.checked_add(4)?;
    if end > bytes.len() {
        return None;
    }
    let val = unsafe {
        // *(bytes.as_ptr().add(offset) as *const u32)
        bytes.as_ptr().add(offset).cast::<u32>().read_unaligned()
    };
    Some(u32::from_le(val))
}

/// C2: 修复切片相邻元素交换中的别名 / Stacked Borrows UB。
/// 当前 bug：同时从同一个 &mut [u64] 派生两个重叠可变引用与裸指针，原生测试静默放过但触发 Miri 违例。
/// 目标：保留 idx.checked_add(1) 越界检查，消除重叠可变引用并在零 UB 前提下交换相邻元素。
pub fn swap_adjacent_in_slice(slice: &mut [u64], idx: usize) -> bool {
    let Some(next) = idx.checked_add(1) else {
        return false;
    };
    if next >= slice.len() {
        return false;
    }
    // unsafe {
    //     let base = slice.as_mut_ptr();
    //     let first: &mut u64 = &mut *base.add(idx);
    //     let second_ptr = slice.as_mut_ptr().add(next);
    //     let second: &mut u64 = &mut *second_ptr;
    //     std::mem::swap(first, second);
    // }
    let (left, right) = slice.split_at_mut(next);
    std::mem::swap(&mut left[idx], &mut right[0]);
    true
}
