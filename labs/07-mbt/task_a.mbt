// 任务 A（第二部分）：基于源码内嵌契约证明任意容量环形缓冲读取永不触发数组越界。
// 本文件需完成：ring_read_at（A2）。

/// A2: 修复环形缓冲按逻辑偏移 idx 读取槽位的跨末尾折返缺陷，并通过 Why3 无界数组边界与后置条件证明。
///
/// 与阶段 3（Kani / CBMC）对比：
/// 有界模型检验必须把环形容量钉死为常数（如 PIPE_CAP = 4）才能逐拍展开；
/// 此处 buf.length() 是任意无界正整数 cap，Why3 会在 buf[phys] 处自动插入
/// `[@expl:index in array bounds] 0 <= phys < buf.length()` 验证条件。
///
/// 修复要求：
/// 先完成 specs.mbtp 中的 valid_ring_window（A1），再用 `rem = cap - head` 判断逻辑偏移 `idx` 是否跨过物理末尾：
/// - 未跨末尾（`idx < rem`）：物理槽位为 `head + idx`；
/// - 跨过末尾（`idx >= rem`）：折返至数组头部 `idx - rem`（等价于 `head + idx - cap`）。
pub fn ring_read_at(
  buf : FixedArray[Int],
  head : Int,
  len : Int,
  idx : Int,
) -> Int
where {
  proof_require: valid_ring_window(head, len, buf.length()) &&
    0 <= idx &&
    idx < len,
  proof_ensure: res => res == buf[ring_phys_slot(head, idx, buf.length())],
} {
  let cap = buf.length()
  // let _ = (cap, len)
  // BUG: 未处理跨末尾折返，当 head + idx >= cap 时直接触发数组越界且违背后置契约！
  // let phys = head + idx
  // buf[phys]

  let rem = cap - head
  let phys = if idx < rem {
    head + idx
  } else {
    idx - rem
  }
  buf[phys]

  // ===== HB 01 BEGIN =====
  // HB Hint（取模写法 `(head + idx) % cap`——在默认数学整数前奏下可直接证通，但注意 32 位机器字下若 `cap` 接近 `2^31` 会先触发 `head + idx` 溢出）：
  // let _ = (cap, len)
  // buf[(head + idx) % buf.length()]
  // ===== HB 01 END =====

  // ===== HB 02 BEGIN =====
  // HB Hint（硬件环形描述符常用的闭区间尾距写法 `tail_gap = cap - 1 - head`——同样全程减法移项，32 位机器字下零溢出）：
  // let _ = len
  // let tail_gap = cap - 1 - head
  // let phys = if idx <= tail_gap { head + idx } else { idx - tail_gap - 1 }
  // buf[phys]
  // ===== HB 02 END =====
}
