import os
from pathlib import Path

PROJECT_ID = os.environ.get("GCP_PROJECT", "whale-cex-risk")

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"

TOKENS = {
    "LINK": "0x514910771af9ca656af840dff83e8264ecf986ca",
}
STABLECOINS = {
    "USDT": "0xdac17f958d2ee523a2206206994597c13d831ec7",
    "USDC": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
}

# Borsa etiketleri: açık kaynak liste + elle doğrulananlar + davranıştan çıkarılan iç cüzdanlar
# (src/infer_exchange_wallets.py). Ham liste: RAW_DIR / "cex_labels.csv"
CEX_LABELS = PROCESSED_DIR / "cex_labels_extended.csv"

# DEX satış tespitinde "karşılık" sayılan varlıklar: adres -> (sembol, ondalık)
VALUE_TOKENS = {
    "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2": ("WETH", 18),
    "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": ("USDC", 6),
    "0xdac17f958d2ee523a2206206994597c13d831ec7": ("USDT", 6),
    "0x6b175474e89094c44da98b954eedeac495271d0f": ("DAI", 18),
    "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599": ("WBTC", 8),
}
