"""Hiperparametre ayarlı walk-forward: test ayına bakmadan parametre seçimi.

Her test ayı M için:
  1. Eğitim penceresi (etiketi M'den en az PURGE_DAYS önce biten haftalar) ikiye ayrılır:
     son VAL_WEEKS hafta iç doğrulama; ondan PURGE_DAYS + 7 gün önce biten haftalar iç eğitim.
  2. Her modelin parametre ızgarası iç eğitimde eğitilip iç doğrulamada PR-AUC ile karşılaştırılır.
  3. Seçilen parametrelerle model tüm eğitim penceresinde yeniden eğitilir (RF ve LightGBM
     isotonic kalibrasyonla) ve M ayında değerlendirilir. M ayı seçimde hiç kullanılmaz.

Modeller: rule (karşılaştırma), logreg_t, rf_t, lgbm_t. Önceki varsayılan Random Forest
(predictions.parquet, rf) aynı tabloda gösterilir.

Çıktı:  data/processed/predictions_tuned.parquet, data/processed/tuning_choices.csv, konsol özeti
Çalıştırma:  python src/tune_evaluate.py
"""
import itertools
import time
import warnings

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from config import PROCESSED_DIR
from train_evaluate import FIRST_TEST_MONTH, PURGE_DAYS, SEED, precision_recall_at_k, signed_log1p

warnings.filterwarnings("ignore")

OUT = PROCESSED_DIR / "predictions_tuned.parquet"
CHOICES = PROCESSED_DIR / "tuning_choices.csv"
VAL_WEEKS = 8

GRIDS = {
    "logreg_t": {"C": [0.01, 0.1, 1.0]},
    "rf_t": {"min_samples_leaf": [5, 20, 50, 100], "max_features": ["sqrt", 0.5]},
    "lgbm_t": {"num_leaves": [15, 31, 63], "min_child_samples": [20, 100]},
}


def build(name: str, params: dict, final: bool):
    if name == "logreg_t":
        return make_pipeline(SimpleImputer(strategy="median", add_indicator=True),
                             FunctionTransformer(signed_log1p), StandardScaler(),
                             LogisticRegression(class_weight="balanced", max_iter=2000, **params))
    if name == "rf_t":
        model = RandomForestClassifier(n_estimators=300 if final else 150, class_weight="balanced",
                                       n_jobs=-1, random_state=SEED, **params)
    else:
        model = LGBMClassifier(n_estimators=300, learning_rate=0.05, subsample=0.8, subsample_freq=1,
                               colsample_bytree=0.8, reg_lambda=1.0, random_state=SEED, n_jobs=-1,
                               verbose=-1, **params)
    return CalibratedClassifierCV(model, method="isotonic", cv=3) if final else model


def main() -> None:
    t0 = time.time()
    df = pd.read_parquet(PROCESSED_DIR / "features.parquet")
    df["week"] = pd.to_datetime(df.week)
    features = [c for c in df.columns if c not in ("week", "address", "label")]
    X, y = df[features], df.label
    label_end = df.week + pd.Timedelta(days=7 + PURGE_DAYS)

    preds, choices = [], []
    for m in pd.date_range(FIRST_TEST_MONTH, df.week.max(), freq="MS"):
        train = label_end <= m
        test = (df.week >= m) & (df.week < m + pd.offsets.MonthBegin(1))
        val_start = df.week[train].max() - pd.Timedelta(weeks=VAL_WEEKS - 1)
        inner_val = train & (df.week >= val_start)
        inner_train = label_end <= val_start

        out = df.loc[test, ["week", "address", "label", "cex_out_30d_ratio"]].copy()
        out["rule"] = out.cex_out_30d_ratio
        for name, grid in GRIDS.items():
            best, best_score = None, -1.0
            for combo in itertools.product(*grid.values()):
                params = dict(zip(grid, combo))
                model = build(name, params, final=False).fit(X[inner_train], y[inner_train])
                score = average_precision_score(y[inner_val], model.predict_proba(X[inner_val])[:, 1])
                if score > best_score:
                    best, best_score = params, score
            model = build(name, best, final=True).fit(X[train], y[train])
            out[name] = model.predict_proba(X[test])[:, 1]
            choices.append({"ay": f"{m:%Y-%m}", "model": name, **best, "ic_dogrulama_prauc": round(best_score, 3)})
        preds.append(out)
        print(f"  {m:%Y-%m}: iç eğitim {inner_train.sum():,}, iç doğrulama {inner_val.sum():,}, "
              f"test {test.sum():,}  [{time.time() - t0:.0f} sn]", flush=True)

    p = pd.concat(preds, ignore_index=True)
    old = pd.read_parquet(PROCESSED_DIR / "predictions.parquet")[["week", "address", "rf"]]
    p = p.merge(old, on=["week", "address"], how="left")
    p.to_parquet(OUT, index=False)
    pd.DataFrame(choices).to_csv(CHOICES, index=False)

    rows = []
    for model in ["rule", "rf", "logreg_t", "rf_t", "lgbm_t"]:
        k = precision_recall_at_k(p, model)
        rows.append({"model": model, "PR-AUC": average_precision_score(p.label, p[model]),
                     "Precision@50": k.precision.mean(), "Recall@50": k.recall.mean(),
                     "Beklenmedik Recall@50": k.recall_surprise.mean()})
    print("\n" + pd.DataFrame(rows).round(3).to_string(index=False))
    print("\nSeçilen parametreler (ay sayısı):")
    c = pd.DataFrame(choices)
    for name, grid in GRIDS.items():
        cols = list(grid)
        print(f"  {name}: " + ", ".join(f"{dict(zip(cols, k if isinstance(k, tuple) else (k,)))} ×{v}" for k, v in
                                        c[c.model == name].groupby(cols).size().sort_values(ascending=False).items()))
    print(f"\nToplam süre: {time.time() - t0:.0f} sn")


if __name__ == "__main__":
    main()
