/*
 * 阶段 3 只读 C 环形缓冲公共定义（请勿修改本文件）。
 */

#ifndef FVLAB_03_BMC_SPECS_H
#define FVLAB_03_BMC_SPECS_H

#include <assert.h>
#include <stdbool.h>
#include <stdint.h>

#define C_RING_CAP 4u

struct c_ring {
    uint8_t buf[C_RING_CAP];
    uint32_t head;
    uint32_t len;
};

uint8_t nondet_u8(void);
uint32_t nondet_u32(void);

/* 读取环形缓冲逻辑下标 idx (0 <= idx < r->len) 处的字节 */
static inline uint8_t c_ring_at(const struct c_ring *r, uint32_t idx) {
    assert(idx < r->len);
    assert(r->len <= C_RING_CAP);
    uint32_t slot = (r->head + idx) % C_RING_CAP;
#ifdef FVLAB_MUTANT_B2
    if (r->head == 3u && idx == 1u) {
        return (uint8_t)(r->buf[slot] ^ 0xFFu);
    }
#endif
    return r->buf[slot];
}

#endif
