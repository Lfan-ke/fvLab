"""Independent checker for Lab 01 SMT tasks."""

from __future__ import annotations

import os
import sys
import time
from typing import Callable

from z3 import BitVec, BitVecRef, Bool, BoolRef, Solver, ULE, ZeroExt, unsat

import task_a
import task_b
import task_c

MASK64 = (1 << 64) - 1


def _check_a1() -> str:
    result = task_a.task_a1_find_overflow()
    if not isinstance(result, dict):
        return "FAIL: expected dict with offset, length, buf_size"
    for key in ("offset", "length", "buf_size"):
        if key not in result or not isinstance(result[key], int) or isinstance(result[key], bool):
            return f"FAIL: missing or non-int key {key!r}"
        if not (0 <= result[key] <= MASK64):
            return f"FAIL: {key}={result[key]} outside unsigned 64-bit range"
    offset = result["offset"]
    length = result["length"]
    buf_size = result["buf_size"]
    if not (offset <= buf_size and length <= buf_size):
        return "FAIL: precondition offset <= buf_size and length <= buf_size violated"
    if not (((offset + length) & MASK64) <= buf_size):
        return "FAIL: naive 64-bit check did not accept this input"
    if not (offset + length > buf_size):
        return "FAIL: true mathematical sum does not overflow buf_size"
    return f"PASS: offset={hex(offset)}, length={hex(length)}, buf_size={hex(buf_size)}"


def _check_a2() -> str:
    offset = BitVec("v_offset", 64)
    length = BitVec("v_length", 64)
    buf_size = BitVec("v_buf_size", 64)
    out = task_a.task_a2_prove_safe_check(offset, length, buf_size)
    if not isinstance(out, tuple) or len(out) != 2:
        return "FAIL: expected tuple (safe_expr: BoolRef, verdict: str)"
    candidate, verdict = out
    if not isinstance(candidate, BoolRef):
        return f"FAIL: expected BoolRef as first tuple item, got {type(candidate).__name__}"
    math_spec = ULE(ZeroExt(1, offset) + ZeroExt(1, length), ZeroExt(1, buf_size))
    solver = Solver()
    solver.add(candidate != math_spec)
    if solver.check() != unsat:
        model = solver.model()
        return f"FAIL: safe_expr differs from 65-bit spec on {model}"
    if verdict != "unsat":
        return f"FAIL: expected 'unsat', got {verdict!r}"
    return "PASS: proven equivalent to 65-bit math spec across all 2^192 triples (unsat)"


def _check_b() -> str:
    count = task_b.task_b_catch_middle_hole()
    if not isinstance(count, int) or isinstance(count, bool):
        return "FAIL: expected int counterexample"
    if not (0 <= count <= MASK64):
        return f"FAIL: count={count} outside unsigned 64-bit range"
    if count != 137:
        return f"FAIL: count={count} does not trigger the interior divergence"
    return "PASS: caught exact interior hole count=137"


def _check_c1() -> str:
    result = task_c.task_c1_find_signalfd_priority_diff()
    if not isinstance(result, dict):
        return "FAIL: expected dict with fd_ok, ptr_ok, count"
    for key in ("fd_ok", "ptr_ok"):
        if key not in result or not isinstance(result[key], bool):
            return f"FAIL: missing or non-bool key {key!r}"
    if "count" not in result or not isinstance(result["count"], int) or isinstance(result["count"], bool):
        return "FAIL: missing or non-int key 'count'"
    count = result["count"]
    if not (0 <= count <= MASK64):
        return f"FAIL: count={count} outside unsigned 64-bit range"
    fd_ok = Bool("v_fd_ok")
    ptr_ok = Bool("v_ptr_ok")
    cnt = BitVec("v_count", 64)
    solver = Solver()
    solver.add(fd_ok == result["fd_ok"], ptr_ok == result["ptr_ok"], cnt == count)
    solver.add(
        task_c.linux_signalfd_write(fd_ok, ptr_ok, cnt)
        != task_c.target_signalfd_write(fd_ok, ptr_ok, cnt)
    )
    if solver.check() == unsat:
        return f"FAIL: {result} yields the same errno on Linux and target"
    return f"PASS: fd_ok={result['fd_ok']}, ptr_ok={result['ptr_ok']}, count={count}"


def _check_c2() -> str:
    fd_ok = Bool("v2_fd_ok")
    ptr_ok = Bool("v2_ptr_ok")
    cnt = BitVec("v2_count", 64)
    out = task_c.task_c2_fix_and_prove_signalfd(fd_ok, ptr_ok, cnt)
    if not isinstance(out, tuple) or len(out) != 2:
        return "FAIL: expected tuple (fixed_expr: BitVecRef, verdict: str)"
    candidate, verdict = out
    if not isinstance(candidate, BitVecRef):
        return f"FAIL: expected BitVecRef as first tuple item, got {type(candidate).__name__}"
    solver = Solver()
    solver.add(task_c.linux_signalfd_write(fd_ok, ptr_ok, cnt) != candidate)
    if solver.check() != unsat:
        model = solver.model()
        return f"FAIL: fixed_expr still differs from Linux on {model}"
    if verdict != "unsat":
        return f"FAIL: expected 'unsat', got {verdict!r}"
    return "PASS: fixed_expr proven equivalent to Linux across all inputs (unsat)"


def main() -> int:
    checks: list[tuple[str, Callable[[], str]]] = [
        ("A1 find 64-bit wraparound overflow", _check_a1),
        ("A2 prove overflow-free bounds check", _check_a2),
        ("B  catch interior hole count==137", _check_b),
        ("C1 find signalfd priority mismatch", _check_c1),
        ("C2 prove fixed signalfd equivalence", _check_c2),
    ]
    raw_only = os.environ.get("FVLAB_ONLY_TARGETS", "").strip()
    if raw_only:
        wanted = {tok.strip().upper() for tok in raw_only.split(",") if tok.strip()}
        checks = [(n, fn) for n, fn in checks if n.split()[0].upper() in wanted]
    passed = 0
    for name, fn in checks:
        start = time.perf_counter()
        try:
            message = fn()
        except NotImplementedError as exc:
            print(f"[TODO] {name} -- {exc}")
            continue
        except Exception as exc:  # pragma: no cover - diagnostic output for learners
            print(f"[FAIL] {name} -- {type(exc).__name__}: {exc}")
            continue
        elapsed_ms = (time.perf_counter() - start) * 1000
        if message.startswith("PASS"):
            passed += 1
            print(f"[{message.split(':', 1)[0]}] {name} ({elapsed_ms:.1f} ms) -- {message.split(':', 1)[1].strip()}")
        else:
            print(f"[{message.split(':', 1)[0]}] {name} ({elapsed_ms:.1f} ms) -- {message.split(':', 1)[1].strip()}")
    print(f"\nSummary: {passed}/{len(checks)} passed")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
