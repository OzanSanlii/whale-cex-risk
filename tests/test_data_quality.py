"""Veri akışının ürettiği tablolar için kalite testleri.

Çalıştırma:  python -m pytest tests
Ham veri repoda olmadığı için, dosyası bulunmayan testler atlanır.
"""
import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from config import PROCESSED_DIR as P, RAW_DIR as R, ROOT  # noqa: E402

LINK_SUPPLY = 1_000_000_000
UNIVERSE_SIZE = 1_000


CON = duckdb.connect()
CON.execute("SET TimeZone = 'UTC'")  # veri UTC; yerel saat dilimi karşılaştırmaları bozmasın


def q(sql: str):
    return CON.sql(sql).fetchone()


def need(*paths: Path):
    missing = [p.name for p in paths if not p.exists()]
    if missing:
        pytest.skip(f"dosya yok: {', '.join(missing)}")


def test_opening_balances_equal_supply():
    f = R / "link_opening_balances_2022.parquet"
    need(f)
    total, negative = q(f"SELECT SUM(balance_raw) / 1e18, COUNT(*) FILTER (balance_raw <= 0) FROM '{f}'")
    assert abs(total - LINK_SUPPLY) < 1, "açılış bakiyelerinin toplamı LINK arzına eşit olmalı"
    assert negative == 0


def test_transfers_unique_and_in_period():
    f = R / "link_transfers_2022_10_2024_12.parquet"
    need(f)
    n, uniq, lo, hi = q(f"""SELECT COUNT(*), COUNT(DISTINCT (block_number, log_index)),
                               MIN(block_timestamp)::VARCHAR, MAX(block_timestamp)::VARCHAR FROM '{f}'""")
    assert n == uniq, "(block_number, log_index) tekil olmalı"
    assert str(lo) >= "2022-10-01" and str(hi) < "2025-01-01"


def test_weekly_balances_non_negative_and_complete():
    f = P / "weekly_balances.parquet"
    need(f)
    min_bal, weeks, per_addr = q(f"""SELECT MIN(balance), COUNT(DISTINCT week),
                                       MAX(n) - MIN(n) FROM (SELECT week, balance, COUNT(*) OVER (PARTITION BY address) AS n FROM '{f}')""")
    assert min_bal > -1e-6, "hiçbir bakiye negatif olmamalı"
    assert weeks == 105
    assert per_addr == 0, "her adres her hafta için bir satıra sahip olmalı"


def test_registry_universe_excludes_non_whales():
    f = P / "address_registry.parquet"
    need(f)
    bad = q(f"""SELECT COUNT(*) FROM '{f}' WHERE in_universe AND category NOT IN ('whale', 'whale_proxy', 'fund', 'otc')""")[0]
    assert bad == 0
    for cat in ("exchange", "deposit", "chainlink_reserve", "contract_other"):
        assert q(f"SELECT COUNT(*) FROM '{f}' WHERE category = '{cat}' AND in_universe")[0] == 0


def test_labels_shape_and_rate():
    f = P / "labels.parquet"
    need(f)
    per_week = q(f"SELECT MIN(n), MAX(n) FROM (SELECT COUNT(*) AS n FROM '{f}' GROUP BY week)")
    assert per_week == (UNIVERSE_SIZE, UNIVERSE_SIZE), "her hafta tam 1.000 balina olmalı"
    rate = q(f"SELECT AVG(label) FROM '{f}'")[0]
    assert 0.005 < rate < 0.05, f"pozitif oranı beklenen aralıkta değil: {rate:.4f}"


def test_features_aligned_and_finite():
    f, l = P / "features.parquet", P / "labels.parquet"
    need(f, l)
    assert q(f"SELECT COUNT(*) FROM '{f}'") == q(f"SELECT COUNT(*) FROM '{l}'")
    mismatch = q(f"""SELECT COUNT(*) FROM '{f}' x JOIN '{l}' y USING (week, address) WHERE x.label <> y.label""")[0]
    assert mismatch == 0, "özellik tablosundaki etiketler labels.parquet ile aynı olmalı"
    cols = [r[0] for r in CON.sql(f"DESCRIBE SELECT * FROM '{f}'").fetchall() if r[1] in ("DOUBLE", "FLOAT")]
    inf = q(f"SELECT {' + '.join(f'COUNT(*) FILTER (isinf({c}))' for c in cols)} FROM '{f}'")[0]
    assert inf == 0, "özelliklerde sonsuz değer olmamalı"


def test_features_use_only_past_data():
    """Sızıntı kontrolü: dormancy_days ≥ 1 olmalı (aynı gün veya sonrası kullanılmıyor) ve
    son 30 günde borsaya gönderim varsa days_since_cex_send ≤ 30 olmalı."""
    f = P / "features.parquet"
    need(f)
    assert q(f"SELECT MIN(dormancy_days), MIN(days_since_cex_send) FROM '{f}'") >= (1, 1)
    assert q(f"SELECT COUNT(*) FROM '{f}' WHERE cex_out_30d_ratio > 0 AND days_since_cex_send > 30")[0] == 0


def test_predictions_out_of_sample():
    p, l = P / "predictions.parquet", P / "labels.parquet"
    need(p, l)
    weeks, lo, hi, bad = q(f"""SELECT COUNT(DISTINCT week), MIN(rf), MAX(rf),
                                  COUNT(*) FILTER (week < '2023-07-01') FROM '{p}'""")
    assert weeks == 78 and bad == 0, "tahminler yalnızca test aylarını (Tem 2023 – Ara 2024) kapsamalı"
    assert 0 <= lo and hi <= 1


def test_app_data_matches_predictions():
    a, p = ROOT / "app" / "data" / "scores.parquet", P / "predictions.parquet"
    need(a, p)
    assert q(f"SELECT COUNT(*) FROM '{a}'") == q(f"SELECT COUNT(*) FROM '{p}'")
    diff = q(f"""SELECT MAX(ABS(a.risk - p.rf)) FROM '{a}' a JOIN '{p}' p
                ON a.address = p.address AND a.week = p.week::DATE""")[0]
    assert diff < 1e-9, "paneldeki risk skorları model tahminleriyle aynı olmalı"
