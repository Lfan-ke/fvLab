/*
 * 阶段 3 只读 B1 验收桩（请勿修改本文件）。
 */

#include "task_b.c"

void verify_b1_entry(void) {
    struct c_ring r;
    uint8_t orig[C_RING_CAP];
    uint8_t src[C_RING_CAP];

    for (uint32_t i = 0u; i < C_RING_CAP; i++) {
        r.buf[i] = nondet_u8();
        src[i] = nondet_u8();
    }
    r.head = nondet_u32();
    r.len = nondet_u32();
    __CPROVER_assume(r.head < C_RING_CAP && r.len <= C_RING_CAP);

    uint32_t old_head = r.head;
    uint32_t old_len = r.len;
    for (uint32_t i = 0u; i < C_RING_CAP; i++) {
        if (i < old_len) {
            orig[i] = c_ring_at(&r, i);
        } else {
            orig[i] = 0u;
        }
    }

    uint32_t count = nondet_u32();
    uint32_t avail = C_RING_CAP - old_len;
    uint32_t expected = (count < avail) ? count : avail;

    uint32_t written = c_ring_write_batch(&r, src, count);
    assert(written == expected);
    assert(r.head == old_head);
    assert(r.len == old_len + written);

    for (uint32_t i = 0u; i < old_len; i++) {
        assert(c_ring_at(&r, i) == orig[i]);
    }
    for (uint32_t i = 0u; i < written; i++) {
        assert(c_ring_at(&r, old_len + i) == src[i]);
    }
}
