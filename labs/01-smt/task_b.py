"""任务 B：捕获内部暗桩。本文件需完成：task_b_catch_middle_hole（B）。"""

from __future__ import annotations

from z3 import (
    BitVec,
    BitVecRef,
    BitVecVal,
    If,
    Solver,
    ULE,
    sat,
)

EINVAL = 22
MAX_COPY_BYTES = 4096


def ref_check(count: BitVecRef) -> BitVecRef:
    """Reference syscall length check: accept 0..=4096, otherwise return -EINVAL."""
    return If(ULE(count, MAX_COPY_BYTES), count, BitVecVal(-EINVAL, 64))


def buggy_check(count: BitVecRef) -> BitVecRef:
    """Adversarial check: passes common boundaries, fails only at an interior value."""
    return If(count == BitVecVal(137, 64), BitVecVal(-EINVAL, 64), ref_check(count))


def task_b_catch_middle_hole() -> int:
    """B: Find a 64-bit count where ref_check(count) != buggy_check(count)."""
    # raise NotImplementedError("TODO: ask Z3 for count where ref_check != buggy_check and return int")
    count = BitVec("count", 64)

    solver = Solver()
    solver.add(ref_check(count) != buggy_check(count))

    result = solver.check()
    assert result == sat, f"expected sat, got {result}"

    model = solver.model()
    return model.eval(count).as_long()
