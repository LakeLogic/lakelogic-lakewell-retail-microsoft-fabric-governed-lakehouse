-- Online shop (batch JSON events). Synthetic, illustrative.
CREATE TABLE sales.online.online_order (
  order_id            VARCHAR(10) NOT NULL PRIMARY KEY,
  placed_at           TIMESTAMP   NOT NULL,
  status              VARCHAR(10) NOT NULL,   -- pending, completed, cancelled; a later event gives the final status
  online_customer_id  VARCHAR(10),
  email               VARCHAR(120)
);
CREATE TABLE sales.online.online_order_line (
  order_id    VARCHAR(10)   NOT NULL REFERENCES sales.online.online_order (order_id),
  line_no     INT           NOT NULL,
  sku         VARCHAR(10)   NOT NULL REFERENCES products.masters.product (sku),
  qty         INT           NOT NULL,
  unit_price  DECIMAL(10,2) NOT NULL,
  discount    DECIMAL(10,2) NOT NULL,
  PRIMARY KEY (order_id, line_no)
);
CREATE TABLE sales.online.online_order_event (
  order_id    VARCHAR(10) NOT NULL REFERENCES sales.online.online_order (order_id),
  event       VARCHAR(14) NOT NULL,   -- status_update or refund
  status      VARCHAR(10),
  event_ts    TIMESTAMP   NOT NULL,
  PRIMARY KEY (order_id, event, event_ts)
);
