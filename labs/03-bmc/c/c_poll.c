/*
 * 跨语言 C 动态库实现（供 task_c.rs 第 25 号 extern "C" 方案与 Kani -Z c-ffi 联合验证）。
 * - 本机 cargo test：经 CMake 编译为平台原生动态链接库（Windows c_poll.dll / Linux libc_poll.so / macOS libc_poll.dylib）动态加载执行；
 * - Kani 形式化验证：经 goto-cc 编译为 GOTO 符号字节码库，与 Rust MIR 合并为同一组 SAT 公式完成跨语言等价证明。
 */

#include <stdint.h>

#if defined(_WIN32) || defined(__CYGWIN__)
#  define FVLAB_POLL_EXPORT __declspec(dllexport)
#elif defined(__GNUC__) || defined(__clang__)
#  define FVLAB_POLL_EXPORT __attribute__((visibility("default")))
#else
#  define FVLAB_POLL_EXPORT
#endif

enum {
    C_POLLIN     = 0x0001u,
    C_POLLOUT    = 0x0004u,
    C_POLLERR    = 0x0008u,
    C_POLLHUP    = 0x0010u,
    C_POLLRDNORM = 0x0040u,
    C_POLLWRNORM = 0x0100u
};

FVLAB_POLL_EXPORT uint16_t c_ffi_poll_mask(
    uint16_t len,
    uint16_t cap,
    uint8_t readers,
    uint8_t writers
) {
    /* 刻意采用无分支三元掩码与按位或组合，与 Rust 参考实现的 if 语句形成不同控制流 */
    uint16_t r_bits = (uint16_t)((len > 0u) ? (C_POLLIN | C_POLLRDNORM) : 0u);
    uint16_t h_bits = (uint16_t)((writers == 0u) ? C_POLLHUP : 0u);
    uint16_t w_bits = (uint16_t)((len < cap) ? (C_POLLOUT | C_POLLWRNORM) : 0u);
    uint16_t e_bits = (uint16_t)((readers == 0u) ? C_POLLERR : 0u);
    return (uint16_t)(r_bits | h_bits | w_bits | e_bits);
}
