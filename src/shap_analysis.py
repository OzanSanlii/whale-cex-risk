"""SHAP ile model açıklaması: genel özellik önemi ve cüzdan bazında katkılar.

Random Forest, walk-forward'daki son test ayı (Aralık 2024) için kullanılan eğitim
kümesiyle yeniden eğitilir ve o ayın örneklem dışı tahminleri TreeExplainer ile açıklanır.
SHAP, kalibrasyon öncesi ormanın skorunu açıklar; isotonic kalibrasyon sıralamayı
değiştirmediği için özelliklerin katkı yönü ve sırası aynıdır.

--all-months ile her walk-forward test ayı kendi modeliyle (yalnızca o aydan önceki veriyle
eğitilmiş) açıklanır; Streamlit panelindeki cüzdan açıklamaları bu dosyadan gelir.

Çıktı:  data/processed/shap_2024_12.parquet  (Aralık 2024 balina-haftaları × özellik katkıları)
        data/processed/shap_all.parquet      (--all-months: tüm test ayları)
        konsol: genel önem sırası, katkı yönü, en riskli 3 balinanın açıklaması
Çalıştırma:  python src/shap_analysis.py [--all-months]
"""
import sys
import time

import numpy as np
import pandas as pd
import shap
from sklearn.ensemble import RandomForestClassifier

from config import PROCESSED_DIR
from train_evaluate import FIRST_TEST_MONTH, PURGE_DAYS, SEED

TEST_MONTH = pd.Timestamp("2024-12-01")
OUT = PROCESSED_DIR / "shap_2024_12.parquet"
OUT_ALL = PROCESSED_DIR / "shap_all.parquet"


def explain_month(df: pd.DataFrame, features: list[str], month: pd.Timestamp):
    """Ayın walk-forward modelini eğitir; test satırlarını ve SHAP katkılarını döndürür."""
    train = df[df.week + pd.Timedelta(days=7 + PURGE_DAYS) <= month]
    test = df[(df.week >= month) & (df.week < month + pd.offsets.MonthBegin(1))].reset_index(drop=True)
    rf = RandomForestClassifier(n_estimators=300, min_samples_leaf=20, max_features="sqrt",
                                class_weight="balanced", n_jobs=-1, random_state=SEED)
    rf.fit(train[features], train.label)

    sv = shap.TreeExplainer(rf).shap_values(test[features])
    sv = sv[:, :, 1] if sv.ndim == 3 else sv[1]  # pozitif sınıfın katkıları
    contrib = pd.DataFrame(sv, columns=features)
    out = pd.concat([test[["week", "address", "label"]], contrib.add_prefix("shap_")], axis=1)
    out["score"] = rf.predict_proba(test[features])[:, 1]
    return test, contrib, out


def all_months(df: pd.DataFrame, features: list[str]) -> None:
    t0, parts = time.time(), []
    for m in pd.date_range(FIRST_TEST_MONTH, df.week.max(), freq="MS"):
        parts.append(explain_month(df, features, m)[2])
        print(f"  {m:%Y-%m}: {len(parts[-1]):,} satır  [{time.time() - t0:.0f} sn]")
    pd.concat(parts, ignore_index=True).to_parquet(OUT_ALL, index=False)
    print(f"-> {OUT_ALL.name}")


def main() -> None:
    df = pd.read_parquet(PROCESSED_DIR / "features.parquet")
    df["week"] = pd.to_datetime(df.week)
    features = [c for c in df.columns if c not in ("week", "address", "label")]
    if "--all-months" in sys.argv:
        all_months(df, features)
        return

    test, contrib, out = explain_month(df, features, TEST_MONTH)
    out.to_parquet(OUT, index=False)

    # Genel önem: ortalama |SHAP|; yön: özellik değeri ile katkı arasındaki sıra korelasyonu
    imp = pd.DataFrame({
        "ort_abs_shap": contrib.abs().mean(),
        "yon": [pd.Series(test[f]).rank().corr(contrib[f].rank()) if test[f].nunique() > 1 else np.nan
                for f in features],
    }).sort_values("ort_abs_shap", ascending=False)
    imp["pay_%"] = 100 * imp.ort_abs_shap / imp.ort_abs_shap.sum()
    print(f"Aralık 2024: {len(test):,} balina-hafta, {test.label.sum()} pozitif\n")
    print("Genel özellik önemi (yön > 0: değer arttıkça risk artar)")
    print(imp.round(3).to_string())

    last_week = out.week.max()
    print(f"\n{last_week:%Y-%m-%d} haftasının en riskli 3 balinası ve en büyük 3 katkı:")
    for _, r in out[out.week == last_week].nlargest(3, "score").iterrows():
        top = r[[f"shap_{f}" for f in features]].astype(float).abs().nlargest(3).index
        why = ", ".join(f"{t[5:]}={test.loc[_, t[5:]]:.3g} ({r[t]:+.3f})" for t in top)
        print(f"  {r.address}  skor={r.score:.2f}  label={r.label}  <- {why}")


if __name__ == "__main__":
    main()
