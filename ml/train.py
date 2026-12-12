"""Command-line / Colab version of the 報酬預測模型 page: the same steps, printed and saved.

    python ml/train.py --data data/rank_port_ml_lagclose10_2000-2023.pickle
    python ml/train.py --data ... --split-year 2018 --selector random_forest --k 15 --models Ridge 梯度提升

Outputs go to ml/output/: feature ranking, CV per fold, test scores, long-short monthly returns (CSV),
and charts (PNG) when matplotlib is installed.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from twstock import ml  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", help="pickle or CSV of the course dataset; leave out to use made-up data (pipeline test only)")
    ap.add_argument("--split-year", type=int, default=2018)
    ap.add_argument("--selector", choices=list(ml.SELECTORS), default="f_test")
    ap.add_argument("--k", type=int, default=20)
    ap.add_argument("--models", nargs="+", default=ml.MODEL_NAMES, choices=ml.MODEL_NAMES)
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--groups", type=int, default=10)
    ap.add_argument("--max-train-rows", type=int, default=200_000, help="0 = all rows")
    ap.add_argument("--out", default=str(ROOT / "ml" / "output"))
    a = ap.parse_args()

    if a.data:
        df = ml.load(a.data)
    else:
        print("!! No --data given: using made-up data (not real prices), only to test the pipeline.")
        df = ml.synthetic()
    print("Dataset:", ml.describe(df))

    cfg = ml.Config(split_year=a.split_year, selector=a.selector, k=min(a.k, len(ml.feature_columns(df))), models=a.models,
                    cv_splits=a.folds, groups=a.groups, max_train_rows=a.max_train_rows or None)
    res = ml.run(df, cfg, lambda f, t: print(f"[{f:4.0%}] {t}"))

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.width", 200)
    print("\nSelected features:", res.selected)
    res.ranking.to_csv(out / "feature_ranking.csv", index=False, encoding="utf-8-sig")
    cv = pd.concat([d.assign(model=n) for n, d in res.cv.items()], ignore_index=True)
    cv.to_csv(out / "cv_folds.csv", index=False, encoding="utf-8-sig")
    print("\nWalk-forward CV (mean of folds):")
    print(cv.groupby("model")[["R²", "MSE", "方向正確率", "IC"]].mean().round(4))
    print(f"\nTest set (years after {cfg.split_year}):")
    print(res.test.round(4).to_string(index=False))
    res.test.to_csv(out / "test_scores.csv", index=False, encoding="utf-8-sig")
    for n, bt in res.backtests.items():
        bt.to_csv(out / f"backtest_{n}.csv", encoding="utf-8-sig")
    best = res.test["模型"].iloc[0]
    print(f"\nBest model by test IC: {best}")
    print(pd.DataFrame({c: ml.portfolio_stats(res.backtests[best][c], res.scale) for c in res.backtests[best].columns}).T.round(4))

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.rcParams["axes.unicode_minus"] = False
        fig, ax = plt.subplots(1, 2, figsize=(13, 4.5))
        for n, bt in res.backtests.items():
            c = (1 + bt["多空"] / res.scale).cumprod()
            ax[0].plot(pd.to_datetime(c.index.astype(str), format="%Y%m"), c, label=n)
        ax[0].set_title("Long-short cumulative value")
        ax[0].legend(fontsize=8)
        g = res.groups[best] * 100 / res.scale
        ax[1].bar([f"G{i}" for i in g.index], g.values, color=["#22c55e" if v < 0 else "#ff4d4f" for v in g.values])
        ax[1].set_title(f"{best}: mean monthly return by predicted group (%)")
        fig.tight_layout()
        fig.savefig(out / "results.png", dpi=130)
        print("Saved", out / "results.png")
    except ImportError:
        pass
    print("Saved CSV files to", out)


if __name__ == "__main__":
    main()
