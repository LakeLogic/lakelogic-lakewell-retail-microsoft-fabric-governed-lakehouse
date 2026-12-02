-- Stock system (CSV or Parquet, one feed per store per day). Synthetic, illustrative.
CREATE TABLE inventory.stock.stock_snapshot (
  store_code     VARCHAR(5)  NOT NULL REFERENCES inventory.masters.store (store_code),
  stock_code     VARCHAR(10) NOT NULL,   -- joins to product.stock_code; unknown codes occur
  snapshot_date  VARCHAR(10) NOT NULL,   -- one store writes Buddhist-era years (2569)
  on_hand        INT         NOT NULL,
  PRIMARY KEY (store_code, stock_code, snapshot_date)
);
CREATE TABLE inventory.stock.stock_movement (
  movement_id    VARCHAR(12) NOT NULL PRIMARY KEY,
  store_code     VARCHAR(5)  NOT NULL REFERENCES inventory.masters.store (store_code),
  stock_code     VARCHAR(10) NOT NULL,
  movement_ts    TIMESTAMP   NOT NULL,
  movement_type  VARCHAR(10) NOT NULL,   -- sale, return, receipt
  quantity       INT         NOT NULL    -- signed
);
