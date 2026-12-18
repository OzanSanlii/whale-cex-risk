-- Balinalara gelen yerel ETH (iç transferler dahil), işlem kimliğiyle.
--
-- LINK→ETH swap'larında router WETH'i ETH'ye çevirip iç transferle (trace) gönderir; bu transfer
-- token_transfers tablosunda görünmez. Uniswap arayüzünün varsayılan "ETH al" yolu budur.
--
-- Maliyet notu: traces tablosu büyük; ~600 GB (dry-run ile doğrulanır). Adres filtresi maliyeti azaltmaz.
-- Parametreler: @wallets ARRAY<STRING>, @start, @end TIMESTAMP

SELECT block_timestamp, transaction_hash, to_address,
       CAST(value AS BIGNUMERIC) AS amount_raw
FROM `bigquery-public-data.crypto_ethereum.traces`
WHERE to_address IN UNNEST(@wallets)
  AND value > 0
  AND status = 1
  AND block_timestamp >= @start
  AND block_timestamp <  @end
