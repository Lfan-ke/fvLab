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
    a = BitVec("ex_a", 8)
    b = BitVec("ex_b", 8)
    flag = Bool("ex_flag")

    solver = Solver()
    solver.add(Not(flag))
    solver.add(ULE(a, BitVecVal(200, 8)))
    solver.add(UGT(ZeroExt(1, a) + ZeroExt(1, b), 255))

    assert solver.check() == sat
    model = solver.model()
    return {
        "a": model[a].as_long(),
        "b": model[b].as_long(),
        "flag": is_true(model.evaluate(flag, model_completion=True)),
    }


def example_0_prove_unsat() -> str:
    """Toy 64-bit example: prove x ^ x == 0 for all unsigned 64-bit values."""
    x = BitVec("ex_x", 64)
    lhs = x ^ x
    rhs = BitVecVal(0, 64)

    solver = Solver()
    solver.add(lhs != rhs)
    result = solver.check()
    assert result == unsat
    return str(result)


# --- Tasks (edit only the 7 functions below) ---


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


def safe_bounds_check(
    offset: BitVecRef,
    length: BitVecRef,
    buf_size: BitVecRef,
) -> BoolRef:
    """Overflow-free 64-bit unsigned check for mathematical offset + length <= buf_size."""
    raise NotImplementedError("TODO: write overflow-free unsigned bounds check using ULE")


def task_a2_prove_safe_check() -> str:
    """Prove safe_bounds_check matches the 65-bit mathematical condition for all inputs.

    Ask Z3 whether safe_bounds_check(o, l, s) != ULE(ZeroExt(1, o) + ZeroExt(1, l), ZeroExt(1, s)).
    Return str(solver.check()), which must be "unsat".
    """
    raise NotImplementedError("TODO: prove equivalence with 65-bit sum and return str(solver.check())")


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


def fixed_signalfd_write(
    fd_ok: BoolRef,
    ptr_ok: BoolRef,
    count: BitVecRef,
) -> BitVecRef:
    """TODO: fix this function so its observable errno priority matches Linux."""
    return If(
        Not(fd_ok),
        BitVecVal(-EBADF, 64),
        If(And(Not(ptr_ok), UGT(count, 0)), BitVecVal(-EFAULT, 64), BitVecVal(-EINVAL, 64)),
    )


def task_c2_prove_fixed_signalfd_equiv() -> str:
    """Prove fixed_signalfd_write == linux_signalfd_write for all (fd_ok, ptr_ok, count).

    Return str(solver.check()), which must be "unsat".
    """
    raise NotImplementedError("TODO: prove fixed_signalfd_write matches Linux and return str(solver.check())")


if __name__ == "__main__":
    print("example_0_find_sat()   ->", example_0_find_sat())
    print("example_0_prove_unsat()->", example_0_prove_unsat())
