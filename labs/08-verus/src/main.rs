//! 只读入口文件：串联 Verus 静态证明模块，并在擦除幽灵代码后编译执行原生机器码与内嵌汇编核验。

pub mod example;
pub mod specs;
pub mod task_a;
pub mod task_b;
pub mod task_c;

fn main() {
    let mode = std::env::args().nth(1).unwrap_or_else(|| "ALL".to_string());
    let run_all = mode == "ALL";

    if run_all || mode == "EXAMPLE" {
        assert_eq!(example::example_0_clamp_u64(150, 10, 100), 100);
        let mut c = example::CounterWithTag {
            count: 7,
            owner_tag: 0xABCD,
        };
        example::example_0_bump_counter_framed(&mut c);
        assert_eq!(c.count, 8);
        assert_eq!(c.owner_tag, 0xABCD);
        assert_eq!(example::example_0_even_steps(12), 24);
    }

    if run_all || mode == "A2" {
        let sorted = [10u64, 20, 35, 50, 80, 130];
        assert_eq!(
            task_a::binary_search_u64(&sorted, 35),
            Some(2),
            "RUNTIME_FAIL_A2: binary_search_u64 failed on hit"
        );
        assert_eq!(
            task_a::binary_search_u64(&sorted, 36),
            None,
            "RUNTIME_FAIL_A2: binary_search_u64 failed on miss"
        );
    }

    if run_all || mode == "B1" || mode == "B2" {
        let mut ring = specs::KernelRing {
            buf: vec![0, 0, 0],
            head: 2,
            len: 0,
            cap: 3,
            quota_tag: 0xCAFE_BABE_1234_5678,
        };
        assert!(
            task_b::ring_push(&mut ring, 0xA1),
            "RUNTIME_FAIL_B1: first ring_push failed"
        );
        assert!(
            task_b::ring_push(&mut ring, 0xB2),
            "RUNTIME_FAIL_B1: wrapped ring_push failed"
        );
        if run_all || mode == "B2" {
            assert_eq!(
                task_b::ring_pop(&mut ring),
                Some(0xA1),
                "RUNTIME_FAIL_B2: first ring_pop mismatch"
            );
            assert_eq!(
                task_b::ring_pop(&mut ring),
                Some(0xB2),
                "RUNTIME_FAIL_B2: wrapped ring_pop mismatch"
            );
            assert_eq!(
                ring.quota_tag, 0xCAFE_BABE_1234_5678,
                "RUNTIME_FAIL_B2: quota_tag clobbered"
            );
        }
    }

    if run_all || mode == "C1" {
        assert_eq!(
            task_c::arch_align_down_4k_asm(0x1800),
            0x1000,
            "RUNTIME_FAIL_C1: inline asm inside #[verifier::external_body] masked 2KB (-2048) instead of 4KB (-4096)!"
        );
        assert_eq!(
            task_c::arch_align_down_4k_asm(0xFFFF_FFFF_FFFF_FABC),
            0xFFFF_FFFF_FFFF_F000,
            "RUNTIME_FAIL_C1: high 64-bit address 4KB alignment failed"
        );
    }

    if run_all || mode == "C2" {
        assert_eq!(
            task_c::split_va_4k(0x7FFF_1234_5678),
            (0x7FFF_1234_5000, 0x678),
            "RUNTIME_FAIL_C2: split_va_4k failed to decompose virtual address"
        );
    }

    println!("FVLAB_VERUS_NATIVE_RUNTIME_OK ({mode})");
}
