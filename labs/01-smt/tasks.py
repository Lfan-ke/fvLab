"""Lab 01: Z3 bit-vector reasoning and equivalence checking tasks."""

from __future__ import annotations

from z3 import (
    And,
    BitVec,
    BitVecRef,
    BitVecVal,
    Bool,
    BoolRef,
    If,
    Not,
    Solver,
    UGT,
    ULE,
    ZeroExt,
    is_true,
    sat,
    unsat,
)

EBADF = 9
EFAULT = 14
EINVAL = 22
MAX_COPY_BYTES = 4096


# --- Worked Examples (reference only, run with `uv run python tasks.py`) ---


def example_0_find_sat() -> dict[str, int | bool]:
    """Toy 8-bit example: find a counterexample where a + b exceeds 255 while flag is False."""
    # 第一步：声明符号变量（它们只是 AST 占位符，此时还没有具体数值）
    a = BitVec("ex_a", 8)
    b = BitVec("ex_b", 8)
    flag = Bool("ex_flag")

    # 第二步：创建求解器，连续 add 的多条约束默认按逻辑“且”（And）同时成立
    solver = Solver()
    solver.add(Not(flag))  # 符号取反：必须用 Z3 的 Not，不要写 Python 原生 not
    solver.add(ULE(a, BitVecVal(200, 8)))  # 无符号 <=：BitVec 默认 <= 是有符号比较，无符号场景必须用 ULE
    # 先 ZeroExt(1, ...) 高位补 0 扩成 9 位再相加，防止 8 位加法按 256 回绕；再用 UGT 做无符号 >
    solver.add(UGT(ZeroExt(1, a) + ZeroExt(1, b), 255))

    # 第三步：调用 check() 真正开始求解；找反例时预期返回 sat（存在至少一组解）
    assert solver.check() == sat
    model = solver.model()  # 取出求解器找到的一组具体赋值
    return {
        # .as_long() 把 Z3 的位向量数值转成普通 Python int
        "a": model[a].as_long(),
        "b": model[b].as_long(),
        # evaluate(..., model_completion=True) 强制补全未约束变量，再用 is_true 安全转 Python bool（避免强转符号表达式报错）
        "flag": is_true(model.evaluate(flag, model_completion=True)),
    }


def example_0_prove_unsat() -> str:
    """Toy 64-bit example: prove x ^ x == 0 for all unsigned 64-bit values."""
    # 第一步：一个 64 位符号变量一次性代表全部 2^64 种可能输入
    x = BitVec("ex_x", 64)
    lhs = x ^ x  # 构造左侧符号表达式
    rhs = BitVecVal(0, 64)  # 构造 64 位定长常量 0

    # 第二步：反证法——不直接问“lhs == rhs 恒真吗”，而是问“是否存在某个 x 让两者不等？”
    solver = Solver()
    solver.add(lhs != rhs)
    result = solver.check()
    # 第三步：返回 unsat 代表数学上不存在任何反例，即原命题对全部 2^64 个输入无条件成立
    assert result == unsat
    return str(result)  # 返回字符串 "unsat"


# --- Tasks (严格 1 题 1 函数，只需补充下面 5 个函数) ---
# A1: task_a1_find_overflow
# A2: task_a2_prove_safe_check
# B : task_b_catch_middle_hole
# C1: task_c1_find_signalfd_priority_diff
# C2: task_c2_fix_and_prove_signalfd


def task_a1_find_overflow() -> dict[str, int]:
    """Find a 64-bit unsigned triple where naive offset+length <= buf_size overflows.

    Constraints:
    - offset, length, buf_size are BitVec(..., 64)
    - ULE(offset, buf_size) and ULE(length, buf_size)
    - naive check ULE(offset + length, buf_size) evaluates to True
    - true 65-bit sum ZeroExt(1, offset) + ZeroExt(1, length) > ZeroExt(1, buf_size)

    Return:
        {"offset": int, "length": int, "buf_size": int}
    """
    raise NotImplementedError("TODO: construct 64-bit BitVec overflow query in Z3")


def task_a2_prove_safe_check(
    offset: BitVecRef,
    length: BitVecRef,
    buf_size: BitVecRef,
) -> tuple[BoolRef, str]:
    """Write an overflow-free 64-bit unsigned bounds check AND prove it equivalent to 65-bit math.

    Steps inside this single function:
    1. Construct `safe_expr: BoolRef` using `(offset, length, buf_size)` with no wrapping addition.
    2. Use `Solver()` to ask whether `safe_expr != ULE(ZeroExt(1, offset) + ZeroExt(1, length), ZeroExt(1, buf_size))`.
    3. Return `(safe_expr, str(solver.check()))`, where the verdict must be `"unsat"`.
    """
    raise NotImplementedError("TODO: build safe_expr, prove equivalence with 65-bit sum, return (safe_expr, str(result))")


def ref_check(count: BitVecRef) -> BitVecRef:
    """Reference syscall length check: accept 0..=4096, otherwise return -EINVAL."""
    return If(ULE(count, MAX_COPY_BYTES), count, BitVecVal(-EINVAL, 64))


def buggy_check(count: BitVecRef) -> BitVecRef:
    """Adversarial check: passes common boundaries, fails only at an interior value."""
    return If(count == BitVecVal(137, 64), BitVecVal(-EINVAL, 64), ref_check(count))


def task_b_catch_middle_hole() -> int:
    """Find a 64-bit count where ref_check(count) != buggy_check(count)."""
    raise NotImplementedError("TODO: ask Z3 for count where ref_check != buggy_check and return int")


def linux_signalfd_write(
    fd_ok: BoolRef,
    ptr_ok: BoolRef,
    count: BitVecRef,
) -> BitVecRef:
    """Linux signalfd write error priority: check fd validity before returning -EINVAL."""
    del ptr_ok, count
    return If(Not(fd_ok), BitVecVal(-EBADF, 64), BitVecVal(-EINVAL, 64))


def target_signalfd_write(
    fd_ok: BoolRef,
    ptr_ok: BoolRef,
    count: BitVecRef,
) -> BitVecRef:
    """Buggy target priority: validates user pointer before rejecting non-writable signalfd."""
    return If(
        Not(fd_ok),
        BitVecVal(-EBADF, 64),
        If(And(Not(ptr_ok), UGT(count, 0)), BitVecVal(-EFAULT, 64), BitVecVal(-EINVAL, 64)),
    )


def task_c1_find_signalfd_priority_diff() -> dict[str, int | bool]:
    """Find an input triple where linux_signalfd_write != target_signalfd_write.

    Return:
        {"fd_ok": bool, "ptr_ok": bool, "count": int}
    """
    raise NotImplementedError("TODO: solve priority difference and return dict with fd_ok, ptr_ok, count")


def task_c2_fix_and_prove_signalfd(
    fd_ok: BoolRef,
    ptr_ok: BoolRef,
    count: BitVecRef,
) -> tuple[BitVecRef, str]:
    """Fix the signalfd errno-priority expression AND prove equivalence to Linux in one function.

    Steps inside this single function:
    1. Fix `fixed_expr` below so its observable errno priority matches `linux_signalfd_write`.
    2. Use `Solver()` to check `fixed_expr != linux_signalfd_write(fd_ok, ptr_ok, count)`.
    3. Return `(fixed_expr, str(solver.check()))`, where the verdict must be `"unsat"`.
    """
    fixed_expr = If(
        Not(fd_ok),
        BitVecVal(-EBADF, 64),
        If(And(Not(ptr_ok), UGT(count, 0)), BitVecVal(-EFAULT, 64), BitVecVal(-EINVAL, 64)),
    )
    del fixed_expr
    raise NotImplementedError("TODO: fix fixed_expr to match Linux and return (fixed_expr, str(result))")


if __name__ == "__main__":
    print("example_0_find_sat()   ->", example_0_find_sat())
    print("example_0_prove_unsat()->", example_0_prove_unsat())
