-- Store POS (JSON events, one transaction per event; the lines are shown here as a child table). Synthetic, illustrative.
CREATE TABLE sales.pos.pos_transaction (
  txn_id          VARCHAR(30) NOT NULL PRIMARY KEY,
  event_type      VARCHAR(8),    -- sale or return
  store_code      VARCHAR(5)  NOT NULL REFERENCES inventory.masters.store (store_code),
  event_ts        TIMESTAMP   NOT NULL,   -- Asia/Bangkok, +07:00
  member_ref      VARCHAR(10),   -- optional; sometimes a bare number, sometimes unknown to the CRM
  tender          VARCHAR(8),    -- cash, card, qr
  staff_sale      BOOLEAN,
  original_txn_id VARCHAR(30) REFERENCES sales.pos.pos_transaction (txn_id)  -- set on a return
);
CREATE TABLE sales.pos.pos_transaction_line (
  txn_id      VARCHAR(30)   NOT NULL REFERENCES sales.pos.pos_transaction (txn_id),
  line_no     INT           NOT NULL,
  pos_code    VARCHAR(10)   NOT NULL,   -- joins to product.pos_code
  qty         INT           NOT NULL,
  unit_price  DECIMAL(10,2) NOT NULL,   -- VAT included
  discount    DECIMAL(10,2) NOT NULL,
  PRIMARY KEY (txn_id, line_no)
);
