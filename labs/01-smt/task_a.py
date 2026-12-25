"""任务 A：内存拷贝整数回绕。本文件需完成：task_a1_find_overflow（A1）、task_a2_prove_safe_check（A2）。"""

from __future__ import annotations

from z3 import (
    And,
    BitVec,
    BitVecRef,
    BoolRef,
    Solver,
    UGT,
    ULE,
    ZeroExt,
    sat,
    unsat,
)


def task_a1_find_overflow() -> dict[str, int]:
    """A1: Find a 64-bit unsigned triple where naive offset+length <= buf_size overflows.

    Constraints:
    - offset, length, buf_size are BitVec(..., 64)
    - ULE(offset, buf_size) and ULE(length, buf_size)
    - naive check ULE(offset + length, buf_size) evaluates to True
    - true 65-bit sum ZeroExt(1, offset) + ZeroExt(1, length) > ZeroExt(1, buf_size)

    Return:
        {"offset": int, "length": int, "buf_size": int}
    """
    offset = BitVec("offset", 64)
    length = BitVec("length", 64)
    buf_size = BitVec("buf_size", 64)

    solver = Solver()

    # ULE(offset, buf_size) and ULE(length, buf_size)
    solver.add(ULE(offset, buf_size))
    solver.add(ULE(length, buf_size))

    # naive check ULE(offset + length, buf_size) evaluates to True
    solver.add(ULE(offset + length, buf_size))

    # true 65-bit sum ZeroExt(1, offset) + ZeroExt(1, length) > ZeroExt(1, buf_size)
    solver.add(
        UGT(
            ZeroExt(1, offset) + ZeroExt(1, length),
            ZeroExt(1, buf_size),
        )
    )

    assert solver.check() == sat

    model = solver.model()

    return {
        "offset": model[offset].as_long(),
        "length": model[length].as_long(),
        "buf_size": model[buf_size].as_long(),
    }


def task_a2_prove_safe_check(
    offset: BitVecRef,
    length: BitVecRef,
    buf_size: BitVecRef,
) -> tuple[BoolRef, str]:
    """A2: Write an overflow-free 64-bit unsigned bounds check AND prove it matches 65-bit math.

    Steps inside this single function:
    1. Construct `safe_expr: BoolRef` using `(offset, length, buf_size)` with no wrapping addition.
    2. Use `Solver()` to ask whether `safe_expr != ULE(ZeroExt(1, offset) + ZeroExt(1, length), ZeroExt(1, buf_size))`.
    3. Return `(safe_expr, str(solver.check()))`, where the verdict must be `"unsat"`.
    """
    # raise NotImplementedError(
    #     "TODO: build safe_expr, prove equivalence with 65-bit sum, return (safe_expr, str(result))"
    # )
    safe_expr = And(
        ULE(offset, buf_size),
        ULE(length, buf_size - offset),
    )

    ref_expr = ULE(ZeroExt(1, offset) + ZeroExt(1, length), ZeroExt(1, buf_size))

    solver = Solver()
    solver.add(safe_expr != ref_expr)
    result = solver.check()

    return safe_expr, str(result)
