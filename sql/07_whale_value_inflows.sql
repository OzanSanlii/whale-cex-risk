-- Balinalara gelen "değerli varlık" transferleri: WETH, USDC, USDT, DAI, WBTC.
--
-- DEX satışı = aynı işlemde balinadan LINK çıkışı + balinaya bu varlıklardan birinin girişi.
-- Liste bilinçli olarak dar tutuldu: likidite eklemede gelen LP token'ları ya da başka token'lar
-- satış sayılmaz.
--
-- Maliyet notu: token ve adres filtreleri taranan veriyi azaltmaz; ~160 GB (dry-run ile doğrulanır).
-- Parametreler: @value_tokens, @wallets ARRAY<STRING>, @start, @end TIMESTAMP

SELECT block_timestamp, transaction_hash,
       token_address, to_address, CAST(value AS BIGNUMERIC) AS amount_raw
FROM `bigquery-public-data.crypto_ethereum.token_transfers`
WHERE token_address IN UNNEST(@value_tokens)
  AND to_address IN UNNEST(@wallets)
  AND block_timestamp >= @start
  AND block_timestamp <  @end
