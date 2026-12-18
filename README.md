# Whale CEX Risk

**English** · [Türkçe](README.tr.md)

**Live dashboard:** [whale-cex-risk-ilp8fbuzqwaf2zq7loyz4p.streamlit.app](https://whale-cex-risk-ilp8fbuzqwaf2zq7loyz4p.streamlit.app)

A leakage-safe early-warning system that ranks, every week, which of the 1,000 largest LINK holders ("whales") are about to move a large share of their tokens to a centralized exchange (CEX), built from raw Ethereum transfer data.

> **Headline result.** If the 50 highest-risk whales are flagged each week, **17.8%** of those alerts are followed by a large exchange deposit within 7 days: **~10× random selection** and significantly better than a persistence rule (13.2%). The model also catches **23%** of "surprise" deposits by whales that had not touched an exchange in the previous 30 days, which the rule cannot see at all. For a liquid token like LINK these flows do **not** predict next-day prices; the value is in monitoring the flow before it happens.

![Risk ranking panel](docs/img/panel_risk.jpg)

## Why it matters

Exchange deposits are a widely used leading indicator of selling pressure. The problem has the same shape as churn, fraud or credit-risk scoring: an entity × week panel built from behavioral event data, a rare positive class (1.6%), and a strict need to avoid using future information. The project shows the full workflow on messy public data, from SQL extraction to a calibrated model and an interactive dashboard.

## Key findings

1. **Behavior predicts exchange deposits.** A calibrated Random Forest reaches PR-AUC 0.329 vs 0.239 for the rule (block bootstrap 95% CI of the difference: +0.070 to +0.109). It wins in all 18 test months.
2. **It learns behavior, not addresses.** On whales never seen during training, PR-AUC is 0.347 vs 0.173 for the rule.
3. **Most predictive signals** (SHAP): recency of the last exchange deposit, recent exchange withdrawals, activity level and **wallet age (new wallets are riskier)**.
4. **Whales move LINK to exchanges into rallies.** Weekly deposit rates are about twice as high when LINK is up over 30 days than when it is down; this holds for every 30-day regime definition tested (LINK or BTC, ±10/15/20%). Model accuracy, by contrast, shows no reliable difference across regimes ([regime analysis](docs/rejim_analizi.md)).
5. **No predictive price impact for LINK.** An event study (abnormal returns vs ETH) of 54 Chainlink treasury transfers to Binance and the largest whale deposit days finds no significant next-day or next-week effect.
6. **Not driven by look-ahead labels.** Re-running the walk-forward with exchange and deposit-address classifications rebuilt each month from only what was known at the time (strict as-of test) changes PR-AUC on the same whale-weeks by −0.009 (95% CI −0.031 to +0.012) ([strict test](docs/siki_sizinti_testi.md)).
7. **DEX selling is small next to exchange deposits.** A one-month pilot that detects swaps from same-transaction flows (LINK out, stablecoin/ETH in) finds whale DEX sales at ~3% of their exchange-deposit volume, mostly against stablecoins ([DEX pilot](docs/dex_pilotu.md)).

## Data and method

| Step | What | Detail |
|---|---|---|
| Extraction | Google BigQuery `crypto_ethereum` | 4.76M LINK transfers (Oct 2022 – Dec 2024), opening balances of 725k addresses, 1.56M stablecoin inflows. Every query is dry-run costed first; total 513 GB within the 1 TB free tier. |
| Exchange labels | Dune Spellbook + Etherscan + inference | 5,545 exchange wallets, 246k user deposit addresses detected from behavior |
| Balances | DuckDB | Weekly balances, validated against total supply (exactly 1,000,000,000 LINK) and non-negativity |
| Target | Whale × week | 1 if, within 7 days, the whale sends ≥20% of its balance and ≥$100k to an exchange (1,630 positives in 104,000 rows) |
| Features | 19, all strictly before the observation time | Dormancy, exchange in/outflows, transaction velocity, counterparties, stablecoin inflows, wallet age, market regime |
| Validation | Walk-forward, 18 test months | Expanding window, 1-week purge between train and test, no random splits |
| Models | Rule, Logistic Regression, Random Forest, LightGBM | Isotonic calibration; hyperparameters tuned on an inner validation window only |

## Results (78,000 out-of-sample predictions)

| Model | PR-AUC | Precision@50 | Recall@50 | Surprise deposits caught |
|---|---:|---:|---:|---:|
| Random | 0.017 | 1.7% | – | – |
| Rule: sent to an exchange in the last 30 days | 0.239 | 13.2% | 43.5% | 0.1% |
| Logistic Regression | 0.308 | 16.4% | 53.0% | 18.1% |
| **Random Forest (calibrated)** | **0.329** | **17.8%** | **56.7%** | **23.2%** |
| LightGBM (tuned) | 0.319 | 17.8% | 56.9% | 26.6% |

Hyperparameter tuning (selected without looking at test months) did not beat the pre-set Random Forest defaults; the differences are not significant. Calibration holds: when the model says 30%, the realized rate is 34%.

![Per-wallet explanation](docs/img/panel_shap.jpg)

## Data problems found and fixed

| Problem | Impact | Fix |
|---|---|---|
| User deposit addresses are not in public label lists | 77% of exchange-bound volume goes through them | Behavioral detection adapted from Dune's method; 6/6 confirmed on Arkham |
| Exchange hot/cold wallets missing from labels | A Coinbase cold-to-hot transfer looked like a whale deposit; Upbit deposits were invisible | Inferred internal wallets from deposit patterns and direct exchange flows, filtered by contract status |
| Unlabeled contracts (incl. MEV/arbitrage bots) look like whales | 18% of rows but 30% of positives | Contracts with their own code (bots, protocols) excluded via function signatures; proxy wallets (Safes) kept and flagged |
| Chainlink treasury wallets | 111M LINK sent to Binance in 54 regular transfers | Excluded from the model, studied separately as a price-impact case |

## Limitations

Single token (LINK) and period (2023–2024), with few bear-market weeks. The model predicts **exchange-transfer risk, not sales**: an exchange deposit is not always a sale, and DEX sales are outside the target (measured at ~3% of exchange volume in a one-month pilot only). Exchange-wallet and deposit-address detection is heuristic, validated on a small manual sample. Details: [docs/model_sonuclari.md](docs/model_sonuclari.md).

## Repository

```
sql/        BigQuery queries (each documents its cost)
src/        pipeline steps, modeling and analysis (run_pipeline.py runs them in order)
tests/      data-quality tests (pytest)
app/        Streamlit dashboard and its small data extract
docs/       findings, model results, price impact (Turkish)
reference/  manually verified addresses with source and date
```

## How to run

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

The dashboard runs from the committed extract in `app/data/`, no BigQuery needed:

```bash
streamlit run app/streamlit_app.py
```

To rebuild everything from raw data, authenticate to Google Cloud (`gcloud auth application-default login`), set `GCP_PROJECT`, then:

```bash
python src/run_pipeline.py --list
python src/run_pipeline.py --allow-bigquery
python -m pytest tests
```

BigQuery steps never re-run unless `--allow-bigquery` is given and their output is missing (a full rebuild scans ~513 GB for the main pipeline plus ~42 GB for the one-month DEX pilot).

*Master's term project, Data and Information Engineering, Hacettepe University. Not investment advice.*
