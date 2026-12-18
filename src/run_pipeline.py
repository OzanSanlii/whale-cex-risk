"""Tüm veri akışını doğru sırayla çalıştırır.

Her adımın çıktı dosyaları tanımlıdır; çıktıları zaten var olan adımlar atlanır (--force ile
yerel adımlar yeniden çalıştırılır). BigQuery kotası harcayan adımlar, çıktıları eksik olsa
bile yalnızca --allow-bigquery verildiğinde çalışır ve --force'tan etkilenmez: ham veriyi
yeniden çekmek ~555 GB kotaya mal olur (ana akış ~513 GB + DEX pilotu ~42 GB).

Çalıştırma:
  python src/run_pipeline.py                  # eksik yerel adımları çalıştır
  python src/run_pipeline.py --force          # tüm yerel adımları yeniden çalıştır
  python src/run_pipeline.py --from build_labels --force   # bir adımdan itibaren
  python src/run_pipeline.py --list           # adımları ve durumlarını göster
"""
import argparse
import subprocess
import sys
import time
from dataclasses import dataclass

from config import PROCESSED_DIR as P, RAW_DIR as R, ROOT

PY = sys.executable
SRC = ROOT / "src"
APP = ROOT / "app" / "data"


@dataclass
class Step:
    name: str
    args: list[str]
    outputs: list
    bigquery: bool = False
    note: str = ""
    always: bool = False  # çıktı dosyası olmayan (yalnızca konsola yazan) adımlar


STEPS = [
    Step("cex_labels", ["build_cex_labels.py"], [R / "cex_labels.csv"],
         note="Dune + Etherscan borsa etiketleri"),
    Step("bq_opening_balances", ["extract.py", "01_opening_balances.sql", "link_opening_balances_2022",
                                 "--cutoff", "2023-01-01", "--max-gb", "210"],
         [R / "link_opening_balances_2022.parquet"], bigquery=True, note="~203 GB"),
    Step("bq_transfers", ["extract.py", "02_token_transfers.sql", "link_transfers_2022_10_2024_12",
                          "--start", "2022-10-01", "--end", "2025-01-01", "--max-gb", "190"],
         [R / "link_transfers_2022_10_2024_12.parquet"], bigquery=True, note="~181 GB"),
    Step("weekly_balances", ["build_weekly_balances.py"], [P / "weekly_balances.parquet"]),
    Step("sweep_targets", ["infer_exchange_wallets.py"], [P / "sweep_targets_unlabeled.csv"],
         note="kontrat listesi yoksa yalnızca toplama noktalarını yazar"),
    Step("bq_contracts", ["flag_contracts.py", "--max-gb", "6"], [R / "contract_addresses.parquet"],
         bigquery=True, note="~4,5 GB"),
    Step("bq_sighashes", ["extract.py", "05_contract_sighashes.sql", "contract_sighashes", "--max-gb", "7"],
         [R / "contract_sighashes.parquet"], bigquery=True, note="~6,4 GB"),
    Step("exchange_wallets", ["infer_exchange_wallets.py"], [P / "cex_labels_extended.csv"]),
    Step("deposit_addresses", ["build_deposit_addresses.py"], [P / "deposit_addresses.parquet"]),
    Step("address_registry", ["build_address_registry.py"], [P / "address_registry.parquet"]),
    Step("prices_link", ["fetch_prices.py"], [R / "link_price_daily.parquet"], note="Binance, ücretsiz"),
    Step("prices_eth", ["fetch_prices.py", "ETHUSDT"], [R / "eth_price_daily.parquet"], note="Binance, ücretsiz"),
    Step("prices_btc", ["fetch_prices.py", "BTCUSDT"], [R / "btc_price_daily.parquet"], note="Binance, ücretsiz"),
    Step("labels", ["build_labels.py"], [P / "labels.parquet"]),
    Step("bq_stablecoins", ["extract.py", "03_stablecoin_inflows.sql", "stablecoin_inflows_2022_12_2024_12",
                            "--start", "2022-12-01", "--end", "2025-01-01", "--max-gb", "120"],
         [R / "stablecoin_inflows_2022_12_2024_12.parquet"], bigquery=True, note="~113 GB"),
    Step("features", ["build_features.py"], [P / "features.parquet"]),
    Step("train_evaluate", ["train_evaluate.py"], [P / "predictions.parquet"]),
    Step("bootstrap", ["bootstrap_ci.py"], [], always=True, note="yalnızca konsol çıktısı"),
    Step("shap", ["shap_analysis.py"], [P / "shap_2024_12.parquet"]),
    Step("shap_all", ["shap_analysis.py", "--all-months"], [P / "shap_all.parquet"]),
    Step("price_impact", ["price_impact.py"], [], always=True, note="yalnızca konsol çıktısı"),
    Step("app_data", ["export_app_data.py"], [APP / "scores.parquet", APP / "shap.parquet",
                                              APP / "balances.parquet", APP / "weekly.parquet"]),
    # Ek analizler (docs/rejim_analizi.md, docs/siki_sizinti_testi.md, docs/dex_pilotu.md)
    Step("regime", ["regime_analysis.py"], [], always=True, note="yalnızca konsol çıktısı"),
    Step("strict_asof", ["strict_asof.py"], [P / "predictions_strict.parquet"], note="~9 dk"),
    *[Step(f"bq_{step}", ["extract.py", sql, name, "--start", "2024-03-01", "--end", "2024-04-01",
                          "--max-gb", gb], [R / f"{name}.parquet"], bigquery=True, note=note)
      for step, sql, name, gb, note in [
          ("pilot_link", "06_whale_link_outflows.sql", "pilot_link_out_2024_03", "15", "~10 GB"),
          ("pilot_value", "07_whale_value_inflows.sql", "pilot_value_in_2024_03", "15", "~8 GB"),
          ("pilot_eth", "08_whale_eth_inflows.sql", "pilot_eth_in_2024_03", "40", "~25 GB")]],
    Step("dex_pilot", ["dex_pilot.py"], [], always=True, note="yalnızca konsol çıktısı"),
]


def done(step: Step) -> bool:
    return bool(step.outputs) and all(p.exists() for p in step.outputs)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="yerel adımları çıktıları olsa da çalıştır")
    ap.add_argument("--allow-bigquery", action="store_true", help="çıktısı eksik BigQuery adımlarını çalıştır")
    ap.add_argument("--from", dest="start", help="bu adımdan itibaren başla")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    names = [s.name for s in STEPS]
    if args.start and args.start not in names:
        raise SystemExit(f"Bilinmeyen adım: {args.start}. Adımlar: {', '.join(names)}")
    steps = STEPS[names.index(args.start):] if args.start else STEPS

    if args.list:
        for s in STEPS:
            state = "hazır" if done(s) else ("—" if s.always else "eksik")
            print(f"{s.name:20s} {'BigQuery' if s.bigquery else 'yerel':8s} {state:6s} {s.note}")
        return

    t0 = time.time()
    for s in steps:
        if s.bigquery:
            if done(s):
                print(f"[atla] {s.name}: BigQuery çıktısı mevcut")
                continue
            if not args.allow_bigquery:
                raise SystemExit(f"[dur] {s.name}: çıktı eksik ve kota harcar ({s.note}). "
                                 f"Bilerek çalıştırmak için --allow-bigquery verin.")
        elif done(s) and not args.force:
            print(f"[atla] {s.name}: çıktılar mevcut")
            continue
        print(f"[çalış] {s.name} ...", flush=True)
        t = time.time()
        subprocess.run([PY, str(SRC / s.args[0]), *s.args[1:]], cwd=ROOT, check=True)
        print(f"[tamam] {s.name} ({time.time() - t:.0f} sn)", flush=True)
    print(f"\nAkış tamamlandı ({time.time() - t0:.0f} sn). Kontrol için: python -m pytest tests")


if __name__ == "__main__":
    main()
