//! 阶段 2 只读参考示例（请勿修改本文件）。
//! 运行方式：在 `labs/02-pbt` 下执行 `cargo test example`

/// 把 2 个 u8 打包成 1 个 u16（高 8 位存 hi，低 8 位存 lo）
pub fn pack_pair(hi: u8, lo: u8) -> u16 {
    ((hi as u16) << 8) | (lo as u16)
}

/// 从 u16 拆回 (hi, lo)
pub fn unpack_pair(word: u16) -> (u8, u8) {
    ((word >> 8) as u8, (word & 0x00ff) as u8)
}

/// 安全的未对齐读取示例：通过 read_unaligned 避免强转指针导致的对齐未定义行为
pub fn read_u16_unaligned(bytes: &[u8], offset: usize) -> Option<u16> {
    // 步骤 1：先用 checked_add 防 usize 溢出，再确认切片长度足够容纳 2 字节
    let end = offset.checked_add(2)?;
    if end > bytes.len() {
        return None;
    }
    // 步骤 2：即使 offset 是奇数，as_ptr().add(offset) 也是合法指针算术；
    // 必须用 read_unaligned 而不是 *(ptr as *const u16)，否则会踩中 Miri 对齐 UB
    let val = unsafe { bytes.as_ptr().add(offset).cast::<u16>().read_unaligned() };
    Some(u16::from_le(val))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn example_0_miri_safe_slice() {
        // 故意从奇数偏移 1 开始读，验证 read_unaligned 在 Miri 下零 UB
        let buf = [0xaa, 0x34, 0x12, 0xbb];
        assert_eq!(read_u16_unaligned(&buf, 1), Some(0x1234));
        assert_eq!(read_u16_unaligned(&buf, 3), None);
    }

    #[cfg(not(miri))]
    mod random_examples {
        use super::*;
        use proptest::prelude::*;

        proptest! {
            #[test]
            fn example_0_proptest_roundtrip(hi in any::<u8>(), lo in any::<u8>()) {
                // proptest! 会自动生成大量随机 (hi, lo)；一旦失败会自动缩减到最小反例
                let packed = pack_pair(hi, lo);
                prop_assert_eq!(unpack_pair(packed), (hi, lo));
            }
        }

        #[test]
        fn example_0_bolero_commutative() {
            // bolero::check! 同一份 harness 可在随机测试、LibFuzzer 与 Kani 之间无缝切换
            bolero::check!()
                .with_type::<(u16, u16)>()
                .for_each(|(a, b)| {
                    // wrapping_add 满足交换律：对任意 (a, b) 都有 a + b == b + a
                    assert_eq!(a.wrapping_add(*b), b.wrapping_add(*a));
                });
        }
    }
}
