"""任务 C：复现 signalfd 写错误优先序。本文件需完成：task_c1_find_signalfd_priority_diff（C1）、task_c2_fix_and_prove_signalfd（C2）。"""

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
    is_true,
    sat,
    unsat,
)

EBADF = 9
EFAULT = 14
EINVAL = 22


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
    """C1: Find an input triple where linux_signalfd_write != target_signalfd_write.

    Return:
        {"fd_ok": bool, "ptr_ok": bool, "count": int}
    """
    # raise NotImplementedError("TODO: solve priority difference and return dict with fd_ok, ptr_ok, count")
    fd_ok = Bool("fd_ok")
    ptr_ok = Bool("ptr_ok")
    count = BitVec("count", 64)

    solver = Solver()
    solver.add(
        linux_signalfd_write(fd_ok, ptr_ok, count)
        != target_signalfd_write(fd_ok, ptr_ok, count)
    )

    result = solver.check()
    assert result == sat

    model = solver.model()
    return {
        "fd_ok": is_true(model.eval(fd_ok)),
        "ptr_ok": is_true(model.eval(ptr_ok)),
        "count": model.eval(count).as_long(),
    }


def task_c2_fix_and_prove_signalfd(
    fd_ok: BoolRef,
    ptr_ok: BoolRef,
    count: BitVecRef,
) -> tuple[BitVecRef, str]:
    """C2: Fix the signalfd errno-priority expression AND prove equivalence to Linux in one function.

    Steps inside this single function:
    1. Fix `fixed_expr` below so its observable errno priority matches `linux_signalfd_write`.
    2. Use `Solver()` to check `fixed_expr != linux_signalfd_write(fd_ok, ptr_ok, count)`.
    3. Return `(fixed_expr, str(solver.check()))`, where the verdict must be `"unsat"`.
    """
    fixed_expr = If(
        Not(fd_ok),
        BitVecVal(-EBADF, 64),
        # If(And(Not(ptr_ok), UGT(count, 0)), BitVecVal(-EFAULT, 64), BitVecVal(-EINVAL, 64)),
        BitVecVal(-EINVAL, 64),
    )
    # del fixed_expr
    # raise NotImplementedError("TODO: fix fixed_expr to match Linux and return (fixed_expr, str(result))")
    solver = Solver()
    solver.add(fixed_expr != linux_signalfd_write(fd_ok, ptr_ok, count))
    result = solver.check()

    return fixed_expr, str(result)
