"""Zero-dependency Rustlings-style CLI runner for fvLab."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent

LABS: list[dict[str, Any]] = [
    {
        "id": "01-smt",
        "dir": "labs/01-smt",
        "tools": "Z3 + MoonBit v1.0-rc3",
        "dimension": "SMT bit-vector refutation & contract preview",
        "status": "OPEN",
        "prev": "Stage 0 (docs/intro.md & docs/landscape.md)",
        "goal": (
            "Use Z3 bit-vectors to catch 64-bit unsigned overflow, an interior "
            "hole hidden behind clean boundary values, and the signalfd write "
            "errno-priority mismatch without running a single kernel VM. "
            "Compare with idiomatic MoonBit v1.0-rc3 contracts in labs/01-smt/mbt/."
        ),
        "mbt_note": (
            "MoonBit extension lives in labs/01-smt/mbt/. Run `moon check` and "
            "`moon test` there, and inspect the generated Why3 .mlw file to "
            "preview Stage 07."
        ),
        "edit_files": [
            "labs/01-smt/task_a.py",
            "labs/01-smt/task_b.py",
            "labs/01-smt/task_c.py",
        ],
        "readonly_files": [
            "labs/01-smt/example.py",
            "labs/01-smt/verify.py",
            "labs/01-smt/mbt/lib.mbt",
        ],
        "targets": [
            ("A1", "labs/01-smt/task_a.py", "task_a1_find_overflow"),
            ("A2", "labs/01-smt/task_a.py", "task_a2_prove_safe_check"),
            ("B", "labs/01-smt/task_b.py", "task_b_catch_middle_hole"),
            ("C1", "labs/01-smt/task_c.py", "task_c1_find_signalfd_priority_diff"),
            ("C2", "labs/01-smt/task_c.py", "task_c2_fix_and_prove_signalfd"),
        ],
    },
    {
        "id": "02-pbt",
        "dir": "labs/02-pbt",
        "tools": "Proptest + Bolero + Miri",
        "dimension": "Property-based testing, unified harness & UB interpreter",
        "status": "OPEN",
        "prev": "01-smt (manual SMT formulas do not scale to complex parsers)",
        "goal": (
            "Generate structured inputs with shrinking (Proptest), write one "
            "portable harness (Bolero), and catch concrete unsafe Rust UB (Miri)."
        ),
        "mbt_note": "Pure Rust stage; MoonBit is intentionally omitted here.",
        "edit_files": [
            "labs/02-pbt/src/task_a.rs",
            "labs/02-pbt/src/task_b.rs",
            "labs/02-pbt/src/task_c.rs",
        ],
        "readonly_files": [
            "labs/02-pbt/src/example.rs",
            "labs/02-pbt/tests/verify.rs",
        ],
        "targets": [
            ("A1", "labs/02-pbt/src/task_a.rs", "decode_frame"),
            ("A2", "labs/02-pbt/src/task_a.rs", "prop_frame_roundtrip"),
            ("B1", "labs/02-pbt/src/task_b.rs", "align_range"),
            ("B2", "labs/02-pbt/src/task_b.rs", "bolero_align_range_invariants"),
            ("C1", "labs/02-pbt/src/task_c.rs", "read_u32_unaligned"),
            ("C2", "labs/02-pbt/src/task_c.rs", "swap_adjacent_in_slice"),
        ],
    },
    {
        "id": "03-bmc",
        "dir": "labs/03-bmc",
        "tools": "Kani + CBMC",
        "dimension": "Bit-precise bounded model checking",
        "status": "LOCKED",
        "prev": "02-pbt (random sampling still misses rare deep branches)",
        "goal": (
            "Feed C and Rust pipe ring-buffer code directly into bounded model "
            "checkers and observe both automatic counterexamples and unwinding "
            "depth false-greens."
        ),
        "mbt_note": "Compares C/Rust bounded unwinding against MoonBit contracts.",
    },
    {
        "id": "04-conc",
        "dir": "labs/04-conc",
        "tools": "Loom + Elle",
        "dimension": "Atomic memory-order interleavings & black-box history checks",
        "status": "LOCKED",
        "prev": "03-bmc (single-threaded BMC misses concurrent reorderings)",
        "goal": (
            "Exhaust C11 memory-order interleavings on small atomics (Loom) and "
            "detect anomalies solely from concurrent execution traces (Elle)."
        ),
        "mbt_note": "Focuses on concurrent observability beyond single-thread proofs.",
    },
    {
        "id": "05-dst",
        "dir": "labs/05-dst",
        "tools": "MadSim",
        "dimension": "Deterministic simulation testing & fault injection",
        "status": "LOCKED",
        "prev": "04-conc (real async networks & timers are non-deterministic)",
        "goal": (
            "Control scheduling, clock, drops, and partitions behind a single "
            "integer seed so elusive async bugs replay identically every run."
        ),
        "mbt_note": "Complements formal proofs with deterministic system simulation.",
    },
    {
        "id": "06-model",
        "dir": "labs/06-model",
        "tools": "TLA+ + Apalache + Quint + Stateright",
        "dimension": "Abstract protocol & Rust state-machine model checking",
        "status": "LOCKED",
        "prev": "05-dst (single seeds cannot prove absence of protocol deadlocks)",
        "goal": (
            "Compare explicit state enumeration (TLC, Stateright) against SMT "
            "symbolic checking (Apalache) on lost wakeups and lock-order deadlocks."
        ),
        "mbt_note": "Contrasts model-level invariants with code-level contracts.",
    },
    {
        "id": "07-mbt",
        "dir": "labs/07-mbt",
        "tools": "MoonBit v1.0-rc3 (moon prove)",
        "dimension": "Deductive contracts, Why3 .mlw & proof-erasure gap",
        "status": "LOCKED",
        "prev": "06-model (models drift away from actual compiled code)",
        "goal": (
            "Run full `moon prove` in WSL Ubuntu-26.04, read emitted Why3 .mlw "
            "verification conditions, and inspect the gap before unverified moonc."
        ),
        "mbt_note": "Primary MoonBit v1.0-rc3 deep-dive stage.",
    },
    {
        "id": "08-verus",
        "dir": "labs/08-verus",
        "tools": "Verus",
        "dimension": "Unbounded Hoare logic, Ghost state & frame conditions",
        "status": "LOCKED",
        "prev": "07-mbt (same proof-erasure architecture, now in Rust)",
        "goal": (
            "Prove unbounded binary search and ring buffers in Rust using "
            "invariants, decreases measures, ghost sequences, and frame discipline."
        ),
        "mbt_note": "Maps directly from MoonBit `where` clauses to Rust Verus.",
    },
    {
        "id": "09-lean",
        "dir": "labs/09-lean",
        "tools": "Lean 4",
        "dimension": "Dependent types & mini semantics-preserving compiler",
        "status": "LOCKED",
        "prev": "08-verus (SMT automation cannot easily express compiler proofs)",
        "goal": (
            "Build Vec a n and a tiny constant-folding compiler proved to "
            "preserve evaluation semantics via Curry-Howard."
        ),
        "mbt_note": "Prepares directly for Rattle's dependent-type proof kernel.",
    },
    {
        "id": "10-rattle",
        "dir": "labs/10-rattle",
        "tools": "anthropics/rattle",
        "dimension": "End-to-end verified MIR, AnTT, O3 backend & x86-model",
        "status": "LOCKED",
        "prev": "09-lean (source-level proofs still trust unverified backends)",
        "goal": (
            "Audit Rattle in four parts: Vec::at disassembly, MIR semantics, "
            "AnTT kernel, and self-verified O3 backend plus zlib asm fn TCB."
        ),
        "mbt_note": "Closes the blueprint-vs-construction gap highlighted in 01 & 07.",
    },
]

LAB_BY_ID = {item["id"]: item for item in LABS}

HINTS: dict[str, dict[str, tuple[str, str]]] = {
    "01-smt": {
        "a1": (
            "Create three 64-bit BitVec variables (`offset`, `length`, `buf_size`) "
            "and compare 64-bit `offset + length` against the 65-bit sum via "
            "`ZeroExt(1, ...)`.",
            "Remember Z3's `<=` on BitVec is SIGNED. Add `ULE(offset, buf_size)`, "
            "`ULE(length, buf_size)`, `ULE(offset + length, buf_size)`, and "
            "`UGT(ZeroExt(1, offset) + ZeroExt(1, length), ZeroExt(1, buf_size))`, "
            "then call `s.check() == sat` and read `s.model()[var].as_long()`.",
        ),
        "a2": (
            "Rewrite `offset + length <= buf_size` without performing any addition "
            "that can wrap modulo 2^64, then prove it matches the 65-bit math spec.",
            "Inside `task_a2_prove_safe_check(offset, length, buf_size)`, set "
            "`safe_expr = And(ULE(length, buf_size), ULE(offset, buf_size - length))`, "
            "add `safe_expr != ULE(ZeroExt(1, offset) + ZeroExt(1, length), ZeroExt(1, buf_size))` "
            "to `Solver()`, and return `(safe_expr, str(solver.check()))`.",
        ),
        "b": (
            "Ask Z3 for a single 64-bit `BitVec('count', 64)` where `ref_check(c)` "
            "and `buggy_check(c)` disagree.",
            "Add `s.add(ref_check(c) != buggy_check(c))`, assert `s.check() == sat`, "
            "and return `s.model()[c].as_long()`.",
        ),
        "c1": (
            "Create `Bool('fd_ok')`, `Bool('ptr_ok')`, and `BitVec('count', 64)`, "
            "then ask Z3 when `linux_signalfd_write` differs from `target_signalfd_write`.",
            "After `s.check() == sat`, avoid casting symbolic expressions with "
            "`bool(...)` (e.g. `bool(Bool('x'))` raises `Z3Exception`, and `m[fd_ok]` "
            "can be `None`); use `is_true(m.evaluate(fd_ok, model_completion=True))` "
            "for booleans and `m[count].as_long()` for `count`.",
        ),
        "c2": (
            "Inside `task_c2_fix_and_prove_signalfd(fd_ok, ptr_ok, count)`, fix "
            "`fixed_expr` so a non-writable signalfd returns `-EINVAL` before checking `ptr_ok`.",
            "Set `fixed_expr = If(Not(fd_ok), BitVecVal(-EBADF, 64), BitVecVal(-EINVAL, 64))`, "
            "ask `Solver()` whether `fixed_expr != linux_signalfd_write(fd_ok, ptr_ok, count)` "
            "is `unsat`, and return `(fixed_expr, str(solver.check()))`.",
        ),
        "mbt": (
            "Open `labs/01-smt/mbt/lib.mbt` and compare its `where { proof_require, proof_ensure }` "
            "contract against `task_a2_prove_safe_check` in `labs/01-smt/task_a.py`.",
            "Run `moon check` and `moon test` inside `labs/01-smt/mbt/`. Note that "
            "`moon 0.1.20261218` requires `moon.mod` (not `moon.mod.json`), and on "
            "Windows `moon prove` hits a known `\\\\?` path bug inside Why3 after "
            "generating `_build/verif/*.mlw`.",
        ),
    },
    "02-pbt": {
        "a1": (
            "`encode_frame` stores a little-endian `u16` length in `raw[1]` and `raw[2]`. "
            "Check exact length equality (`raw.len() != 3 + len`).",
            "Use `let len = u16::from_le_bytes([raw[1], raw[2]]) as usize;`, return "
            "`Err(FrameErr::LengthMismatch)` when `raw.len() != 3 + len`, and return "
            "`Ok((tag, raw[3..].to_vec()))`.",
        ),
        "a2": (
            "Inside `prop_frame_roundtrip`, call `encode_frame(tag, &payload)` and "
            "assert roundtrip equality plus trailing-byte and truncation rejections.",
            "Use `prop_assert_eq!(decode_frame(&encoded), Ok((tag, payload)))`. Push a "
            "byte onto a clone and assert `Err(FrameErr::LengthMismatch)`; pop a byte "
            "when `!payload.is_empty()` and assert `Err(FrameErr::LengthMismatch)`.",
        ),
        "b1": (
            "Validate `page_size.is_power_of_two()` and `len > 0` first, then replace "
            "`wrapping_add` with `checked_add` so overflow near `u64::MAX` returns `None`.",
            "Compute `let mask = page_size - 1;`, `let start = addr & !mask;`, "
            "`let end_raw = addr.checked_add(len)?;`, "
            "`let end = end_raw.checked_add(mask)? & !mask;`, then return `Some((start, end))`.",
        ),
        "b2": (
            "Call `bolero::check!().with_type::<AlignInput>().for_each(|inp| { ... })` "
            "with `let page_size = 1u64 << (inp.shift % 16);`.",
            "Match `align_range(inp.addr, inp.len, page_size)`: if `Some((start, end))`, "
            "assert `start % page_size == 0`, `end % page_size == 0`, `start <= inp.addr`, "
            "`end > start`, and `end - inp.addr >= inp.len`; if `inp.len == 0`, assert `res.is_none()`.",
        ),
        "c1": (
            "Run `python fvlab.py check 02-pbt` once BEFORE fixing to watch Miri catch "
            "alignment UB that native x86-64 `cargo test` may miss.",
            "Keep `offset.checked_add(4)?`, then replace `*(ptr as *const u32)` with "
            "`bytes.as_ptr().add(offset).cast::<u32>().read_unaligned()` (or safe "
            "`u32::from_le_bytes(bytes[offset..end].try_into().ok()?)`).",
        ),
        "c2": (
            "Never create two overlapping `&mut u64` references from the same `&mut [u64]`.",
            "After checking `let Some(next) = idx.checked_add(1)` and `next < slice.len()`, "
            "simply call `slice.swap(idx, next);` with zero `unsafe`.",
        ),
    },
}


def _find_uv() -> str | None:
    return shutil.which("uv")


def _find_moon() -> str | None:
    return shutil.which("moon")


def _is_01_smt_done() -> bool:
    verify_py = ROOT / "labs" / "01-smt" / "verify.py"
    if not verify_py.exists():
        return False
    uv = _find_uv()
    if not uv:
        return False
    proc = subprocess.run(
        [uv, "run", "--offline", "python", "verify.py"],
        cwd=verify_py.parent,
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0


def _find_def_line(path: Path, func_name: str) -> int | None:
    if not path.exists():
        return None
    py_pat = re.compile(rf"^def\s+{re.escape(func_name)}\s*\(")
    rs_pat = re.compile(rf"^\s*(?:pub(?:\([^)]*\))?\s+)?fn\s+{re.escape(func_name)}\s*(?:<[^>]*>)?\s*\(")
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if py_pat.match(line) or rs_pat.match(line):
            return lineno
    return None


def cmd_list(_args: argparse.Namespace) -> int:
    print("fvLab -- 10-Stage Progressive Formal Verification & Testing Curriculum")
    print("=" * 78)
    smt_done = _is_01_smt_done()
    for item in LABS:
        status = item["status"]
        if item["id"] == "01-smt" and smt_done:
            status = "DONE"
        print(
            f"[{status:<6}] {item['id']:<10} | {item['tools']:<32} | {item['dimension']}"
        )
    print("-" * 78)
    print(
        "Next step: python fvlab.py intro 01-smt  |  python fvlab.py primer 01-smt  "
        "|  python fvlab.py task 01-smt  |  python fvlab.py check 01-smt"
    )
    return 0


def cmd_intro(args: argparse.Namespace) -> int:
    item = LAB_BY_ID.get(args.lab)
    if not item:
        print(f"Unknown lab '{args.lab}'. Run `python fvlab.py list` to see valid IDs.")
        return 2
    print(f"Lab {item['id']} [{item['status']}]")
    print(f"  Tools     : {item['tools']}")
    print(f"  Dimension : {item['dimension']}")
    print(f"  From prev : {item['prev']}")
    print(f"  Goal      : {item['goal']}")
    print(f"  MoonBit   : {item['mbt_note']}")
    primer = ROOT / item["dir"] / "primer.md"
    if primer.exists():
        print(f"  Primer    : {primer}")
    guide = ROOT / item["dir"] / "guide.md"
    if guide.exists():
        print(f"  Guide     : {guide}")
    for rel in item.get("edit_files", []):
        print(f"  Edit file : {ROOT / rel}")
    print(f"  Next step : python fvlab.py task {item['id']}")
    return 0


def cmd_primer(args: argparse.Namespace) -> int:
    lab_id = args.lab or "01-smt"
    item = LAB_BY_ID.get(lab_id)
    if not item:
        print(f"Unknown lab '{lab_id}'. Run `python fvlab.py list` to see valid IDs.")
        return 2
    primer = ROOT / item["dir"] / "primer.md"
    if not primer.exists():
        print(f"No primer found yet for lab '{lab_id}' (expected at {primer}).")
        return 2
    text = primer.read_text(encoding="utf-8")
    if args.full:
        print(text)
        print("-" * 78)
        for rel in item.get("edit_files", []):
            print(f"Edit file : {ROOT / rel}")
        print(f"Next step : python fvlab.py task {lab_id}")
        return 0
    print(f"Primer for {lab_id}: {primer}")
    print("-" * 78)
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence and line.startswith("#"):
            print(line)
    print("-" * 78)
    for rel in item.get("edit_files", []):
        print(f"Edit file : {ROOT / rel}")
    print(f"Full text : python fvlab.py primer {lab_id} --full")
    print(f"Next step : python fvlab.py task {lab_id}")
    return 0


def cmd_task(args: argparse.Namespace) -> int:
    lab_id = args.lab or "01-smt"
    item = LAB_BY_ID.get(lab_id)
    if not item:
        print(f"Unknown lab '{lab_id}'. Run `python fvlab.py list` to see valid IDs.")
        return 2
    guide = ROOT / item["dir"] / "guide.md"
    if not guide.exists():
        print(f"No task guide found yet for lab '{lab_id}' (expected at {guide}).")
        return 2

    print(f"Task sheet for {lab_id} [{item['status']}]")
    print("=" * 78)
    edit_files = item.get("edit_files", [])
    if edit_files:
        for rel in edit_files:
            print(f"Edit file : {ROOT / rel}")
    targets = item.get("targets", [])
    if targets:
        print("Target functions:")
        for label, rel, func_name in targets:
            lineno = _find_def_line(ROOT / rel, func_name)
            loc = f"{rel}:{lineno}" if lineno is not None else rel
            print(f"  {label:<3} {func_name:<38} -> {loc}")
    readonly_files = item.get("readonly_files", [])
    if readonly_files:
        print("Read-only / observation files (do NOT edit):")
        for rel in readonly_files:
            print(f"  {ROOT / rel}")
    print("=" * 78)
    print(guide.read_text(encoding="utf-8"))
    print("-" * 78)
    print(f"Verify    : python fvlab.py check {lab_id}")
    return 0


def _check_01_smt() -> int:
    lab_dir = ROOT / "labs" / "01-smt"
    uv = _find_uv()
    if not uv:
        print("Error: `uv` not found on PATH. Install uv or run inside labs/01-smt/.venv.")
        return 2

    print("=== [1/2] Python Z3 tasks (labs/01-smt/verify.py) ===", flush=True)
    proc = subprocess.run([uv, "run", "python", "verify.py"], cwd=lab_dir)
    z3_rc = proc.returncode

    mbt_dir = lab_dir / "mbt"
    mbt_rc = 0
    if mbt_dir.exists():
        print("\n=== [2/2] MoonBit v1.0-rc3 extension (labs/01-smt/mbt) ===", flush=True)
        moon = _find_moon()
        if not moon:
            print("[SKIP] `moon` not found on PATH.")
        else:
            chk = subprocess.run([moon, "check"], cwd=mbt_dir)
            tst = subprocess.run([moon, "test"], cwd=mbt_dir)
            mbt_rc = 0 if (chk.returncode == 0 and tst.returncode == 0) else 1

            venv_z3 = lab_dir / ".venv" / "bin" / "z3.exe"
            if os.name == "nt" and venv_z3.exists():
                print(
                    "[INFO] Windows moon 0.1.20261218 `moon prove` generates Why3 .mlw "
                    "files but hits an upstream Why3 `\\\\?` path bug. See labs/01-smt/mbt/guide.md."
                )

    return 0 if (z3_rc == 0 and mbt_rc == 0) else 1


def _to_wsl_path(win_path: Path) -> str:
    resolved = win_path.resolve()
    drive = resolved.drive.rstrip(":").lower()
    tail = resolved.as_posix().split(":", 1)[1].lstrip("/")
    return f"/mnt/{drive}/{tail}"


def _check_02_pbt() -> int:
    lab_dir = ROOT / "labs" / "02-pbt"
    cargo = shutil.which("cargo")
    if not cargo:
        print("Error: `cargo` not found on PATH.")
        return 2

    print("=== [1/2] Native Rust tests (Proptest + Bolero + verify) ===", flush=True)
    native = subprocess.run([cargo, "test", "--no-fail-fast"], cwd=lab_dir)
    native_rc = native.returncode

    print("\n=== [2/2] WSL Ubuntu-26.04 Miri UB check ===", flush=True)
    wsl = shutil.which("wsl")
    if not wsl:
        print("[SKIP] `wsl` not found on PATH; run `cargo +nightly miri test --test verify` manually.")
        return 0 if native_rc == 0 else 1

    manifest_wsl = _to_wsl_path(lab_dir / "Cargo.toml")
    script = (
        'export PATH="$HOME/.cargo/bin:$PATH"; '
        f"cargo +nightly miri test --manifest-path '{manifest_wsl}' "
        "--target-dir /tmp/fvlab-02-pbt-miri --test verify && "
        f"cargo +nightly miri test --manifest-path '{manifest_wsl}' "
        "--target-dir /tmp/fvlab-02-pbt-miri --lib example_0_miri_safe_slice"
    )
    miri = subprocess.run([wsl, "-d", "Ubuntu-26.04", "--", "bash", "-lc", script])
    miri_rc = miri.returncode

    return 0 if (native_rc == 0 and miri_rc == 0) else 1


def cmd_check(args: argparse.Namespace) -> int:
    lab_id = args.lab or "01-smt"
    if lab_id == "01-smt":
        return _check_01_smt()
    if lab_id == "02-pbt":
        return _check_02_pbt()
    if lab_id in LAB_BY_ID:
        print(f"Lab '{lab_id}' is currently [LOCKED]. Finish current open stages first.")
        return 2
    print(f"Unknown lab '{lab_id}'. Run `python fvlab.py list` to see valid IDs.")
    return 2


def cmd_hint(args: argparse.Namespace) -> int:
    lab_hints = HINTS.get(args.lab)
    if not lab_hints:
        print(f"No hints registered for lab '{args.lab}'.")
        return 2
    task_key = args.task.lower()
    pair = lab_hints.get(task_key)
    if not pair:
        valid = ", ".join(sorted(lab_hints))
        print(f"Unknown task '{args.task}' for lab '{args.lab}'. Valid tasks: {valid}")
        return 2
    level = args.level
    idx = 0 if level == 1 else 1
    print(f"Hint [{args.lab} / {task_key}] (level {level}/2):")
    print(f"  {pair[idx]}")
    if level == 1:
        print(f"Need more? Run: python fvlab.py hint {args.lab} {task_key} --level 2")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fvlab",
        description="Progressive formal verification & testing lab runner.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List all 10 stages and current status.")
    p_list.set_defaults(func=cmd_list)

    p_intro = sub.add_parser("intro", help="Show stage goal, link, and MoonBit note.")
    p_intro.add_argument("lab", help="Stage ID, e.g. 01-smt")
    p_intro.set_defaults(func=cmd_intro)

    p_primer = sub.add_parser("primer", help="Show pre-lab primer outline (or --full text).")
    p_primer.add_argument("lab", nargs="?", default="01-smt", help="Default: 01-smt")
    p_primer.add_argument(
        "--full",
        action="store_true",
        help="Print the complete primer markdown instead of its outline.",
    )
    p_primer.set_defaults(func=cmd_primer)

    p_task = sub.add_parser(
        "task",
        aliases=["guide"],
        help="Show editable files, target function lines, and full task guide.",
    )
    p_task.add_argument("lab", nargs="?", default="01-smt", help="Default: 01-smt")
    p_task.set_defaults(func=cmd_task)

    p_check = sub.add_parser("check", help="Run verification checks for a stage.")
    p_check.add_argument("lab", nargs="?", default="01-smt", help="Default: 01-smt")
    p_check.set_defaults(func=cmd_check)

    p_hint = sub.add_parser("hint", help="Show tiered hint for a task.")
    p_hint.add_argument("lab", help="Stage ID, e.g. 01-smt")
    p_hint.add_argument("task", help="Task ID, e.g. a1, a2, b, c1, c2, mbt")
    p_hint.add_argument(
        "--level",
        type=int,
        choices=(1, 2),
        default=1,
        help="Hint depth: 1 (nudge) or 2 (concrete API guidance).",
    )
    p_hint.set_defaults(func=cmd_hint)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
