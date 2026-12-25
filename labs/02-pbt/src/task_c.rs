//! 任务丙（文件 src/task_c.rs）：请依次补充下面 2 个函数 —— C1 read_u32_unaligned、C2 swap_adjacent_in_slice。
//! 主题：Miri 捕获原生 x86-64 测试容易放过的 unsafe 未定义行为（对齐 UB 与 Stacked Borrows 别名 UB）。

/// C1: 修复未对齐读取中的 UB。
/// 当前 bug：直接强转 *(bytes.as_ptr().add(offset) as *const u32)。
/// 在 x86-64 原生 cargo test 上常会静默通过，但 Miri 会立刻报告对齐 UB。
/// 提示：保持 bounds check，改用 read_unaligned 或切片 copy_from_slice + u32::from_le_bytes。
pub fn read_u32_unaligned(bytes: &[u8], offset: usize) -> Option<u32> {
    let end = offset.checked_add(4)?;
    if end > bytes.len() {
        return None;
    }
    let val = unsafe { *(bytes.as_ptr().add(offset) as *const u32) };
    Some(u32::from_le(val))
}

/// C2: 修复切片相邻元素交换中的 aliasing / Stacked Borrows UB。
/// 当前 bug：同时从同一个 &mut [u64] 派生两个重叠可变引用/裸指针，触发 Miri 违例。
/// 正确做法：校验 idx.checked_add(1) 在范围内后，用安全标准库 slice.swap(idx, idx + 1)。
pub fn swap_adjacent_in_slice(slice: &mut [u64], idx: usize) -> bool {
    let Some(next) = idx.checked_add(1) else {
        return false;
    };
    if next >= slice.len() {
        return false;
    }
    unsafe {
        let base = slice.as_mut_ptr();
        let first: &mut u64 = &mut *base.add(idx);
        let second_ptr = slice.as_mut_ptr().add(next);
        let second: &mut u64 = &mut *second_ptr;
        std::mem::swap(first, second);
    }
    true
}
