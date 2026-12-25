use lab02_pbt::task_a::{FrameErr, decode_frame, encode_frame};
use lab02_pbt::task_b::align_range;
use lab02_pbt::task_c::{read_u32_unaligned, swap_adjacent_in_slice};

#[test]
fn verify_a1_decode_frame() {
    let empty = encode_frame(7, &[]);
    assert_eq!(decode_frame(&empty), Ok((7, vec![])));

    let p256: Vec<u8> = (0..256).map(|i| (i & 0xff) as u8).collect();
    let f256 = encode_frame(9, &p256);
    assert_eq!(decode_frame(&f256), Ok((9, p256)));

    let p300: Vec<u8> = (0..300).map(|i| ((i * 3) & 0xff) as u8).collect();
    let f300 = encode_frame(42, &p300);
    assert_eq!(decode_frame(&f300), Ok((42, p300.clone())));

    let mut truncated = f300.clone();
    truncated.pop();
    assert_eq!(decode_frame(&truncated), Err(FrameErr::LengthMismatch));

    let mut trailing = f300;
    trailing.push(0xfe);
    assert_eq!(decode_frame(&trailing), Err(FrameErr::LengthMismatch));

    assert_eq!(decode_frame(&[1, 0]), Err(FrameErr::TooShort));
}

#[test]
fn verify_b1_align_range() {
    assert_eq!(align_range(0x100, 16, 0), None);
    assert_eq!(align_range(0x100, 16, 3), None);
    assert_eq!(align_range(0x100, 0, 4096), None);
    assert_eq!(align_range(0x1003, 1, 4096), Some((0x1000, 0x2000)));
    assert_eq!(align_range(0x2000, 4096, 4096), Some((0x2000, 0x3000)));
    assert_eq!(align_range(u64::MAX - 4, 16, 4096), None);
    assert_eq!(align_range(u64::MAX, 1, 4096), None);
}

#[test]
fn verify_c1_read_u32_unaligned() {
    let bytes = [0x00, 0x78, 0x56, 0x34, 0x12, 0x99];
    assert_eq!(read_u32_unaligned(&bytes, 1), Some(0x1234_5678));
    assert_eq!(read_u32_unaligned(&bytes, 3), None);
    assert_eq!(read_u32_unaligned(&bytes, usize::MAX - 1), None);
}

#[test]
fn verify_c2_swap_adjacent_in_slice() {
    let mut data = [10u64, 20, 30];
    assert!(swap_adjacent_in_slice(&mut data, 0));
    assert_eq!(data, [20, 10, 30]);
    assert!(!swap_adjacent_in_slice(&mut data, 2));
    assert!(!swap_adjacent_in_slice(&mut data, usize::MAX));
    assert_eq!(data, [20, 10, 30]);
}
