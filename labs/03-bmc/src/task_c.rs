//! 任务 C：以原生 Linux `fs/pipe.c` 为金标，用 Kani 位精确证明 Rust 移植版 `pipe_poll` 语义完全等价。
//! 本文件需完成：rust_pipe_poll_mask（C1）、proof_poll_mask_matches_linux（C2）。

use crate::specs::{self, POLLERR, POLLHUP, POLLIN, POLLOUT, POLLRDNORM, POLLWRNORM};

/// 原生 Linux `fs/pipe.c` (`pipe_poll`) 语义金标（只读参照，请勿修改）：
/// - 读端：有未读字节 (`len > 0`) 置 `POLLIN | POLLRDNORM`；无写者 (`writers == 0`) 置 `POLLHUP`（两者在残留数据时同时置位）。
/// - 写端：缓冲区未满 (`len < cap`) 置 `POLLOUT | POLLWRNORM`；无读者 (`readers == 0`) 置 `POLLERR`（两者并不互斥）。
pub fn linux_pipe_poll_mask(len: u16, cap: u16, readers: u8, writers: u8) -> u16 {
    let mut mask: u16 = 0;
    if len > 0 {
        mask |= POLLIN | POLLRDNORM;
    }
    if writers == 0 {
        mask |= POLLHUP;
    }
    if len < cap {
        mask |= POLLOUT | POLLWRNORM;
    }
    if readers == 0 {
        mask |= POLLERR;
    }
    specs::apply_c2_probe(mask, len, cap, readers, writers)
}

/// C1: 修复自研 Rust 内核的 `pipe_poll` 事件掩码实现，使其与 Linux 金标在全部合法输入上逐比特一致。
///
/// 当前常见移植缺陷：
/// 1. 误用 `else if` 把 `writers == 0` 与 `len > 0` 写成互斥分支，导致写端关闭后管道内尾包永远收不到 `POLLIN`；
/// 2. 误把判满条件写成 `len + 1 < cap`（混淆了显式维护 `len` 与留空一槽的环形索引），且将 `readers == 0` 与可写判定互斥。
pub fn rust_pipe_poll_mask(len: u16, cap: u16, readers: u8, writers: u8) -> u16 {
    // ====01 BEGIN ======
    let readable = if len > 0 { POLLIN | POLLRDNORM } else { 0 };
    let hup = if writers == 0 { POLLHUP } else { 0 };
    let writable = if len < cap { POLLOUT | POLLWRNORM } else { 0 };
    let err = if readers == 0 { POLLERR } else { 0 };
    readable | hup | writable | err
    // ==== 01 END ====

    // ====02 BEGIN ======

    // let mut mask: u16 = 0;
    // if len > 0 { mask |= POLLIN | POLLRDNORM; }
    // if writers == 0 { mask |= POLLHUP; }
    // if len < cap { mask |= POLLOUT | POLLWRNORM; }
    // if readers == 0 { mask |= POLLERR; }
    // mask

    // ==== 02 END ====

    // ====03 BEGIN ======

    // let b_read = (len > 0) as u16;
    // let b_hup = (writers == 0) as u16;
    // let b_write = (len < cap) as u16;
    // let b_err = (readers == 0) as u16;
    // b_read * (POLLIN | POLLRDNORM)
    //     | b_hup * POLLHUP
    //     | b_write * (POLLOUT | POLLWRNORM)
    //     | b_err * POLLERR

    // ==== 03 END ====

    // ====04 BEGIN ======

    // let m_read = 0u16.wrapping_sub((len > 0) as u16);
    // let m_hup = 0u16.wrapping_sub((writers == 0) as u16);
    // let m_write = 0u16.wrapping_sub((len < cap) as u16);
    // let m_err = 0u16.wrapping_sub((readers == 0) as u16);
    // (m_read & (POLLIN | POLLRDNORM))
    //     | (m_hup & POLLHUP)
    //     | (m_write & (POLLOUT | POLLWRNORM))
    //     | (m_err & POLLERR)

    // ==== 04 END ====

    // ====05 BEGIN ======

    // let conds = [
    //     (len > 0, POLLIN | POLLRDNORM),
    //     (writers == 0, POLLHUP),
    //     (len < cap, POLLOUT | POLLWRNORM),
    //     (readers == 0, POLLERR),
    // ];
    // let mut mask: u16 = 0;
    // for bit in 0..16u16 {
    //     let mut set = false;
    //     for &(active, m) in &conds {
    //         if active && (m & (1u16 << bit)) != 0 {
    //             set = true;
    //         }
    //     }
    //     if set {
    //         mask |= 1u16 << bit;
    //     }
    // }
    // mask

    // ==== 05 END ====

    // ====06 BEGIN ======

    // const TABLE: [u16; 16] = [
    //     0,
    //     POLLHUP,
    //     POLLIN | POLLRDNORM,
    //     POLLIN | POLLRDNORM | POLLHUP,
    //     POLLOUT | POLLWRNORM,
    //     POLLOUT | POLLWRNORM | POLLHUP,
    //     POLLIN | POLLRDNORM | POLLOUT | POLLWRNORM,
    //     POLLIN | POLLRDNORM | POLLOUT | POLLWRNORM | POLLHUP,
    //     POLLERR,
    //     POLLERR | POLLHUP,
    //     POLLERR | POLLIN | POLLRDNORM,
    //     POLLERR | POLLIN | POLLRDNORM | POLLHUP,
    //     POLLERR | POLLOUT | POLLWRNORM,
    //     POLLERR | POLLOUT | POLLWRNORM | POLLHUP,
    //     POLLERR | POLLIN | POLLRDNORM | POLLOUT | POLLWRNORM,
    //     POLLERR | POLLIN | POLLRDNORM | POLLOUT | POLLWRNORM | POLLHUP,
    // ];
    // let idx = ((writers == 0) as usize)
    //     | ((len > 0) as usize) << 1
    //     | ((len < cap) as usize) << 2
    //     | ((readers == 0) as usize) << 3;
    // TABLE[idx]

    // ==== 06 END ====

    // ====07 BEGIN ======

    // [
    //     (len > 0, POLLIN | POLLRDNORM),
    //     (writers == 0, POLLHUP),
    //     (len < cap, POLLOUT | POLLWRNORM),
    //     (readers == 0, POLLERR),
    // ]
    // .into_iter()
    // .filter(|&(active, _)| active)
    // .map(|(_, m)| m)
    // .fold(0u16, |acc, m| acc | m)

    // ==== 07 END ====

    // ====08 BEGIN ======

    // let mut events: [(bool, u16); 4] = [
    //     (len > 0, POLLIN | POLLRDNORM),
    //     (writers == 0, POLLHUP),
    //     (len < cap, POLLOUT | POLLWRNORM),
    //     (readers == 0, POLLERR),
    // ];
    // events.sort_by_key(|&(active, _)| !active);
    // events
    //     .iter()
    //     .filter(|&&(active, _)| active)
    //     .fold(0u16, |acc, &(_, mask)| acc | mask)

    // ==== 08 END ====

    // ====09 BEGIN ======

    // fn merge(conds: &[(bool, u16)]) -> u16 {
    //     match conds {
    //         [] => 0,
    //         [(active, m)] => if *active { *m } else { 0 },
    //         _ => {
    //             let mid = conds.len() / 2;
    //             merge(&conds[..mid]) | merge(&conds[mid..])
    //         }
    //     }
    // }
    // let conds = [
    //     (len > 0, POLLIN | POLLRDNORM),
    //     (writers == 0, POLLHUP),
    //     (len < cap, POLLOUT | POLLWRNORM),
    //     (readers == 0, POLLERR),
    // ];
    // merge(&conds)

    // ==== 09 END ====

    // ====10 BEGIN ======

    // let mut count: u32 = 0;
    // if len > 0 { count += (POLLIN | POLLRDNORM).count_ones(); }
    // if writers == 0 { count += POLLHUP.count_ones(); }
    // if len < cap { count += (POLLOUT | POLLWRNORM).count_ones(); }
    // if readers == 0 { count += POLLERR.count_ones(); }
    // let _ = count;
    // let mut mask = 0u16;
    // if len > 0 { mask |= POLLIN | POLLRDNORM; }
    // if writers == 0 { mask |= POLLHUP; }
    // if len < cap { mask |= POLLOUT | POLLWRNORM; }
    // if readers == 0 { mask |= POLLERR; }
    // mask

    // ==== 10 END ====

    // ====11 BEGIN ======

    // let mut mask = 0u16;
    // if len > 0 { mask ^= POLLIN | POLLRDNORM; }
    // if writers == 0 { mask ^= POLLHUP; }
    // if len < cap { mask ^= POLLOUT | POLLWRNORM; }
    // if readers == 0 { mask ^= POLLERR; }
    // mask

    // ==== 11 END ====

    // ====12 BEGIN ======

    // let mut mask = 0u16;
    // if len > 0 { mask += POLLIN | POLLRDNORM; }
    // if writers == 0 { mask += POLLHUP; }
    // if len < cap { mask += POLLOUT | POLLWRNORM; }
    // if readers == 0 { mask += POLLERR; }
    // mask

    // ==== 12 END ====

    // ====13 BEGIN ======

    // let r = 1u16 - (len == 0) as u16;
    // let h = 1u16 - (writers != 0) as u16;
    // let w = 1u16 - (len >= cap) as u16;
    // let e = 1u16 - (readers != 0) as u16;
    // r * (POLLIN | POLLRDNORM) | h * POLLHUP | w * (POLLOUT | POLLWRNORM) | e * POLLERR

    // ==== 13 END ====

    // ====14 BEGIN ======

    // match (len > 0, writers == 0, len < cap, readers == 0) {
    //     (true, true, true, true) => POLLIN | POLLRDNORM | POLLHUP | POLLOUT | POLLWRNORM | POLLERR,
    //     (true, true, true, false) => POLLIN | POLLRDNORM | POLLHUP | POLLOUT | POLLWRNORM,
    //     (true, true, false, true) => POLLIN | POLLRDNORM | POLLHUP | POLLERR,
    //     (true, true, false, false) => POLLIN | POLLRDNORM | POLLHUP,
    //     (true, false, true, true) => POLLIN | POLLRDNORM | POLLOUT | POLLWRNORM | POLLERR,
    //     (true, false, true, false) => POLLIN | POLLRDNORM | POLLOUT | POLLWRNORM,
    //     (true, false, false, true) => POLLIN | POLLRDNORM | POLLERR,
    //     (true, false, false, false) => POLLIN | POLLRDNORM,
    //     (false, true, true, true) => POLLHUP | POLLOUT | POLLWRNORM | POLLERR,
    //     (false, true, true, false) => POLLHUP | POLLOUT | POLLWRNORM,
    //     (false, true, false, true) => POLLHUP | POLLERR,
    //     (false, true, false, false) => POLLHUP,
    //     (false, false, true, true) => POLLOUT | POLLWRNORM | POLLERR,
    //     (false, false, true, false) => POLLOUT | POLLWRNORM,
    //     (false, false, false, true) => POLLERR,
    //     (false, false, false, false) => 0,
    // }

    // ==== 14 END ====

    // ====15 BEGIN ======

    // let conds: &[(bool, u16)] = &[
    //     (len > 0, POLLIN | POLLRDNORM),
    //     (writers == 0, POLLHUP),
    //     (len < cap, POLLOUT | POLLWRNORM),
    //     (readers == 0, POLLERR),
    // ];
    // conds.iter().fold(0u16, |acc, &(active, m)| if active { acc | m } else { acc })

    // ==== 15 END ====

    // ====16 BEGIN ======

    // let mut out = 0u16;
    // for opt in [
    //     if len > 0 { Some(POLLIN | POLLRDNORM) } else { None },
    //     if writers == 0 { Some(POLLHUP) } else { None },
    //     if len < cap { Some(POLLOUT | POLLWRNORM) } else { None },
    //     if readers == 0 { Some(POLLERR) } else { None },
    // ] {
    //     if let Some(m) = opt {
    //         out |= m;
    //     }
    // }
    // out

    // ==== 16 END ====

    // ====17 BEGIN ======

    // poll_fancy::sandbox_noop::eval_with_empty_loops(len, cap, readers, writers)

    // ==== 17 END ====

    // ====18 BEGIN ======

    // poll_fancy::algebra_bijection::eval_shift_div_rotate(len, cap, readers, writers)

    // ==== 18 END ====

    // ====19 BEGIN ======

    // poll_fancy::closure_chain::eval_curried_closures(len, cap, readers, writers)

    // ==== 19 END ====

    // ====20 BEGIN ======

    // poll_fancy::dyn_vtable::eval_trait_objects(len, cap, readers, writers)

    // ==== 20 END ====

    // ====21 BEGIN ======

    // poll_fancy::raw_fn_vtable::eval_raw_ops_table(len, cap, readers, writers)

    // ==== 21 END ====

    // ====22 BEGIN ======

    // poll_fancy::cursor_iter::eval_stateful_iter(len, cap, readers, writers)

    // ==== 22 END ====

    // ====23 BEGIN ======

    // poll_fancy::demorgan_dual::eval_negative_strip(len, cap, readers, writers)

    // ==== 23 END ====

    // ====24 BEGIN ======

    // poll_fancy::atomic_subbits::eval_flat_map_bits(len, cap, readers, writers)

    // ==== 24 END ====

    // ====25 BEGIN ======

    // poll_fancy::c_shared_ffi::eval_extern_c_dylib(len, cap, readers, writers)

    // ==== 25 END ====
}

#[cfg(kani)]
#[allow(unused_imports)]
mod proofs {
    use super::*;

    /// C2: 编写 Kani 跨实现符号等价证明桩。
    ///
    /// 要求：
    /// 1. 用 `kani::any()` 构造符号变量 `len: u16`、`cap: u16`、`readers: u8`、`writers: u8`；
    /// 2. 用 `kani::assume(cap > 0 && cap <= 4096 && len <= cap);` 约束合法管道状态空间；
    /// 3. 断言 `rust_pipe_poll_mask(len, cap, readers, writers) == linux_pipe_poll_mask(len, cap, readers, writers)`。
    #[kani::proof]
    fn proof_poll_mask_matches_linux() {
        // assert!(false, "FVLAB_TODO_C2: prove rust_pipe_poll_mask equivalent to linux_pipe_poll_mask");
        let len: u16 = kani::any();
        let cap: u16 = kani::any();
        let readers: u8 = kani::any();
        let writers: u8 = kani::any();

        kani::assume(cap > 0 && cap <= 4096 && len <= cap);

        assert_eq!(
            rust_pipe_poll_mask(len, cap, readers, writers),
            linux_pipe_poll_mask(len, cap, readers, writers)
        );
    }
}

/// 17..25 异构等价实现试验场：覆盖私有命名空间前后空转循环、位宽拉升移位除法双射、
/// 高阶柯里化闭包嵌套、`&dyn Trait` 胖指针虚表、C 内核风格手工函数指针表 + 守卫 `match`、
/// 自定义有状态 `Iterator`、德摩根负向剔除、`flat_map` 单比特流展开，以及跨平台 C 动态库 `extern "C"`。
#[allow(dead_code)]
mod poll_fancy {
    use crate::specs::{POLLERR, POLLHUP, POLLIN, POLLOUT, POLLRDNORM, POLLWRNORM};

    #[derive(Clone, Copy)]
    pub struct PollCtx {
        pub len: u16,
        pub cap: u16,
        pub readers: u8,
        pub writers: u8,
    }

    /// 17: 私有子命名空间 + 未使用陪衬函数 + 前置 127 次与后置 257 次无副作用空转循环
    #[allow(dead_code)]
    pub mod sandbox_noop {
        use super::*;

        fn never_called_decoy(seed: u32) -> u32 {
            seed.rotate_left(13) ^ 0xDEAD_BEEFu32
        }

        #[inline(never)]
        fn spin_pre_noop(seed: u16) -> u16 {
            let mut scratch = seed ^ 0xACE1u16;
            let mut step = 0u16;
            while step < 127 {
                scratch = scratch.wrapping_mul(3).wrapping_add(step ^ 0x55);
                step += 1;
            }
            // scratch 经 black_box 保留循环结构，但对最终掩码做恒零消去 `(scratch ^ scratch)`
            core::hint::black_box(scratch) ^ core::hint::black_box(scratch)
        }

        #[inline(never)]
        fn spin_post_noop(mask: u16) -> u16 {
            let mut acc = mask;
            // 偶数次（256 次）异或同一常数 + 第 257 次或 0，指令完全不同但代数恒等
            for round in 0..257u16 {
                if round < 256 {
                    acc ^= 0x3C3Cu16;
                } else {
                    acc |= 0u16;
                }
            }
            acc
        }

        pub fn eval_with_empty_loops(len: u16, cap: u16, readers: u8, writers: u8) -> u16 {
            let zero_bias = spin_pre_noop(len ^ cap);
            let core_mask = zero_bias
                | if len > 0 { POLLIN | POLLRDNORM } else { 0 }
                | if writers == 0 { POLLHUP } else { 0 }
                | if len < cap { POLLOUT | POLLWRNORM } else { 0 }
                | if readers == 0 { POLLERR } else { 0 };
            spin_post_noop(core_mask)
        }
    }

    /// 18: 位宽拉升 `u16 -> u32`、左移 4 位加低 4 位噪声再整除 2^4 (16)，叠加循环移位异或双射还原
    pub mod algebra_bijection {
        use super::*;

        #[inline(never)]
        fn widen_shift_div(x: u16, low_nibble_noise: u16) -> u16 {
            // (x * 16 + noise) / 16 == x （当 0 <= noise < 16 时整除 2^4 精确抹平低 4 位噪声）
            let widened: u32 = ((x as u32) << 4) | ((low_nibble_noise & 0x000F) as u32);
            let divided: u32 = widened / 16u32;
            // 再做一次 32 位旋转异或可逆变换：rotl(7) ^ K -> ^ K -> rotr(7)
            let key: u32 = 0x5A5A_A5A5u32.rotate_left(7);
            let enc = divided.rotate_left(7) ^ key;
            let dec = (enc ^ key).rotate_right(7);
            (dec & 0xFFFFu32) as u16
        }

        pub fn eval_shift_div_rotate(len: u16, cap: u16, readers: u8, writers: u8) -> u16 {
            let r = if len > 0 { widen_shift_div(POLLIN | POLLRDNORM, len) } else { 0 };
            let h = if writers == 0 { widen_shift_div(POLLHUP, cap) } else { 0 };
            let w = if len < cap { widen_shift_div(POLLOUT | POLLWRNORM, readers as u16) } else { 0 };
            let e = if readers == 0 { widen_shift_div(POLLERR, writers as u16) } else { 0 };
            widen_shift_div(r | h | w | e, len ^ cap)
        }
    }

    /// 19: 多层局部函数 + 高阶柯里化匿名闭包链（Fn / FnOnce 捕获环境单态化）
    pub mod closure_chain {
        use super::*;

        fn lift_gate<F>(pred: F, bits: u16) -> impl Fn(u16) -> u16
        where
            F: Fn() -> bool,
        {
            move |acc: u16| {
                let mapper = |on: bool| -> u16 { if on { bits } else { 0 } };
                acc | mapper(pred())
            }
        }

        fn compose_two<F, G>(f: F, g: G) -> impl Fn(u16) -> u16
        where
            F: Fn(u16) -> u16,
            G: Fn(u16) -> u16,
        {
            move |x: u16| g(f(x))
        }

        pub fn eval_curried_closures(len: u16, cap: u16, readers: u8, writers: u8) -> u16 {
            let s1 = lift_gate(|| len > 0, POLLIN | POLLRDNORM);
            let s2 = lift_gate(|| writers == 0, POLLHUP);
            let s3 = lift_gate(|| len < cap, POLLOUT | POLLWRNORM);
            let s4 = lift_gate(|| readers == 0, POLLERR);
            let left = compose_two(s1, s2);
            let right = compose_two(s3, s4);
            let pipeline = compose_two(left, right);
            (|| pipeline(0u16))()
        }
    }

    /// 20: 编译器胖指针动态虚表 `&[&dyn PollRule]`（Trait Object Vtable Dynamic Dispatch）
    pub mod dyn_vtable {
        use super::*;

        trait PollRule {
            fn eval(&self, ctx: &PollCtx) -> Option<u16>;
        }

        struct ReadableRule;
        struct HangupRule;
        struct WritableRule;
        struct BrokenReadRule;

        impl PollRule for ReadableRule {
            fn eval(&self, ctx: &PollCtx) -> Option<u16> {
                (ctx.len > 0).then_some(POLLIN | POLLRDNORM)
            }
        }
        impl PollRule for HangupRule {
            fn eval(&self, ctx: &PollCtx) -> Option<u16> {
                (ctx.writers == 0).then_some(POLLHUP)
            }
        }
        impl PollRule for WritableRule {
            fn eval(&self, ctx: &PollCtx) -> Option<u16> {
                (ctx.len < ctx.cap).then_some(POLLOUT | POLLWRNORM)
            }
        }
        impl PollRule for BrokenReadRule {
            fn eval(&self, ctx: &PollCtx) -> Option<u16> {
                (ctx.readers == 0).then_some(POLLERR)
            }
        }

        pub fn eval_trait_objects(len: u16, cap: u16, readers: u8, writers: u8) -> u16 {
            let ctx = PollCtx { len, cap, readers, writers };
            let vtable_rules: [&dyn PollRule; 4] = [
                &ReadableRule,
                &HangupRule,
                &WritableRule,
                &BrokenReadRule,
            ];
            vtable_rules
                .iter()
                .filter_map(|rule| rule.eval(&ctx))
                .fold(0u16, |acc, bits| acc | bits)
        }
    }

    /// 21: C 内核 file_operations 风格手工裸函数指针虚表 + 三态枚举 + iter().map() + 带守卫 match
    pub mod raw_fn_vtable {
        use super::*;

        enum Verdict {
            Dormant,
            Direct(u16),
            Guarded { bits: u16, active: bool },
        }

        struct RawOps {
            probe: fn(&PollCtx) -> Verdict,
            merge: fn(u16, u16) -> u16,
        }

        fn probe_read(c: &PollCtx) -> Verdict {
            if c.len > 0 { Verdict::Direct(POLLIN | POLLRDNORM) } else { Verdict::Dormant }
        }
        fn probe_hup(c: &PollCtx) -> Verdict {
            Verdict::Guarded { bits: POLLHUP, active: c.writers == 0 }
        }
        fn probe_write(c: &PollCtx) -> Verdict {
            Verdict::Guarded { bits: POLLOUT | POLLWRNORM, active: c.len < c.cap }
        }
        fn probe_err(c: &PollCtx) -> Verdict {
            if c.readers == 0 { Verdict::Direct(POLLERR) } else { Verdict::Dormant }
        }
        fn bit_or(a: u16, b: u16) -> u16 {
            a | b
        }

        const OPS_TABLE: [RawOps; 4] = [
            RawOps { probe: probe_read, merge: bit_or },
            RawOps { probe: probe_hup, merge: bit_or },
            RawOps { probe: probe_write, merge: bit_or },
            RawOps { probe: probe_err, merge: bit_or },
        ];

        pub fn eval_raw_ops_table(len: u16, cap: u16, readers: u8, writers: u8) -> u16 {
            let ctx = PollCtx { len, cap, readers, writers };
            OPS_TABLE
                .iter()
                .map(|entry| {
                    let delta = match (entry.probe)(&ctx) {
                        Verdict::Dormant => 0,
                        Verdict::Direct(b) => b,
                        Verdict::Guarded { bits, active } if active => bits,
                        Verdict::Guarded { .. } => 0,
                    };
                    (entry.merge, delta)
                })
                .fold(0u16, |acc, (merge_fn, delta)| merge_fn(acc, delta))
        }
    }

    /// 22: 自定义有状态 Iterator 游标状态机 + map + 元组模式匹配
    pub mod cursor_iter {
        use super::*;

        struct PollCursor {
            ctx: PollCtx,
            stage: u8,
        }

        impl Iterator for PollCursor {
            type Item = (u8, bool);

            fn next(&mut self) -> Option<Self::Item> {
                let cur = self.stage;
                self.stage = self.stage.saturating_add(1);
                match cur {
                    0 => Some((0, self.ctx.len > 0)),
                    1 => Some((1, self.ctx.writers == 0)),
                    2 => Some((2, self.ctx.len < self.ctx.cap)),
                    3 => Some((3, self.ctx.readers == 0)),
                    _ => None,
                }
            }
        }

        pub fn eval_stateful_iter(len: u16, cap: u16, readers: u8, writers: u8) -> u16 {
            let cursor = PollCursor {
                ctx: PollCtx { len, cap, readers, writers },
                stage: 0,
            };
            cursor
                .map(|item| match item {
                    (0, true) => POLLIN | POLLRDNORM,
                    (1, true) => POLLHUP,
                    (2, true) => POLLOUT | POLLWRNORM,
                    (3, true) => POLLERR,
                    _ => 0,
                })
                .fold(0u16, |a, b| a | b)
        }
    }

    /// 23: 德摩根定律对偶 —— 先取全集 ALL，再用否定条件 `& !bits` 逐项负向剥离
    pub mod demorgan_dual {
        use super::*;

        pub fn eval_negative_strip(len: u16, cap: u16, readers: u8, writers: u8) -> u16 {
            const ALL: u16 = POLLIN | POLLRDNORM | POLLHUP | POLLOUT | POLLWRNORM | POLLERR;
            let strip_rules: [(bool, u16); 4] = [
                (len == 0, POLLIN | POLLRDNORM),
                (writers != 0, POLLHUP),
                (len >= cap, POLLOUT | POLLWRNORM),
                (readers != 0, POLLERR),
            ];
            strip_rules
                .iter()
                .map(|&(should_strip, bits)| if should_strip { !bits } else { !0u16 })
                .fold(ALL, |acc, keep_mask| acc & keep_mask)
        }
    }

    /// 24: 二级单比特原子流展开 —— 用 flat_map 把复合标志拆成 6 个独立单比特逐一归并
    pub mod atomic_subbits {
        use super::*;

        pub fn eval_flat_map_bits(len: u16, cap: u16, readers: u8, writers: u8) -> u16 {
            let groups: [(bool, [u16; 2]); 4] = [
                (len > 0, [POLLIN, POLLRDNORM]),
                (writers == 0, [POLLHUP, 0]),
                (len < cap, [POLLOUT, POLLWRNORM]),
                (readers == 0, [POLLERR, 0]),
            ];
            groups
                .into_iter()
                .flat_map(|(on, pair)| pair.into_iter().map(move |bit| if on { bit } else { 0 }))
                .fold(0u16, |acc, bit| acc | bit)
        }
    }

    /// 25: 跨平台 C 动态链接库（CMake -> .dll / .so / .dylib）+ Rust `unsafe extern "C"` FFI 导入
    pub mod c_shared_ffi {
        unsafe extern "C" {
            fn c_ffi_poll_mask(len: u16, cap: u16, readers: u8, writers: u8) -> u16;
        }

        pub fn eval_extern_c_dylib(len: u16, cap: u16, readers: u8, writers: u8) -> u16 {
            unsafe { c_ffi_poll_mask(len, cap, readers, writers) }
        }
    }
}

#[cfg(test)]
mod fancy_native_tests {
    use super::*;

    #[test]
    fn test_all_fancy_and_c_dylib_variants_match_linux() {
        let samples: &[(u16, u16, u8, u8)] = &[
            (0, 4096, 1, 1),
            (0, 4096, 0, 0),
            (128, 4096, 1, 0),
            (4095, 4096, 0, 1),
            (4096, 4096, 1, 1),
            (4096, 4096, 0, 0),
        ];
        for &(len, cap, r, w) in samples {
            let gold = linux_pipe_poll_mask(len, cap, r, w);
            assert_eq!(rust_pipe_poll_mask(len, cap, r, w), gold);
            assert_eq!(poll_fancy::sandbox_noop::eval_with_empty_loops(len, cap, r, w), gold);
            assert_eq!(poll_fancy::algebra_bijection::eval_shift_div_rotate(len, cap, r, w), gold);
            assert_eq!(poll_fancy::closure_chain::eval_curried_closures(len, cap, r, w), gold);
            assert_eq!(poll_fancy::dyn_vtable::eval_trait_objects(len, cap, r, w), gold);
            assert_eq!(poll_fancy::raw_fn_vtable::eval_raw_ops_table(len, cap, r, w), gold);
            assert_eq!(poll_fancy::cursor_iter::eval_stateful_iter(len, cap, r, w), gold);
            assert_eq!(poll_fancy::demorgan_dual::eval_negative_strip(len, cap, r, w), gold);
            assert_eq!(poll_fancy::atomic_subbits::eval_flat_map_bits(len, cap, r, w), gold);
            assert_eq!(poll_fancy::c_shared_ffi::eval_extern_c_dylib(len, cap, r, w), gold);
        }
    }
}
