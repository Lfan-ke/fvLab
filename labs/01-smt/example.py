"""Lab 01 worked examples (read-only reference). Run with: uv run python example.py"""

from __future__ import annotations

from z3 import (
    BitVec,
    BitVecVal,
    Bool,
    Not,
    Solver,
    UGT,
    ULE,
    ZeroExt,
    is_true,
    sat,
    unsat,
)


def example_0_find_sat() -> dict[str, int | bool]:
    """Toy 8-bit example: find a counterexample where a + b exceeds 255 while flag is False."""
    # 步骤 1：声明符号变量（它们只是 AST 占位符，此时还没有具体数值）
    a = BitVec("ex_a", 8)
    b = BitVec("ex_b", 8)
    flag = Bool("ex_flag")

    # 步骤 2：创建求解器，连续 add 的多条约束默认按逻辑“且”（And）同时成立
    solver = Solver()
    solver.add(Not(flag))  # 符号取反：必须用 Z3 的 Not，不要写 Python 原生 not
    solver.add(ULE(a, BitVecVal(200, 8)))  # 无符号 <=：BitVec 默认 <= 是有符号比较，无符号场景必须用 ULE
    # 先 ZeroExt(1, ...) 高位补 0 扩成 9 位再相加，防止 8 位加法按 256 回绕；再用 UGT 做无符号 >
    solver.add(UGT(ZeroExt(1, a) + ZeroExt(1, b), 255))

    # 步骤 3：调用 check() 真正开始求解；找反例时预期返回 sat（存在至少一组解）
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
    # 步骤 1：一个 64 位符号变量一次性代表全部 2^64 种可能输入
    x = BitVec("ex_x", 64)
    lhs = x ^ x  # 构造左侧符号表达式
    rhs = BitVecVal(0, 64)  # 构造 64 位定长常量 0

    # 步骤 2：反证法 - 不直接问“lhs == rhs 恒真吗”，而是问“是否存在某个 x 让两者不等？”
    solver = Solver()
    solver.add(lhs != rhs)
    result = solver.check()
    # 步骤 3：返回 unsat 代表数学上不存在任何反例，即原命题对全部 2^64 个输入无条件成立
    assert result == unsat
    return str(result)  # 返回字符串 "unsat"


if __name__ == "__main__":
    print("example_0_find_sat()   ->", example_0_find_sat())
    print("example_0_prove_unsat()->", example_0_prove_unsat())
