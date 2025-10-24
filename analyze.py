#!/usr/bin/env python3
import sys
import argparse
import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import List, Tuple, Optional, Dict


# ================= 辅助：读数据 & 基础量 =================
def load_trades(csv_path: str, has_header: bool = False) -> pd.DataFrame:
    if has_header:
        df = pd.read_csv(csv_path)
        df = df.iloc[:, :3].copy()
        df.columns = ["pool", "x", "y"]
    else:
        df = pd.read_csv(csv_path, header=None)
        df = df.iloc[:, :3].copy()
        df.columns = ["pool", "x", "y"]
    df["x"] = pd.to_numeric(df["x"], errors="coerce")
    df["y"] = pd.to_numeric(df["y"], errors="coerce")
    pool = df["pool"].value_counts().idxmax()
    df = (
        df[df["pool"] == pool]
        .dropna(subset=["x", "y"])
        .sort_values("x")
        .reset_index(drop=True)
    )
    return df


# ================= 拟合的 AMM 家族 =================
@dataclass
class FitResult:
    model: str
    params: Dict[str, float]
    sse: float
    rmse: float
    r2: float


def fit_quad(x: np.ndarray, y: np.ndarray) -> FitResult:
    # y = a x^2 + b x + c
    a, b, c = np.polyfit(x, y, deg=2)
    yhat = a * x**2 + b * x + c
    sse = float(np.sum((y - yhat) ** 2))
    rmse = float(np.sqrt(sse / len(x)))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1 - sse / ss_tot if ss_tot > 0 else 0.0
    return FitResult(
        "QUAD", {"a": float(a), "b": float(b), "c": float(c)}, sse, rmse, r2
    )


def fit_cp_vr(x: np.ndarray, y: np.ndarray, Y0_grid: int = 200) -> FitResult:
    """
    CP + Virtual Reserves： y = Y0 - k/(X0 + x)
    线性化：1/(Y0 - y) = (X0 + x)/k = (1/k) x + (X0/k)
    给定 Y0，回归 z~x 得到 a=1/k, b=X0/k -> k=1/a, X0=b*k
    """
    y_max = float(np.max(y))
    Y0s = np.linspace(y_max * 1.02, y_max * 2.0, Y0_grid)
    best: Optional[FitResult] = None
    for Y0 in Y0s:
        denom = Y0 - y
        if np.any(denom <= 0):
            continue
        z = 1.0 / denom
        A = np.vstack([x, np.ones_like(x)]).T
        a, b = np.linalg.lstsq(A, z, rcond=None)[0]
        if a <= 0:
            continue
        k = 1.0 / a
        X0 = b * k
        if not (np.isfinite(k) and np.isfinite(X0) and k > 0):
            continue
        yhat = Y0 - k / (X0 + x)
        sse = float(np.sum((y - yhat) ** 2))
        rmse = float(np.sqrt(sse / len(x)))
        ss_tot = float(np.sum((y - np.mean(y)) ** 2))
        r2 = 1 - sse / ss_tot if ss_tot > 0 else 0.0
        cand = FitResult(
            "CP-VR", {"Y0": float(Y0), "X0": float(X0), "k": float(k)}, sse, rmse, r2
        )
        if best is None or cand.sse < best.sse:
            best = cand
    if best is None:
        best = FitResult(
            "CP-VR", {"Y0": np.nan, "X0": np.nan, "k": np.nan}, np.inf, np.inf, 0.0
        )
    return best


# ================= DP 精确分段（以二次拟合SSE为准） =================
def _segment_sse_quadratic(x: np.ndarray, y: np.ndarray) -> float:
    a, b, c = np.polyfit(x, y, deg=2)
    yhat = a * x**2 + b * x + c
    return float(np.sum((y - yhat) ** 2))


def segment_by_dp(
    x: np.ndarray,
    y: np.ndarray,
    min_points: int = 40,
    target_k: Optional[int] = None,
    penalty: Optional[float] = None,
    max_k: int = 6,
) -> List[Tuple[int, int]]:
    """
    返回精确分段索引列表 [(a,b), ...] 表示 [a,b) 半开区间（用于 df.iloc[a:b]）
    两种用法：
      - 固定段数：target_k（优先级更高）
      - 自动段数：penalty（最小化 总SSE + penalty * 段数），段数上限 max_k
    """
    n = len(x)
    if target_k is None and penalty is None:
        raise ValueError("target_k 或 penalty 至少给一个")
    if n < 2 * min_points:
        raise ValueError("样本太少，无法分段（至少保证 2 * min_points）")

    # 预计算所有合法子段的 SSE
    sse_cache: Dict[Tuple[int, int], float] = {}
    for i in range(n):
        for j in range(i + min_points, n + 1):
            sse_cache[(i, j)] = _segment_sse_quadratic(x[i:j], y[i:j])

    def dp_for_k(K: int):
        dp = [np.inf] * (n + 1)
        prev = [-1] * (n + 1)
        dp[0] = 0.0
        for _ in range(K):
            new_dp = [np.inf] * (n + 1)
            new_prev = [-1] * (n + 1)
            for j in range(min_points, n + 1):
                i_min = 0
                i_max = j - min_points
                best_val = np.inf
                best_i = -1
                for i in range(i_min, i_max + 1):
                    if dp[i] == np.inf:
                        continue
                    sse = sse_cache.get((i, j), np.inf)
                    val = dp[i] + sse
                    if val < best_val:
                        best_val = val
                        best_i = i
                new_dp[j] = best_val
                new_prev[j] = best_i
            dp, prev = new_dp, new_prev
        if prev[n] == -1:
            return np.inf, []
        cuts: List[Tuple[int, int]] = []
        j = n
        for _ in range(K):
            i = prev[j]
            cuts.append((i, j))
            j = i
        cuts.reverse()
        return dp[n], cuts

    if target_k is not None:
        total_sse, cuts = dp_for_k(target_k)
        if not cuts:
            raise RuntimeError("DP 分段失败，请调整 min_points/target_k")
        return cuts

    best_cost, best_cuts = np.inf, None
    for K in range(1, max_k + 1):
        total_sse, cuts = dp_for_k(K)
        if not cuts:
            continue
        cost = total_sse + penalty * K  # type: ignore[arg-type]
        if cost < best_cost:
            best_cost, best_cuts = cost, cuts
    if best_cuts is None:
        raise RuntimeError("DP+penalty 没有找到可行分段；调小 min_points 或增大 max_k")
    return best_cuts


# ================= 主流程：精确分段 + 每段拟合 =================
def precise_segment_and_fit(
    df: pd.DataFrame,
    min_points: int = 60,
    target_k: Optional[int] = 2,
    penalty: Optional[float] = None,
    max_k: int = 6,
    y0_grid: int = 200,
) -> pd.DataFrame:
    x = df["x"].to_numpy(float)
    y = df["y"].to_numpy(float)
    segs = segment_by_dp(
        x, y, min_points=min_points, target_k=target_k, penalty=penalty, max_k=max_k
    )
    n = len(x)
    all_segs = []
    cursor = 0
    for a, b in segs:
        if a > cursor:
            all_segs.append((cursor, a))  # 前缀缺口
        all_segs.append((a, b))
        cursor = b
    if cursor < n:
        all_segs.append((cursor, n))  # 后缀缺口
    segs = all_segs
    print("Segments (DP):", segs)

    rows = []
    for seg_idx, (a, b) in enumerate(segs):
        xi, yi = x[a:b], y[a:b]
        quad = fit_quad(xi, yi)
        cpvr = fit_cp_vr(xi, yi, Y0_grid=y0_grid)
        mean_y = float(np.mean(yi))
        rows.append(
            {
                "seg_idx": seg_idx,
                "a_idx": a,
                "b_idx": b,
                "x_start": float(xi[0]),
                "x_end": float(xi[-1]),
                # QUAD
                "model_best": "QUAD" if quad.sse <= cpvr.sse else "CP-VR",
                "quad_a": quad.params["a"],
                "quad_b": quad.params["b"],
                "quad_c": quad.params["c"],
                "quad_sse": quad.sse,
                "quad_rmse": quad.rmse,
                "quad_r2": quad.r2,
                "quad_rel_rmse": quad.rmse / max(1e-12, mean_y),
                # CP-VR
                "cpvr_Y0": cpvr.params.get("Y0", np.nan),
                "cpvr_X0": cpvr.params.get("X0", np.nan),
                "cpvr_k": cpvr.params.get("k", np.nan),
                "cpvr_sse": cpvr.sse,
                "cpvr_rmse": cpvr.rmse,
                "cpvr_r2": cpvr.r2,
                "cpvr_rel_rmse": cpvr.rmse / max(1e-12, mean_y),
            }
        )

        # 控制台简报
        print(f"\n[Seg {seg_idx}  {a}:{b})  n={len(xi)}  x∈[{xi[0]:.4f},{xi[-1]:.4f}]")
        print(
            f"  QUAD  -> RMSE={quad.rmse:.6f} (rel={rows[-1]['quad_rel_rmse']*100:.6f}%), "
            f"R2={quad.r2:.8f}, SSE={quad.sse:.8f}, params={{'a':{quad.params['a']:.6e},'b':{quad.params['b']:.6f},'c':{quad.params['c']:.6f}}}"
        )
        if np.isfinite(cpvr.sse):
            print(
                f"  CP-VR -> RMSE={cpvr.rmse:.6f} (rel={rows[-1]['cpvr_rel_rmse']*100:.6f}%), "
                f"R2={cpvr.r2:.8f}, SSE={cpvr.sse:.2f}, params={{'Y0':{cpvr.params.get('Y0', np.nan):.6f},'X0':{cpvr.params.get('X0', np.nan):.6f},'k':{cpvr.params.get('k', np.nan):.6f}}}"
            )
        else:
            print("  CP-VR -> infeasible")

    return pd.DataFrame(rows)


# ================= CLI =================
def parse_args(argv: List[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="DP 精确分段 + 每段 AMM 拟合")
    p.add_argument("csv", help="数据文件（无表头：pool,x,y）")
    p.add_argument("--has-header", action="store_true", help="CSV 有表头")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--k", type=int, help="固定段数（target_k）")
    group.add_argument("--penalty", type=float, help="自动段数的罚项（越大段数越少）")
    p.add_argument("--min-points", type=int, default=60, help="每段最少点数（默认 60）")
    p.add_argument("--max-k", type=int, default=6, help="自动段数上限（默认 6）")
    p.add_argument(
        "--y0-grid", type=int, default=200, help="CP-VR Y0 搜索点数（默认 200）"
    )
    p.add_argument("--out", default="segment_fits.csv", help="结果导出 CSV 文件名")
    return p.parse_args(argv)


def main(argv: List[str]) -> None:
    args = parse_args(argv)
    df = load_trades(args.csv, has_header=args.has_header)
    results_df = precise_segment_and_fit(
        df,
        min_points=args.min_points,
        target_k=args.k if args.k is not None else None,
        penalty=args.penalty if args.penalty is not None else None,
        max_k=args.max_k,
        y0_grid=args.y0_grid,
    )
    results_df.to_csv(args.out, index=False)
    print(f"\nSaved per-segment fit metrics → {args.out}")


if __name__ == "__main__":
    main(sys.argv[1:])
