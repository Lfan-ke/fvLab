/*
 * 任务 B：用 CBMC 对 C 环形缓冲批量写入函数做位精确有界模型检验。
 * 本文件需完成：c_ring_write_batch（B1）、cbmc_harness_write_batch（B2）。
 */

#include "specs.h"

/*
 * B1: 修复 C 环形缓冲批量写入函数中的两处缺陷：
 * 1. `r->len + count > C_RING_CAP` 在 `count` 接近 UINT32_MAX（如 0xFFFFFFFF）时会发生 32 位无符号加法回绕，
 *    绕过截断并越界读取 `src`！应先算剩余空闲槽数 `avail = C_RING_CAP - r->len`，再把写入长度裁剪到 `avail`。
 * 2. 环形槽位掩码误写成了 `& C_RING_CAP`（`& 4` 会算出下标 4 触发 `r->buf[4]` 越界！），
 *    容量为 2 的幂时掩码应为 `& (C_RING_CAP - 1u)`（或 `% C_RING_CAP`）。
 *
 * 前置条件：调用方保证 `r != 0`、`src != 0`、`r->head < C_RING_CAP`、`r->len <= C_RING_CAP`，
 * 且 `src` 至少指向 `C_RING_CAP`（4）个可读字节。
 * 返回值：本次实际写入的字节数 `n`（`0 <= n <= C_RING_CAP - 旧 len`）。
 */
uint32_t c_ring_write_batch(struct c_ring *r, const uint8_t *src, uint32_t count) {
    uint32_t avail = C_RING_CAP - r->len;
    uint32_t n = count < avail ? count : avail;
    for (uint32_t i = 0u; i < n; i++)
    {
        uint32_t slot = (r->head + r->len + i) & (C_RING_CAP - 1u);
        r->buf[slot] = src[i];
    }
    r->len += n;
    return n;
}

/*
 * B2: 编写 CBMC 验证入口（验收将以 `--function cbmc_harness_write_batch --unwind 5 --unwinding-assertions` 运行）。
 *
 * 要求：
 * 1. 构造符号初始状态 `struct c_ring r`（用 `nondet_u8()` 填 `r.buf[0..4)`，用 `nondet_u32()` 填 `r.head` 与 `r.len`），
 *    并用 `__CPROVER_assume(r.head < C_RING_CAP && r.len <= C_RING_CAP);` 限定合法环形缓冲不变量；
 * 2. 构造 4 字节符号源数组 `uint8_t src[C_RING_CAP]`（每项 `nondet_u8()`）以及**不加范围限制**的 `uint32_t count = nondet_u32();`；
 * 3. 记录 `uint32_t old_len = r.len;`，调用 `uint32_t written = c_ring_write_batch(&r, src, count);`；
 * 4. 用 `assert(...)` 校验：
 *    - `written <= C_RING_CAP - old_len` 且 `r.len == old_len + written`；
 *    - 对 `0 <= i < written` 的每个字节，`c_ring_at(&r, old_len + i) == src[i]`。
 */
void cbmc_harness_write_batch(void) {
    // assert(0 && "FVLAB_TODO_B2: implement CBMC harness for c_ring_write_batch");
    struct c_ring r;
    for (uint32_t i = 0u; i < C_RING_CAP; i++)
    {
        r.buf[i] = nondet_u8();
    }
    r.head = nondet_u32();
    r.len = nondet_u32();
    __CPROVER_assume(r.head < C_RING_CAP && r.len <= C_RING_CAP);

    uint8_t src[C_RING_CAP];
    for (uint32_t i = 0u; i < C_RING_CAP; i++)
    {
        src[i] = nondet_u8();
    }
    uint32_t count = nondet_u32();

    uint32_t old_len = r.len;
    uint32_t written = c_ring_write_batch(&r, src, count);

    assert(written <= C_RING_CAP - old_len);
    assert(r.len == old_len + written);
    for (uint32_t i = 0u; i < written; i++)
    {
        assert(c_ring_at(&r, old_len + i) == src[i]);
    }
}
