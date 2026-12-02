-- Product and store masters (daily CSV). Synthetic, illustrative.
CREATE TABLE inventory.masters.store (
  store_code   VARCHAR(5)  NOT NULL PRIMARY KEY,
  store_name   VARCHAR(60),
  region       VARCHAR(20),
  format       VARCHAR(20),
  opened_date  DATE
);
CREATE TABLE suppliers.procurement.supplier (
  supplier_id    VARCHAR(8)  NOT NULL PRIMARY KEY,
  supplier_name  VARCHAR(80)
);
CREATE TABLE products.masters.product (
  sku            VARCHAR(10) NOT NULL PRIMARY KEY,
  pos_code       VARCHAR(10),   -- the code the till uses
  stock_code     VARCHAR(10),   -- the code the stock system uses
  name_en        VARCHAR(120),
  name_th        VARCHAR(120),
  brand          VARCHAR(40),
  category       VARCHAR(40),   -- inconsistent labels in the source, e.g. "Skincare" and "Skin Care"
  vat_code       VARCHAR(4),
  supplier_name  VARCHAR(80)
);
CREATE TABLE products.masters.price_list (
  sku             VARCHAR(10)   NOT NULL REFERENCES products.masters.product (sku),
  effective_from  DATE          NOT NULL,
  price_baht      DECIMAL(10,2) NOT NULL,
  PRIMARY KEY (sku, effective_from)
);
CREATE TABLE products.masters.promotion (
  promo_id      VARCHAR(20) NOT NULL PRIMARY KEY,
  sku           VARCHAR(10) NOT NULL REFERENCES products.masters.product (sku),
  start_date    DATE,
  end_date      DATE,
  discount_pct  INT
);
