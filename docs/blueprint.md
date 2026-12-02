# LakeWell-Retail: Sales & Stock Blueprint (demo model)

**Status:** spec · 2026-11-26 · owner decisions pending (see Open decisions)

An **illustrative blueprint**, not any retailer's implementation. A fictional health and beauty retailer
in Thailand. All data is synthetic and every surface that shows it says so.
Nothing here describes any real company's systems; a real project's terms replace ours after discovery.

**Top 3 values**
1. **One recognisable story:** which products are selling, where are we running out, and can we
   trust the figures?
2. **The existing warehouse is an input,** not something we replace: schema and definitions are
   imported, sources are mapped to it, and each difference is preserved or explicitly changed.
3. **Every failure has an owner:** when a feed is late, duplicated or unreconciled, the team can see
   what happened and who owns it.

## Scope

In: Sales, Products, Inventory, Suppliers, **Members** (identity, status, consent preferences only).
Out for this blueprint: prescriptions and patient data (the Pharmacy domain), loyalty points and
tiers, national ID, erasure workflow. They add complexity without improving the main story.

## Domains

Five domains own the source systems. A sixth, **Shared**, holds the Gold products that combine them.
The existing warehouse is an input to assess and map, not a domain.

| Domain | Systems (DDL name) | Core entities | Main use cases |
| --- | --- | --- | --- |
| Sales | Store POS (`pos`), Online shop (`online`) | Sales transaction, sales line, return, order, order line, order event | Reconcile store and online sales; handle returns, discounts and duplicate events |
| Members | Membership CRM (`crm`) | Member, consent preference; identity mapping derived in Silver | Link purchases across channels; tell non-member sales from unmatched member IDs |
| Products | Product master (`masters`) | Product, brand, category, price, promotion; product-code map derived in Silver | Consistent product codes; promotion performance against effective prices |
| Inventory | Store master (`masters`), Stock management (`stock`) | Store, stock snapshot, stock movement | Find shortages; reconcile balances; flag stale or conflicting stock data |
| Suppliers | Procurement (`procurement`), Supplier documents (`documents`), Goods receiving (`receiving`) | Supplier, purchase-order line, delivery-note line, goods-receipt line | Compare ordered, delivered and received quantities; measure supplier shortfalls |
| Shared | None: built from the domains above | Date, the five Gold products below | Business-facing products across domains |

**Not modelled yet** (named in the wider retail model, left out to keep the story tight): payments,
stock transfers and stock counts, a separate promotion-to-product table (a promotion covers one SKU
here). Add them when a client's systems need them.

## Source systems

| Source | Example inputs | Arrival | Planted pain point |
| --- | --- | --- | --- |
| Membership CRM | Members, status, consent preferences | CSV export · Daily batch | Two records for one person, mixed identifiers, unclear permitted use |
| Store POS | Sales lines, returns, discounts, store, optional member ID | JSON events · Streaming (files) | Duplicate transaction, unmatched member ID, next-day return |
| Online shop | Orders, order lines, order events, refunds | JSON · Daily batch | Order counted before completion |
| Stock management | Snapshots, movements (sale, return, receipt) | CSV or Parquet · Daily batch per store | Late feed, missing products, balances that disagree |
| Product and store masters | Products, categories, brands, stores, prices, promotions | CSV · Daily batch | Different product codes, inconsistent classification |
| Procurement | Purchase-order lines | CSV · Daily batch | |
| Supplier documents | Delivery notes | PDF · Batch | Delivered quantity extracted and compared with the purchase order |
| Goods receiving | What each store booked in | CSV · Daily batch | Received quantity shows the shortfall against the order |
| Existing warehouse | Member dim, product dim, sales facts, stock facts | Existing schema and extracts | Definitions and relationships to preserve or explicitly change |

"Streaming (files)" means POS events land as files and are read as a stream (Auto Loader on
Databricks). The generator writes the files; a streaming run has not been verified yet.

### Systems like these in practice

The blueprint uses plain system names so it reads the same for any retailer. For orientation, these
are examples of products in each role. They are not a market ranking, not a statement about any
client's systems, and no connector to them is demonstrated: the synthetic files stand in for their
exports.

| Blueprint system | Examples | Typical data |
| --- | --- | --- |
| Store POS | Oracle Retail Xstore, Microsoft Dynamics 365 Commerce, Shopify POS | Transactions, lines, returns, payments |
| Online shop | Shopify, Dynamics 365 Commerce | Orders, customers, fulfilment, refunds |
| Product master | SAP S/4HANA Retail, Oracle Retail Merchandising | Products, categories, prices, purchasing |
| Stock management | Oracle Retail Store Inventory Operations, Dynamics 365 | Balances, transfers, receipts, adjustments |
| Membership CRM | An existing membership or loyalty system | Members, status, consent |
| Supplier documents | Supplier portal, email or shared folders | Delivery notes, invoices |
| Existing warehouse | The retailer's established reporting platform | Sales facts, dimensions, definitions |

## Layers

Bronze: source records as received, plus fields extracted from delivery notes.
Silver: consistent records (members, member ID mapping, sales, stock movements, products, stores,
purchase orders and receipts); product IDs, timestamps and baht amounts standardised; duplicates,
returns and relationships checked.
Gold: reporting products, mapped onto the existing warehouse structure.

The diagram is the logical flow. It does not require replacing their warehouse or copying every
layer.

## Base model

### Dimensions
| Table | Grain / key | Notes |
|---|---|---|
| `dim_member` | One row per agreed member, synthetic `member_key` | Status and tier-free attributes only |
| `dim_product` | `product_key` | Brand, category, VAT code, price (see `price_list`) |
| `dim_store` | `store_key` | Format, region, open and close dates |
| `dim_supplier` | `supplier_key` | |
| `dim_promotion` | `promo_key` | Start, end, product scope; the central story depends on it |
| `dim_date` | `date_key` | Gregorian date, Buddhist-era year, Thai holidays |

### Mapping and member data (silver)
| Table | Purpose |
|---|---|
| `bridge_member_identity` | Maps CRM, POS and online identifiers to one `member_key`, with the rule that matched them |
| `member_identity` | Minimal synthetic name, phone, email: the attributes the match rule uses; classified once, never exposed in Gold |
| `member_consent` | Consent preferences per member and purpose, with date |
| `product_code_map` | Maps each source's product code to `product_key` |
| `price_list` | Effective-dated price per product, so a promotion has a baseline |

### Facts
| Table | Grain | Notes |
|---|---|---|
| `fact_sales_line` | One till or online line | Channel, quantity, gross, discount, VAT, net, return flag, `member_key` nullable (a non-member sale is legitimate; an unknown member is flagged separately) |
| `fact_stock_movement` | One movement (silver) | Receipt, sale, return; signed quantity (transfers and adjustments not modelled yet) |
| `fact_stock_daily` | Product, store, day | Book and counted balance; rule: today = yesterday + signed movements, the gap is the finding |
| `fact_purchase_order` | One PO line | Ordered quantity, expected date |
| `fact_purchase_receipt` | One goods-received line | Received quantity, matched to the PO and the delivery note |

### Reporting products (gold, Shared domain)

| Gold product | Business question |
| --- | --- |
| `sales_reconciliation` | Why does reported net sales differ from the agreed definition? One row per day and store, with the warehouse figure, the agreed figure and the amount explained by each rule (channel, staff sales, duplicates, returns, pending orders) |
| `sales_stock_daily` | What is selling, and where might stock run out? Sales beside stock availability and feed age |
| `member_sales_daily` | Which sales can we reliably link to members? Linked, non-member and unmatched sales kept apart |
| `replenishment_candidates` | Which products need attention, using stock data that is fresh enough? |
| `supplier_delivery_performance` | What was ordered, delivered and received, and where are the shortfalls? |

The dimensions and facts above are the shared definitions these products read. Net sales in
`sales_reconciliation`, `sales_stock_daily` and `member_sales_daily` come from one definition.

## Existing warehouse as a first-class input

A synthetic warehouse with its own older names (for example `DW_MEMBER_DIM`, `DW_SALES_FACT`) and
its own net-sales definition. The demo imports its schema and definitions, maps each source and Gold
table to it, and shows every difference as **preserved** or **explicitly changed**. Reports built on
it are recorded as dependencies, so a proposed column change shows what it affects before release.

## Planted issues

1. Two member records for one person: resolved by an explicit identity-matching rule.
2. A purchase with no member ID: kept as a legitimate non-member sale.
3. A purchase with an unknown member ID: flagged separately for review.
4. A transaction arrives twice: not double-counted.
5. A return arrives the following day: handled by the agreed net-sales definition.
6. One store's stock feed is late: its stock marked stale.
7. A stock feed contains duplicate records: identical rows removed, conflicting rows held (intended; the contracts today keep the latest row, see the business case).
8. A proposed column change affects an existing report: dependency shown before release.
9. An online order counted before completion.
10. A delivery note whose received quantity differs from the purchase order.

## The central scenario

Follow one skincare promotion across the model:

1. Store and online sales disagree with the warehouse (`sales_reconciliation`).
2. The agreed definition explains returns, exclusions and duplicates.
3. Member matching shows linked and unmatched purchases (`member_sales_daily`).
4. Stock checks expose a late store feed (`sales_stock_daily`).
5. A delivery-note PDF reveals a supplier shortfall (`supplier_delivery_performance`).
6. A proposed warehouse-column change identifies an affected report.

That covers structured data, JSON events, documents, batch and a streaming design in one story.

## Workflow shown

1. **Understand:** profile the sources, propose checks for business review.
2. **Build:** generate contracts, test the design with synthetic data.
3. **Govern:** review ownership, quality rules and freshness targets before release.
4. **Operate:** monitor the sales and stock feeds; failures link to the responsible team.

## Labels are claims: verify before the demo says it

Each step must be something the product does today; anything that is not shows as unavailable on
screen, not implied. Check first:

Checked against the code on 2026-11-26 (code reading only; not yet run in the UI).

| Claim | Result | What the demo may say |
|---|---|---|
| Recorded dependency shown before release | Partly supported. Downstream consumers per contract are derived from lineage, and the blast-radius and change-test tools exist. Reports outside the contracts (the warehouse's existing reports) only appear if they are imported as BI nodes | "Contracts and reports that read this table", for what is imported. Say so if the warehouse reports are not imported |
| Failure linked to the owning team | Ownership is supported (owner team and email per contract, effective owner computed by scope). Incident routing to that owner is not confirmed here | Show the owner on the contract; confirm routing in the UI before saying "linked" |
| Identity-matching rule | **Not a product feature.** The engine only fuzzy-matches contract key typos | Model it as an explicit, deterministic silver transformation (exact email or phone rules, written in the contract). Do not call it "identity resolution" |
| Delivery-note PDF extraction | Supported: PDF text layer, OCR for scans, regex fields and tables | Extraction yes. Comparing with the purchase order is a cross-table check and is not confirmed; model it as a quality rule or gold reconciliation and test it |
| Stale-feed marking in `sales_stock_daily` | Freshness service levels exist. Carrying freshness into a gold column is a modelling choice, not an automatic product behaviour | Build a `feed_age` column in the gold contract from the service level; do not say the platform marks it automatically |
| Late feed and duplicate hold | Supported: quarantine and explicit deduplication in the engine | Yes |

## Volume

About 60 stores, 20,000 products, 150,000 members, 90 days of sales: enough for realistic
reconciliation without a heavy build.

## Acceptance criteria

- The blueprint, the repo and every screen say synthetic data and "illustrative blueprint".
- Every planted issue above is detectable from the generated data and has a visible outcome.
- The net-sales number in `sales_stock_daily`, the member report and the warehouse comparison come
  from one function.
- No Gold table carries member identity fields.
- Each claim in the verify table is either shown working or shown as unavailable.

## Open decisions

1. First platform (Databricks, Fabric or Snowflake); decided by a client's answer.
2. The warehouse a client actually runs, so the synthetic one can mimic its style.
3. Whether the first demo ships all ten planted issues or the six that serve the central story.
4. Where the repo lives and its name (RideFlow repos are the model).
