//! 任务 A：Proptest 属性测试与 TLV 帧编解码往返校验。
//! 本文件需完成：decode_frame（A1）、prop_frame_roundtrip（A2）。

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FrameErr {
    TooShort,
    LengthMismatch,
}

/// 已给正确的编码器：格式为 [tag: u8, len_lo: u8, len_hi: u8, payload...]
pub fn encode_frame(tag: u8, payload: &[u8]) -> Vec<u8> {
    assert!(payload.len() <= u16::MAX as usize, "payload exceeds u16::MAX");
    let len = (payload.len() as u16).to_le_bytes();
    let mut out = Vec::with_capacity(3 + payload.len());
    out.push(tag);
    out.extend_from_slice(&len);
    out.extend_from_slice(payload);
    out
}

/// A1: 修复这个解码器。
/// 当前 bug：
/// 1. 只读了 len 的低字节 raw[1]，当 payload 长度 >= 256 时解码错位；
/// 2. 没有检查 raw 尾部是否有多余垃圾字节（多出字节也应返回 Err(FrameErr::LengthMismatch)）。
pub fn decode_frame(raw: &[u8]) -> Result<(u8, Vec<u8>), FrameErr> {
    if raw.len() < 3 {
        return Err(FrameErr::TooShort);
    }
    let tag = raw[0];
    // let len = raw[1] as usize;
    let len = u16::from_le_bytes([raw[1], raw[2]]) as usize;

    // if raw.len() < 3 + len {
    if raw.len() != 3 + len {
        return Err(FrameErr::LengthMismatch);
    }
    Ok((tag, raw[3..3 + len].to_vec()))
}

#[cfg(all(test, not(miri)))]
#[allow(unused_imports, unreachable_code)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    proptest! {
        /// A2: 补全属性测试：
        /// 1. 对任意 tag: u8 与长度 0..=600 的随机 payload，
        ///    decode_frame(&encode_frame(tag, &payload)) 必须等于 Ok((tag, payload))；
        /// 2. 给编码结果末尾多拼 1 字节垃圾后，decode_frame 必须返回 Err(FrameErr::LengthMismatch)；
        /// 3. 删掉编码结果最后 1 字节（只要非空 payload）后，decode_frame 必须返回 Err(FrameErr::LengthMismatch)。
        #[test]
        fn prop_frame_roundtrip(
            tag in any::<u8>(),
            payload in prop::collection::vec(any::<u8>(), 0..=600)
        ) {
            // todo!("TODO: write proptest! roundtrip, trailing-byte, and truncation properties");
            let encoded = encode_frame(tag, &payload);
            prop_assert_eq!(
                decode_frame(&encoded),
                Ok((tag, payload.clone()))
            );

            let mut with_trailing = encoded.clone();
            with_trailing.push(0xAA);
            prop_assert_eq!(
                decode_frame(&with_trailing),
                Err(FrameErr::LengthMismatch)
            );

            if !payload.is_empty() {
                let truncated = &encoded[..encoded.len() - 1];
                prop_assert_eq!(
                    decode_frame(truncated),
                    Err(FrameErr::LengthMismatch)
                );
            }
        }
    }
}
