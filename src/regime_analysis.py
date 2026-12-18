"""Piyasa rejimine göre ayrıntılı analiz: tanıma duyarlılık ve küçük örneklem etkisi.

Sorular
  1. Rejim tanımı değiştiğinde (eşik, pencere, LINK yerine BTC) sonuçlar değişiyor mu?
  2. Rejimler arasındaki farklar istatistiksel olarak anlamlı mı, yoksa az sayıda haftadan mı geliyor?

Rejim tanımları (hafta başından önceki kapanış fiyatlarıyla; geleceğe bakmaz)
  LINK30_15   LINK 30 günlük getiri, ±%15 (ana tanım)
  LINK30_10   LINK 30 günlük getiri, ±%10
  LINK30_20   LINK 30 günlük getiri, ±%20
  LINK7_7     LINK 7 günlük getiri, ±%7
  BTC30_10    BTC 30 günlük getiri, ±%10 (piyasa geneli)

Ölçümler
  * Borsaya transfer oranı: 104 haftanın tümü (labels), rejim başına; yükseliş − düşüş farkı.
  * Model başarısı: 78 örneklem dışı hafta (predictions), rejim başına PR-AUC (rule, rf) ve
    Precision@50; rf − rule farkı.
  * Belirsizlik: haftalara göre blok bootstrap (N_BOOT), rejim içinde haftalar yeniden örneklenir.

Çıktı:  docs/rejim_analizi.md'de kullanılan tablolar (konsol)
Çalıştırma:  python src/regime_analysis.py
"""
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score as ap

from config import PROCESSED_DIR, RAW_DIR

N_BOOT = 1000
SEED = 42
REGIMES = ["düşüş", "yatay", "yükseliş"]


def weekly_returns() -> pd.DataFrame:
    def ret(asset: str, days: int) -> pd.Series:
        px = pd.read_parquet(RAW_DIR / f"{asset}_price_daily.parquet").set_index("date").close
        px.index = pd.to_datetime(px.index)
        return px / px.shift(days) - 1  # gün d'nin kapanışı / d - days

    weeks = pd.to_datetime(pd.read_parquet(PROCESSED_DIR / "labels.parquet", columns=["week"]).week.unique())
    prev = weeks - pd.Timedelta(days=1)  # hafta başından önceki günün kapanışı
    out = pd.DataFrame({"week": weeks})
    out["link30"] = ret("link", 30).reindex(prev).values
    out["link7"] = ret("link", 7).reindex(prev).values
    out["btc30"] = ret("btc", 30).reindex(prev).values
    return out


def classify(r: pd.Series, thr: float) -> pd.Series:
    return pd.cut(r, [-np.inf, -thr, thr, np.inf], labels=REGIMES)


DEFINITIONS = {
    "LINK30_15": ("link30", 0.15), "LINK30_10": ("link30", 0.10), "LINK30_20": ("link30", 0.20),
    "LINK7_7": ("link7", 0.07), "BTC30_10": ("btc30", 0.10),
}


def boot_ci(values: np.ndarray) -> str:
    lo, hi = np.nanpercentile(values, [2.5, 97.5])
    return f"[{lo:+.3f}; {hi:+.3f}]" if lo < 0 or hi < 0 else f"[{lo:.3f}; {hi:.3f}]"


def main() -> None:
    rng = np.random.default_rng(SEED)
    wr = weekly_returns()
    labels = pd.read_parquet(PROCESSED_DIR / "labels.parquet", columns=["week", "label"])
    labels["week"] = pd.to_datetime(labels.week)
    weekly_rate = labels.groupby("week").label.agg(["sum", "count"]).reset_index().merge(wr, on="week")

    preds = pd.read_parquet(PROCESSED_DIR / "predictions.parquet")
    preds["week"] = pd.to_datetime(preds.week)
    by_week = {w: g for w, g in preds.groupby("week")}
    p50 = {m: {w: g.nlargest(50, m).label.mean() for w, g in by_week.items()} for m in ("rule", "rf")}

    # 1) Borsaya transfer oranı, rejime göre (104 hafta)
    print("1) Borsaya transfer oranı (104 hafta), yükseliş − düşüş farkı ve bootstrap %95 GA")
    rows = []
    for name, (col, thr) in DEFINITIONS.items():
        d = weekly_rate.assign(regime=classify(weekly_rate[col], thr))
        row = {"tanım": name}
        for r in REGIMES:
            g = d[d.regime == r]
            row[f"{r}_hafta"] = len(g)
            row[f"{r}_%"] = 100 * g["sum"].sum() / g["count"].sum() if len(g) else np.nan
        up, down = d[d.regime == "yükseliş"], d[d.regime == "düşüş"]
        diffs = []
        for _ in range(N_BOOT):
            u = up.sample(len(up), replace=True, random_state=rng.integers(1e9))
            dn = down.sample(len(down), replace=True, random_state=rng.integers(1e9))
            diffs.append(100 * (u["sum"].sum() / u["count"].sum() - dn["sum"].sum() / dn["count"].sum()))
        row["fark_puan"] = row["yükseliş_%"] - row["düşüş_%"]
        row["fark_GA"] = boot_ci(np.array(diffs))
        rows.append(row)
    print(pd.DataFrame(rows).round(2).to_string(index=False))

    # 2) Model başarısı, rejime göre (78 örneklem dışı hafta)
    print("\n2) Model başarısı (78 test haftası): RF PR-AUC, RF − kural farkı, Precision@50; bootstrap %95 GA")
    pw = preds[["week"]].drop_duplicates().merge(wr, on="week")
    rows = []
    for name, (col, thr) in DEFINITIONS.items():
        reg = pw.assign(regime=classify(pw[col], thr)).set_index("week").regime
        for r in REGIMES:
            weeks = reg[reg == r].index.values
            if len(weeks) < 3:
                rows.append({"tanım": name, "rejim": r, "hafta": len(weeks)})
                continue
            d = pd.concat([by_week[w] for w in weeks])
            boot_rf, boot_diff = [], []
            for _ in range(N_BOOT):
                s = rng.choice(weeks, len(weeks), replace=True)
                b = pd.concat([by_week[w] for w in s])
                if b.label.sum() == 0:
                    continue
                a_rf, a_rule = ap(b.label, b.rf), ap(b.label, b.rule)
                boot_rf.append(a_rf); boot_diff.append(a_rf - a_rule)
            rows.append({
                "tanım": name, "rejim": r, "hafta": len(weeks), "pozitif": int(d.label.sum()),
                "PR-AUC_rf": ap(d.label, d.rf), "rf_GA": boot_ci(np.array(boot_rf)),
                "rf−kural": ap(d.label, d.rf) - ap(d.label, d.rule), "fark_GA": boot_ci(np.array(boot_diff)),
                "P@50_rf": np.mean([p50["rf"][w] for w in weeks]),
            })
    print(pd.DataFrame(rows).round(3).to_string(index=False))

    # 3) Küçük örneklem etkisi: ana tanımda rejim başına güven aralığı genişliği
    print("\n3) Ana tanımda (LINK30_15) RF PR-AUC güven aralığı genişliği, hafta sayısına göre")
    reg = pw.assign(regime=classify(pw.link30, 0.15)).set_index("week").regime
    for r in REGIMES:
        weeks = reg[reg == r].index.values
        boots = []
        for _ in range(N_BOOT):
            b = pd.concat([by_week[w] for w in rng.choice(weeks, len(weeks), replace=True)])
            if b.label.sum():
                boots.append(ap(b.label, b.rf))
        lo, hi = np.percentile(boots, [2.5, 97.5])
        print(f"  {r:9s} {len(weeks):3d} hafta  GA genişliği {hi - lo:.3f}")


if __name__ == "__main__":
    main()
