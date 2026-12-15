"""Streamlit panelinin kullandığı küçük özet tabloları app/data/ altına yazar.

Panel, ham veriye (yüzlerce MB, repoda tutulmaz) değil yalnızca bu dosyalara dayanır;
böylece Streamlit Community Cloud'da repodan doğrudan çalışabilir. Tüm skorlar
walk-forward'un örneklem dışı tahminleridir (Temmuz 2023 – Aralık 2024).

Çıktı (app/data/):
  scores.parquet    hafta × balina: risk skoru, sıra, bakiye, kategori, temel özellikler,
                    gerçekleşen borsa gönderimi
  shap.parquet      hafta × balina: özellik katkıları (src/shap_analysis.py --all-months)
  balances.parquet  skoru olan balinaların haftalık bakiye geçmişi
  weekly.parquet    hafta: LINK fiyatı, beklenen ve gerçekleşen gönderici sayısı, Precision@50

Çalıştırma:  python src/export_app_data.py
"""
import duckdb

from config import PROCESSED_DIR, RAW_DIR, ROOT

APP_DATA = ROOT / "app" / "data"
TOP_K = 50

KEY_FEATURES = ["dormancy_days", "days_since_cex_send", "cex_out_30d_ratio", "cex_in_30d_ratio",
                "stable_in_30d_ratio", "address_age_days", "counterparties_30d", "ret_30d"]


def main() -> None:
    APP_DATA.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"""
        CREATE TABLE scores AS
        SELECT p.week::DATE AS week, p.address, p.rf AS risk, l.rank, l.balance,
               l.balance * px.close AS balance_usd, r.category, r.name,
               l.label, l.cex_sent_link, l.cex_sent_usd,
               {", ".join(f"f.{c}" for c in KEY_FEATURES)}
        FROM '{PROCESSED_DIR / 'predictions.parquet'}' p
        JOIN '{PROCESSED_DIR / 'labels.parquet'}' l ON l.week = p.week::DATE AND l.address = p.address
        JOIN '{PROCESSED_DIR / 'features.parquet'}' f ON f.week = l.week AND f.address = l.address
        JOIN '{PROCESSED_DIR / 'address_registry.parquet'}' r ON r.address = p.address
        JOIN '{RAW_DIR / 'link_price_daily.parquet'}' px ON px.date = l.week - 1
    """)
    con.sql("SELECT * FROM scores ORDER BY week, risk DESC").write_parquet(str(APP_DATA / "scores.parquet"))

    shap_cols = [c for c in con.sql(f"DESCRIBE SELECT * FROM '{PROCESSED_DIR / 'shap_all.parquet'}'")
                 .df().column_name if c.startswith("shap_")]
    con.sql(f"""
        SELECT week::DATE AS week, address, {", ".join(f"{c}::FLOAT AS {c}" for c in shap_cols)}
        FROM '{PROCESSED_DIR / 'shap_all.parquet'}'
    """).write_parquet(str(APP_DATA / "shap.parquet"))

    con.sql(f"""
        SELECT w.week, w.address, w.balance::FLOAT AS balance
        FROM '{PROCESSED_DIR / 'weekly_balances.parquet'}' w
        WHERE w.address IN (SELECT DISTINCT address FROM scores)
        ORDER BY address, week
    """).write_parquet(str(APP_DATA / "balances.parquet"))

    con.sql(f"""
        WITH ranked AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY week ORDER BY risk DESC) AS risk_rank FROM scores
        )
        SELECT r.week, ANY_VALUE(px.close) AS link_close,
               SUM(r.risk) AS expected_senders, SUM(r.label) AS actual_senders,
               AVG(r.label) FILTER (r.risk_rank <= {TOP_K}) AS precision_at_50
        FROM ranked r JOIN '{RAW_DIR / 'link_price_daily.parquet'}' px ON px.date = r.week - 1
        GROUP BY r.week ORDER BY r.week
    """).write_parquet(str(APP_DATA / "weekly.parquet"))

    for f in sorted(APP_DATA.glob("*.parquet")):
        n = con.sql(f"SELECT COUNT(*) FROM '{f}'").fetchone()[0]
        print(f"{f.name:18s} {n:>9,} satır  {f.stat().st_size / 1024**2:5.1f} MB")


if __name__ == "__main__":
    main()
