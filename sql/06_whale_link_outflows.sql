-- Balinalardan çıkan LINK transferleri, işlem kimliğiyle (DEX satış tespiti için).
--
-- İlk çekim (02_token_transfers.sql) maliyet yüzünden transaction_hash içermiyordu. DEX satışını
-- tespit etmek için LINK çıkışının ve karşılığında gelen varlığın AYNI işlemde olduğunu görmek gerekiyor.
--
-- Maliyet notu: adres filtresi (@wallets) taranan veriyi azaltmaz; ~200 GB (dry-run ile doğrulanır).
-- Parametreler: @tokens, @wallets ARRAY<STRING>, @start, @end TIMESTAMP

SELECT block_timestamp, transaction_hash,
       from_address, to_address, CAST(value AS BIGNUMERIC) AS amount_raw
FROM `bigquery-public-data.crypto_ethereum.token_transfers`
WHERE token_address IN UNNEST(@tokens)
  AND from_address IN UNNEST(@wallets)
  AND block_timestamp >= @start
  AND block_timestamp <  @end
