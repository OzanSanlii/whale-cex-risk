"""DEX satış pilotu (Mart 2024): balinaların LINK'i DEX'te ne kadar sattığını ölçer.

Swap kuralı: AYNI işlemde (1) balinadan LINK çıkışı ve (2) aynı balinaya "değerli varlık" girişi
(WETH, USDC, USDT, DAI, WBTC veya yerel ETH). Router'a gönderip karşılığında bir şey almamak,
likidite eklemede gelen LP token'ı ya da köprü transferi bu tanıma girmez. Bu sayede Uniswap,
1inch, CowSwap gibi bütün DEX ve aggregator'lar tek kuralla yakalanır.

Girdi (src/extract.py, 2024-03-01 – 2024-04-01, toplam 42,3 GB):
  pilot_link_out_2024_03.parquet  sql/06_whale_link_outflows.sql
  pilot_value_in_2024_03.parquet  sql/07_whale_value_inflows.sql
  pilot_eth_in_2024_03.parquet    sql/08_whale_eth_inflows.sql

Çalıştırma:  python src/dex_pilot.py
"""
import duckdb

from config import CEX_LABELS, PROCESSED_DIR, RAW_DIR, VALUE_TOKENS

LARGE_LINK = 10_000  # Mart 2024'te ~180 bin $


def main() -> None:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    tok = ",".join(f"('{a}','{s}',{d})" for a, (s, d) in VALUE_TOKENS.items())
    con.execute(f"""CREATE TABLE lo AS SELECT transaction_hash AS tx, from_address AS w, to_address AS dst,
                    amount_raw / 1e18 AS link FROM '{RAW_DIR / 'pilot_link_out_2024_03.parquet'}'""")
    con.execute(f"""CREATE TABLE got AS
        SELECT v.transaction_hash AS tx, v.to_address AS w, k.sym, v.amount_raw / pow(10, k.dec) AS amt
        FROM '{RAW_DIR / 'pilot_value_in_2024_03.parquet'}' v
        JOIN (SELECT * FROM (VALUES {tok}) t(addr, sym, dec)) k ON k.addr = v.token_address
        UNION ALL
        SELECT transaction_hash, to_address, 'ETH', amount_raw / 1e18 FROM '{RAW_DIR / 'pilot_eth_in_2024_03.parquet'}'""")
    con.execute(f"""CREATE TABLE ex AS
        SELECT address FROM read_csv_auto('{CEX_LABELS}') WHERE category = 'exchange'
        UNION SELECT address FROM '{PROCESSED_DIR / 'deposit_addresses.parquet'}' WHERE category = 'exchange'""")
    con.execute("""CREATE TABLE swaps AS
        WITH l AS (SELECT tx, w, SUM(link) AS link FROM lo GROUP BY tx, w)
        SELECT l.tx, l.w, l.link, LIST(DISTINCT g.sym) AS syms
        FROM l JOIN got g USING (tx, w) GROUP BY l.tx, l.w, l.link""")

    print("Balinaların LINK çıkışları (Mart 2024):")
    print(con.sql("""
        SELECT CASE WHEN tx IN (SELECT tx FROM swaps) THEN 'DEX swap'
                    WHEN dst IN (SELECT address FROM ex) THEN 'borsaya transfer'
                    ELSE 'diğer (cüzdan, köprü, likidite, staking vb.)' END AS tur,
               COUNT(DISTINCT tx) AS islem, ROUND(SUM(link) / 1e6, 2) AS milyon_link
        FROM lo GROUP BY 1 ORDER BY 3 DESC"""))

    print("Swap hacmi, karşılık varlığa göre:")
    print(con.sql("""
        WITH s AS (SELECT tx, link, UNNEST(syms) AS sym FROM swaps)
        SELECT sym, COUNT(*) AS islem, ROUND(SUM(link) / 1e3, 1) AS bin_link,
               ROUND(100 * SUM(link) / (SELECT SUM(link) FROM swaps), 1) AS hacim_payi_yuzde
        FROM s GROUP BY 1 ORDER BY 3 DESC"""))

    print(f"Büyük swap'lar (≥{LARGE_LINK:,} LINK) ve ETH payı:")
    print(con.sql(f"""
        SELECT COUNT(*) FILTER (link >= {LARGE_LINK}) AS buyuk,
               COUNT(*) FILTER (link >= {LARGE_LINK} AND list_contains(syms, 'ETH')) AS eth_ile
        FROM swaps"""))

    print("En büyük 4 swap (Etherscan'de doğrulamak için):")
    print(con.sql("""
        SELECT s.tx, ROUND(s.link) AS link, g.sym, ROUND(g.amt, 2) AS alinan
        FROM swaps s JOIN got g USING (tx, w) ORDER BY s.link DESC LIMIT 4""").df().to_string(index=False))


if __name__ == "__main__":
    main()
