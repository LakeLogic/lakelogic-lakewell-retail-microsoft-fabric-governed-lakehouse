# DDL for the LakeWell-Retail source systems (synthetic, illustrative)

Tables are named `domain.system.table` so Lakehouse Studio groups a pasted schema into the right
domains and systems (an unqualified paste lands in one domain called "inline"):

| Domain | System | Tables |
|---|---|---|
| sales | pos | pos_transaction, pos_transaction_line |
| sales | online | online_order, online_order_line, online_order_event |
| members | crm | crm_member |
| products | masters | product, price_list, promotion |
| inventory | masters | store |
| inventory | stock | stock_snapshot, stock_movement |
| suppliers | procurement | supplier, purchase_order_line |
| suppliers | documents | delivery_note_line (extracted from delivery-note PDFs) |
| suppliers | receiving | goods_receipt_line |

Paste the files in this order: masters, crm, pos, online, stock, suppliers.

The Shared domain has no source tables: it holds the cross-domain Gold products (see
[docs/blueprint.md](../docs/blueprint.md)). The product code map is derived in Silver from
`product.pos_code` and `product.stock_code`, so it is not a source table either.
