"""Sıkı sızıntı testi: adres sınıflandırmasını her test ayı için yeniden, yalnızca o tarihe kadar
bilinebilecek bilgiyle yapıp walk-forward'u tekrarlar.

Ana akışta (build_deposit_addresses, infer_exchange_wallets, build_address_registry) borsa
cüzdanları, yatırma adresleri ve adres kategorileri 2022–2024'ün tamamındaki davranışa ve
sonradan yapılan Arkham kontrollerine dayanıyor. Bu, modelin gördüğü özelliklere (borsa
akışları) ve balina evrenine geleceğe ait bilgi sokabilir. Burada her test ayı M için:

  Etiket kaynakları  Dune Spellbook adresleri yalnızca eklenme tarihleri (added_date) M'den önceyse;
                     Etherscan arşivi (Ekim 2023 anlık görüntüsü) yalnızca M ≥ 2023-10-01 ise;
                     elle yapılan Arkham/Etherscan kontrolleri (reference/address_overrides.csv) hiç.
  Davranışsal tespit iç cüzdan çıkarımı ve yatırma adresi kuralı yalnızca M'den önceki transferlerle
                     (aynı fonksiyonlar: infer_exchange_wallets, build_deposit_addresses).
  Evren ve özellikler balina evreni ve borsa akışı özellikleri bu "M'de bilinen" sınıflandırmayla.
  Hedef değişken     değişmez: borsaya transferin en doğru tanımı (tüm dönem bilgisi) kullanılır.
                     Sıkılaştırılan, modelin gördüğü şeylerdir; neyin "gerçek" olduğu değil.

Kontrat bilgisi (contract_addresses, contract_sighashes) zamandan bağımsız kabul edilir: bir kontrat
oluşturulmadan önce zincirde etkinliği olamaz.

Çıktı:  data/processed/predictions_strict.parquet, konsol: ana akışla karşılaştırma
Çalıştırma:  python src/strict_asof.py
"""
import json
import re
import time
import warnings

import duckdb
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score as ap

from build_address_registry import etherscan_category
from build_cex_labels import CATEGORIES, ETHERSCAN_FILE, load_etherscan
from build_deposit_addresses import detect_deposits
from build_features import compute_features
from build_labels import MIN_SHARE, MIN_USD, UNIVERSE_SIZE
from config import CEX_LABELS, PROCESSED_DIR, RAW_DIR
from infer_exchange_wallets import extended_labels, find_targets, infer_hot_cold
from train_evaluate import FIRST_TEST_MONTH, PURGE_DAYS, make_models, precision_recall_at_k

warnings.filterwarnings("ignore")

TRANSFERS = RAW_DIR / "link_transfers_2022_10_2024_12.parquet"
PRICES = RAW_DIR / "link_price_daily.parquet"
OUT = PROCESSED_DIR / "predictions_strict.parquet"
ZERO = "0x0000000000000000000000000000000000000000"
ETHERSCAN_SNAPSHOT = pd.Timestamp("2023-10-01")
LAST_LABELED_WEEK = pd.Timestamp("2024-12-23")
UNIVERSE_CATS = {"whale", "whale_proxy", "fund", "otc"}

DUNE_RE = re.compile(
    r"\(\s*(0x[0-9a-fA-F]{40})\s*,\s*'((?:[^']|'')*)'\s*,\s*'((?:[^']|'')*)'"
    r"\s*,\s*'(?:[^']|'')*'\s*,\s*date\s*'([0-9-]+)'\s*\)"
)


def dated_labels() -> pd.DataFrame:
    """Dune etiketleri eklenme tarihleriyle; Etherscan'den yalnızca Dune'da olmayanlar, anlık görüntü tarihiyle."""
    rows = [(a.lower(), ex.replace("''", "'"), lbl.replace("''", "'"), pd.Timestamp(d))
            for a, ex, lbl, d in DUNE_RE.findall((RAW_DIR / "dune_cex_evms_addresses.sql").read_text(encoding="utf-8"))]
    dune = pd.DataFrame(rows, columns=["address", "exchange", "label", "known_from"]).drop_duplicates("address")
    dune["source"] = "dune_spellbook"
    eth = load_etherscan(sorted(dune.exchange.unique()))
    eth = eth[~eth.address.isin(dune.address)].assign(known_from=ETHERSCAN_SNAPSHOT)
    out = pd.concat([dune, eth], ignore_index=True)
    category_of = {n: c for c, names in CATEGORIES.items() for n in names}
    out["category"] = out.exchange.map(category_of).fillna("exchange")
    return out


def truth_weekly_sent(con) -> None:
    """Hedef değişken için: her aday × hafta, borsaya (tüm dönem bilgisiyle) gönderilen LINK ve $."""
    con.execute(f"""
        CREATE TABLE ex_truth AS
        SELECT address FROM read_csv_auto('{CEX_LABELS}') WHERE category = 'exchange'
        UNION SELECT address FROM '{PROCESSED_DIR / 'deposit_addresses.parquet'}' WHERE category = 'exchange'
    """)
    con.execute(f"""
        CREATE TABLE sent_truth AS
        SELECT DATE_TRUNC('week', t.block_timestamp)::DATE AS week, t.from_address AS address,
               SUM(t.amount_raw / 1e18) AS sent_link, SUM(t.amount_raw / 1e18 * p.close) AS sent_usd
        FROM '{TRANSFERS}' t JOIN '{PRICES}' p ON p.date = t.block_timestamp::DATE
        WHERE t.to_address IN (SELECT address FROM ex_truth)
          AND t.from_address IN (SELECT DISTINCT address FROM wb)
        GROUP BY ALL
    """)


def registry_asof(con, month: pd.Timestamp, etherscan: dict, sighashes: pd.Series) -> pd.DataFrame:
    ext = con.sql("SELECT address, category FROM cex").df().drop_duplicates("address").set_index("address").category
    dep = set(r[0] for r in con.sql("SELECT address FROM deposit").fetchall())
    rows = []
    for a in con.sql("SELECT DISTINCT address FROM wb").df().address:
        if a in ext.index:
            cat = ext[a]
        elif a in dep:
            cat = "deposit"
        elif month >= ETHERSCAN_SNAPSHOT and a in etherscan and (c := etherscan_category(*etherscan[a])):
            cat = c
        elif a in sighashes.index:
            cat = "contract_other" if sighashes[a] > 0 else "whale_proxy"
        else:
            cat = "whale"
        rows.append((a, cat))
    reg = pd.DataFrame(rows, columns=["address", "category"])
    reg["in_universe"] = reg.category.isin(UNIVERSE_CATS)
    return reg


def main() -> None:
    t0 = time.time()
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.execute(f"CREATE TABLE wb AS SELECT * FROM '{PROCESSED_DIR / 'weekly_balances.parquet'}'")
    con.execute(f"CREATE TABLE contracts AS SELECT address FROM '{RAW_DIR / 'contract_addresses.parquet'}'")
    truth_weekly_sent(con)
    labels_all = dated_labels()
    etherscan = {a.lower(): (v.get("name") or "", v.get("labels", []))
                 for a, v in json.loads(ETHERSCAN_FILE.read_text(encoding="utf-8")).items()}
    sighashes = con.sql(f"SELECT address, len(ANY_VALUE(function_sighashes)) AS n FROM "
                        f"'{RAW_DIR / 'contract_sighashes.parquet'}' GROUP BY address").df().set_index("address").n
    full_reg = pd.read_parquet(PROCESSED_DIR / "address_registry.parquet").set_index("address")

    months = pd.date_range(FIRST_TEST_MONTH, LAST_LABELED_WEEK, freq="MS")
    preds, diag = [], []
    for m in months:
        cut = f"{m:%Y-%m-%d}"
        # --- 1. M'de bilinen etiketler ve M'den önceki transferler --------------------------
        known = labels_all[labels_all.known_from < m][["address", "exchange", "label", "source", "category"]]
        con.register("known_df", known)
        for tbl in ("t", "known", "targets", "hot", "ex_wallets", "cold", "cex", "deposit", "ex", "registry",
                    "obs", "features", "f_window", "f_last", "f_velocity", "stable_list", "f_stable", "f_market",
                    "f_bal", "ev"):
            con.execute(f"DROP TABLE IF EXISTS {tbl}")
        con.execute("CREATE TABLE known AS SELECT * FROM known_df")
        con.execute(f"""CREATE TABLE t AS
            SELECT block_timestamp AS ts, from_address AS src, to_address AS dst,
                   amount_raw / 1e18 AS amt, amount_raw / 1e18 AS amount
            FROM '{TRANSFERS}'
            WHERE block_timestamp < '{cut}' AND from_address <> '{ZERO}' AND to_address <> '{ZERO}'""")

        # --- 2. Davranışsal tespit (ana akışla aynı fonksiyonlar) ---------------------------
        find_targets(con)
        infer_hot_cold(con)
        con.execute("CREATE TABLE cex AS SELECT * FROM (" + extended_labels(con).sql_query() + ")")
        detect_deposits(con)
        con.execute("""CREATE TABLE ex AS
            SELECT address FROM cex WHERE category = 'exchange'
            UNION SELECT address FROM deposit WHERE category = 'exchange'""")

        # --- 3. Kategoriler ve balina evreni (M'de bilinenle) -------------------------------
        reg = registry_asof(con, m, etherscan, sighashes)
        con.register("reg_df", reg)
        con.execute("CREATE TABLE registry AS SELECT * FROM reg_df")
        end = m + pd.offsets.MonthBegin(1)
        con.execute(f"""
            CREATE TABLE obs AS
            WITH u AS (
                SELECT * FROM (
                    SELECT w.week, w.address, w.balance,
                           ROW_NUMBER() OVER (PARTITION BY w.week ORDER BY w.balance DESC) AS rank
                    FROM wb w JOIN registry r USING (address)
                    WHERE r.in_universe AND w.week < DATE '{end:%Y-%m-%d}' AND w.week <= DATE '{LAST_LABELED_WEEK:%Y-%m-%d}'
                ) WHERE rank <= {UNIVERSE_SIZE}
            )
            SELECT u.week, u.address, u.rank, u.balance,
                   (COALESCE(s.sent_link, 0) >= {MIN_SHARE} * u.balance AND COALESCE(s.sent_usd, 0) >= {MIN_USD})::INT AS label,
                   u.week::TIMESTAMPTZ AS w
            FROM u LEFT JOIN sent_truth s USING (week, address)
        """)

        # --- 4. Özellikler (aynı fonksiyon), eğitim ve test ---------------------------------
        compute_features(con, registry="registry")
        df = con.sql("SELECT * FROM features").df()
        df["week"] = pd.to_datetime(df.week)
        feats = [c for c in df.columns if c not in ("week", "address", "label")]
        train = df.week + pd.Timedelta(days=7 + PURGE_DAYS) <= m
        test = df.week >= m
        out = df.loc[test, ["week", "address", "label", "cex_out_30d_ratio"]].copy()
        out["rule"] = out.cex_out_30d_ratio
        model = make_models()["rf"].fit(df.loc[train, feats], df.label[train])
        out["rf"] = model.predict_proba(df.loc[test, feats])[:, 1]
        preds.append(out)

        n_dep = con.sql("SELECT COUNT(*) FROM deposit WHERE category = 'exchange'").fetchone()[0]
        u_test = set(out.address)
        diag.append({"ay": f"{m:%Y-%m}", "bilinen_etiket": len(known), "yatirma_adresi": n_dep,
                     "test_evreni_adres": len(u_test),
                     "tam_veride_evren_disi": sum(1 for a in u_test if a in full_reg.index and not full_reg.in_universe[a])})
        print(f"  {m:%Y-%m}: etiket {len(known):,}, yatırma adresi {n_dep:,}, eğitim {train.sum():,}, "
              f"test {test.sum():,} (pozitif {out.label.sum()})  [{time.time() - t0:.0f} sn]", flush=True)

    p = pd.concat(preds, ignore_index=True)
    p.to_parquet(OUT, index=False)
    d = pd.DataFrame(diag)

    base = pd.read_parquet(PROCESSED_DIR / "predictions.parquet")
    base["week"] = pd.to_datetime(base.week)
    rows = []
    for name, q in [("Ana akış (tüm dönem sınıflandırması)", base), ("Sıkı test (her ay o güne kadar bilinen)", p)]:
        for model in ("rule", "rf"):
            k = precision_recall_at_k(q, model)
            rows.append({"kurulum": name, "model": model, "gözlem": len(q), "pozitif": int(q.label.sum()),
                         "PR-AUC": ap(q.label, q[model]), "Precision@50": k.precision.mean(),
                         "Recall@50": k.recall.mean(), "Beklenmedik Recall@50": k.recall_surprise.mean()})
    print("\n" + pd.DataFrame(rows).round(3).to_string(index=False))

    rng = np.random.default_rng(42)
    weeks = p.week.unique()
    bw = {w: g for w, g in p.groupby("week")}
    boots = []
    for _ in range(1000):
        s = pd.concat([bw[w] for w in rng.choice(weeks, len(weeks))])
        boots.append((ap(s.label, s.rf), ap(s.label, s.rf) - ap(s.label, s.rule)))
    b = np.array(boots)
    print(f"\nSıkı test RF PR-AUC %95 GA: [{np.percentile(b[:, 0], 2.5):.3f}; {np.percentile(b[:, 0], 97.5):.3f}]"
          f" | RF − kural: {b[:, 1].mean():+.3f} [{np.percentile(b[:, 1], 2.5):+.3f}; {np.percentile(b[:, 1], 97.5):+.3f}]")
    print("\nAylık tanı:\n" + d.to_string(index=False))
    print(f"\nToplam süre: {time.time() - t0:.0f} sn")


if __name__ == "__main__":
    main()
