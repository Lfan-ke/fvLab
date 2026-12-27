// 只读黑盒运行时测试：验证擦除契约后的 32 位机器整数编译产物在真实执行时的行为。

test "example_0_smoke" {
  assert_eq(@mbt.example_0_clamp_contract(120, 0, 100), 100)
  assert_eq(@mbt.example_0_clamp_contract(-5, 0, 100), 0)
  assert_eq(@mbt.example_0_countdown_rec(6), 0)
  assert_eq(@mbt.example_0_even_steps(9), 18)
}

test "verify_a2_ring_wrap_runtime" {
  let buf : FixedArray[Int] = [10, 20, 30, 40, 50]
  assert_eq(@mbt.ring_read_at(buf, 3, 4, 0), 40)
  assert_eq(@mbt.ring_read_at(buf, 3, 4, 1), 50)
  assert_eq(@mbt.ring_read_at(buf, 3, 4, 2), 10)
  assert_eq(@mbt.ring_read_at(buf, 3, 4, 3), 20)
}

test "verify_b_loops_runtime" {
  assert_eq(@mbt.sum_page_strides(0), 0)
  assert_eq(@mbt.sum_page_strides(100), 5050)
  let frames : FixedArray[Int] = [0, 7, 0, 3, 0, 9]
  assert_eq(@mbt.count_zero_slots(frames, 0), 0)
  assert_eq(@mbt.count_zero_slots(frames, 4), 2)
  assert_eq(@mbt.count_zero_slots(frames, 6), 3)
}

test "verify_c1_32bit_midpoint_runtime" {
  // 0x4000_0000 = 1073741824, 0x6000_0000 = 1610612736 -> 真实中点应为 0x5000_0000 = 1342177280
  // 若写成 (lo + hi) / 2，擦除契约后 32 位 Int 加法回绕为 -1610612736，除以 2 得到 -805306368！
  assert_eq(@mbt.midpoint_tcb_gap(1073741824, 1610612736), 1342177280)
  assert_eq(@mbt.midpoint_tcb_gap(0, 2147483647), 1073741823)
}

test "verify_c2_32bit_region_runtime" {
  // 0x5000_0000 = 1342177280, 0x6000_0000 = 1610612736
  // 1342177280 + 1342177280 > 1610612736，合法结果必须为 false；朴素加法会溢出成负数误判为 true！
  assert_eq(@mbt.region_within_limit(1342177280, 1342177280, 1610612736), false)
  assert_eq(@mbt.region_within_limit(536870912, 1073741824, 1610612736), true)
  assert_eq(@mbt.region_within_limit(0, 1610612737, 1610612736), false)
}
