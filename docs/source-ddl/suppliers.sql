-- Procurement. Purchase orders arrive as CSV; delivery notes arrive as PDFs (see documents). Synthetic, illustrative.
CREATE TABLE suppliers.procurement.purchase_order_line (
  po_id             VARCHAR(10) NOT NULL,
  supplier_id       VARCHAR(8)  NOT NULL REFERENCES suppliers.procurement.supplier (supplier_id),
  deliver_to_store  VARCHAR(5)  NOT NULL REFERENCES inventory.masters.store (store_code),
  sku               VARCHAR(10) NOT NULL REFERENCES products.masters.product (sku),
  ordered_qty       INT         NOT NULL,
  expected_date     DATE,
  ordered_date      DATE,
  PRIMARY KEY (po_id, sku)
);
-- Supplier documents (PDF batch). One row per item, extracted from each delivery-note PDF.
CREATE TABLE suppliers.documents.delivery_note_line (
  delivery_note_no  VARCHAR(10) NOT NULL,
  po_id             VARCHAR(10) NOT NULL,
  supplier_name     VARCHAR(80),
  delivered_to      VARCHAR(5)  NOT NULL REFERENCES inventory.masters.store (store_code),
  delivery_date     DATE        NOT NULL,
  sku               VARCHAR(10) NOT NULL REFERENCES products.masters.product (sku),
  delivered_qty     INT         NOT NULL,
  PRIMARY KEY (delivery_note_no, sku)
);
-- Goods receiving (daily CSV). What the store booked in against the purchase order.
CREATE TABLE suppliers.receiving.goods_receipt_line (
  receipt_id        VARCHAR(12) NOT NULL,
  po_id             VARCHAR(10) NOT NULL,
  delivery_note_no  VARCHAR(10),
  store_code        VARCHAR(5)  NOT NULL REFERENCES inventory.masters.store (store_code),
  sku               VARCHAR(10) NOT NULL REFERENCES products.masters.product (sku),
  received_qty      INT         NOT NULL,
  received_date     DATE        NOT NULL,
  PRIMARY KEY (receipt_id, sku)
);
