/*
 * 阶段 3 只读 C CBMC 参考示例（请勿修改本文件）。
 * 运行方式（Linux / macOS / WSL）：
 *   cbmc c/example.c --function example_0_cbmc_entry \
 *     --unwind 5 --unwinding-assertions \
 *     --bounds-check --pointer-check --unsigned-overflow-check
 */

#include <assert.h>
#include <stdint.h>

/*
 * 步骤 1：声明未定义的 nondet_* 函数。
 * 在 CBMC 中，以 nondet_ 开头且无函数体的声明，每次调用都会生成一个全新的全位宽符号值，
 * 作用等价于 Rust Kani 中的 `kani::any()`。
 */
uint8_t nondet_u8(void);
uint32_t nondet_u32(void);

/*
 * 待验证的 C 函数：对 4 字节缓冲区的前 n 项（n <= 4）与掩码 mask 做异或变换。
 * 循环最多迭代 4 次，因此命令行 `--unwind 5 --unwinding-assertions` 会在第 5 次确认循环必退出。
 */
void toy_xor_prefix(uint8_t buf[4], uint32_t n, uint8_t mask) {
    uint32_t limit = (n > 4u) ? 4u : n;
    for (uint32_t i = 0u; i < limit; i++) {
        buf[i] ^= mask;
    }
}

/*
 * 步骤 2：编写 CBMC 验证入口（通过 `--function example_0_cbmc_entry` 指定）。
 * 验证性质：对任意 4 字节数组、任意 n <= 4 与任意 mask，连续异或两次后数组逐字节完全还原。
 */
void example_0_cbmc_entry(void) {
    uint8_t orig[4];
    uint8_t work[4];
    for (uint32_t i = 0u; i < 4u; i++) {
        uint8_t b = nondet_u8();
        orig[i] = b;
        work[i] = b;
    }

    uint32_t n = nondet_u32();
    uint8_t mask = nondet_u8();

    /* 步骤 3：用 __CPROVER_assume 限定前置条件（等价于 kani::assume） */
    __CPROVER_assume(n <= 4u);

    /* 步骤 4：调用被测 C 函数并用标准 assert 断言对合还原性质 */
    toy_xor_prefix(work, n, mask);
    toy_xor_prefix(work, n, mask);

    for (uint32_t i = 0u; i < 4u; i++) {
        assert(work[i] == orig[i]);
    }
}
