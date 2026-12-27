// 任务 C：直击“编译期证明擦除”与“数学整数 vs 32 位机器整数”的可信计算基（TCB）裂缝。
// 本文件需完成：midpoint_tcb_gap（C1）、region_within_limit（C2）。

/// C1: 修复在默认数学无界整数证明下“全绿通过”、但在 32 位机器整数模型与真实执行中溢出的二分中点函数。
///
/// 信任链裂缝现场：
/// 1. 默认证明前奏（`prelude_proof`）把 `Int` 映射为 Why3 无界数学整数 `int`（`in_bounds` 恒为 `true`），
///    因此下面的 `(lo + hi) / 2` 在默认数学模型下会拿到 100% VALID 通过结论；
/// 2. 但 `moonc build` 编译正式代码时会把 `where` 契约彻底擦除，运行时 `Int` 是 32 位有符号补码机器字：
///    当 `lo = 1073741824`（`0x4000_0000`）、`hi = 1610612736`（`0x6000_0000`）时，
///    `lo + hi` 溢出回绕为负数 `-1610612736`，返回荒谬的负中点 `-805306368`；
/// 3. 验收脚本会同时挂载 32 位有界机器整数前奏（`prelude_proof_machine_int`，强制证明每步算术满足
///    `-0x8000_0000 <= x <= 0x7fff_ffff`）与真实 32 位运行时单测。请改写为零溢出的中点表达式。
pub fn midpoint_tcb_gap(lo : Int, hi : Int) -> Int
where {
  proof_require: 0 <= lo && lo <= hi,
  proof_ensure: res => lo <= res && res <= hi && res == lo + (hi - lo) / 2,
} {
  // BUG: 无界数学整数模型下证明假绿，32 位机器整数前奏与真实运行时均发生有符号加法溢出！
  lo + (hi - lo) / 2 // (lo + hi) / 2

  // ===== HB 01 BEGIN =====
  // HB Hint（Hacker's Delight §2-5 半和进位法——若把前置条件放宽到允许有符号负数 `lo < 0 < hi`，连 `hi - lo` 也会正溢出，
  // 而先各自折半再补双奇数进位的写法在整个 `[-2^31, 2^31 - 1]` 全有符号域内永远零溢出）：
  // let carry = if lo % 2 == 1 && hi % 2 == 1 { 1 } else { 0 }
  // lo / 2 + hi / 2 + carry
  // ===== HB 01 END =====
}

/// C2: 修复在默认数学整数证明下“全绿通过”、但在 32 位机器整数下因加法回绕导致越界放行的区间检查函数。
///
/// 信任链裂缝现场 2（对照阶段 1 的系统调用边界检查）：
/// 在 `0 <= offset`、`0 <= length`、`0 <= limit` 前提下，朴素写法 `offset + length <= limit`：
/// - 在无界数学整数前奏下与 `offset <= limit - length` 代数等价，默认证明直接亮绿灯；
/// - 但在 32 位有符号 `Int` 机器模型与擦除契约后的编译产物中，`0x5000_0000 + 0x5000_0000` 会溢出成
///   负数 `-1610612736 <= limit`，错误返回 `true` 放行越界访问！
///
/// 提示：因 `0 <= limit <= 0x7fff_ffff` 且 `0 <= length <= 0x7fff_ffff`，差值 `limit - length`
/// 恒落在 `[-0x7fff_ffff, 0x7fff_ffff]` 闭区间内，在 32 位有符号补码中天然不会下溢或上溢。
pub fn region_within_limit(offset : Int, length : Int, limit : Int) -> Bool
where {
  proof_require: 0 <= offset && 0 <= length && 0 <= limit,
  proof_ensure: ok => ok == (offset <= limit - length),
} {
  // BUG: 无界数学整数模型下证明假绿，32 位机器整数下 offset + length 溢出为负数导致边界绕过！
  offset <= limit - length // offset + length <= limit

  // ===== HB 01 BEGIN =====
  // HB Hint（衔接下一阶 Rust/Verus 无符号 `usize` 的先判后减标准式——有符号非负 `Int` 直接算 `limit - length` 不会下溢，
  // 但换成无符号 `UInt` / `usize` 时一旦 `length > limit` 就会无符号下溢，必须先以 `length > limit` 短路拦截）：
  // if length > limit {
  //   false
  // } else {
  //   offset <= limit - length
  // }
  // ===== HB 01 END =====
}
