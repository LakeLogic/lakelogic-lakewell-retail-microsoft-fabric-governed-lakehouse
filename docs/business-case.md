# LakeWell-Retail: the business case

[Back to the README](../README.md)

LakeWell-Retail is a fictional health and beauty retailer. Shoppers buy in stores and online, members show a loyalty card at the till, stores keep stock, and suppliers deliver against purchase orders. Every number in this repository is synthetic, and nothing here describes a real company's systems. All amounts are in Thai baht (THB, ฿), VAT excluded.

This page explains the business behind the reference project: who owns which data, how the systems connect, what the business talks about, and two ten-minute stories. The first asks how much of the sales figure can be tied to members; the second explains why two net-sales figures differ.

## The problem

LakeWell-Retail grew store by store, then added an online shop. Each system exports data its own way, and an existing warehouse already reports on them.

- **CRM** cannot say with confidence how much members spend. The till sees a loyalty card number, not a member. Members lose cards and get new ones, some people have two CRM records, and new cards issued in store can reach the CRM late. The warehouse links a sale to a member only through a card that is still active, and counts CRM records, not people.
- **Finance** reports net sales from the warehouse. The warehouse counts store sales only, includes staff sales, loads duplicate till events as received and books returns against the original sale day. Under the illustrative Finance definition the same fortnight is higher, and the adjustments have not been set out one by one.
- **Supply chain** cannot tell a real stock-out from a late feed, and **procurement** compares ordered, delivered and received quantities by hand.
- **IT** maintains a separate ingestion, cleaning and deployment path for each source. Every new feed repeats the work.

The goal is not one central team doing everything. Each domain keeps owning its data; the platform gives every team the same way to describe, check and publish it.

## Who owns what

| Domain | Owner | Systems | What they send |
| --- | --- | --- | --- |
| Sales | Retail Data Engineering, with Finance Reporting | Store POS, online shop | Till transactions and lines as JSON events; orders, order lines and order events as JSON |
| Members | CRM | Membership CRM | Members, status and consent; loyalty cards, including replaced ones; approved card mappings; as CSV |
| Products | Merchandising | Product master | Products, prices and promotions as CSV |
| Inventory | Supply Chain | Store master, stock management | Stores as CSV; stock snapshots and movements as CSV or Parquet |
| Suppliers | Procurement | Procurement, supplier documents, goods receiving | Suppliers, purchase-order lines, delivery-note lines and goods receipts as CSV |
| Reference | Retail Data Engineering | Internal | The date dimension, generated |

Ownership is declared in each domain's `_domain.yaml` with a contact email, so a failed check reaches the team that can fix it.

## How the systems connect

Five keys hold the estate together:

- **`card_no`** is the loyalty card. The till records the card scanned as `member_ref`; the CRM card file maps every card, active or replaced, to a CRM record.
- **`crm_member_id`** identifies a CRM record. A written matching rule turns records into members, because one person can have two. Online orders carry their own customer ID and email, with no member key.
- **`sku`** is the product key. The product master also carries each product's `pos_code` (what the till scans) and `stock_code` (what stock systems use), so it is the map between them.
- **`store_code`** links stores to till transactions, stock and goods receipts.
- **`po_id`** links a purchase-order line to the delivery note and goods receipt against it.

Each system lands its files in its own folder, moves through Bronze (as received), Silver (cleaned, checked, de-duplicated) and Gold (facts and dimensions), and publishes into its domain's Unity Catalog catalog (`lakewell_retail_dev_sales`, `lakewell_retail_dev_members` and so on).

## Business ontology

The systems above are where data comes from. The ontology is what the business talks about: LakeWell-Retail's main concepts, their owners and the contracts that hold them. Concepts and relationships are curated by hand from the contracts. Missing links are questions for the owning teams.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/lakewell_retail_ontology_dark.svg">
  <img alt="LakeWell-Retail business ontology: Product at the centre, joined to Store, Stock, Till transaction, Online order, Price, Promotion and Purchase order line; Till transaction joins Loyalty card, which joins Member; Member is not yet joined to online orders; each circle sized by how many Silver contracts carry its key, coloured by owning domain" src="images/lakewell_retail_ontology_light.svg" width="640">
</picture>

*Circle size is how many Silver contracts contain the concept's identifier: `sku` appears in 7, `store_code` in 5, `po_id`, `order_id`, `stock_code` and `crm_member_id` in 3. Dashed lines are relationships the business needs that the contracts do not join yet. A shared column name is a hint, not proof of a valid join or of the same meaning. Colour is the owning domain; labels on lines name the joining key.*

For the member story, the path that matters is short: **till sale → card → member → reconciled total**.

### Core entities

| Entity | Meaning | Identifier | Owner | Canonical contract |
| --- | --- | --- | --- | --- |
| Member | A person in the membership programme. Two CRM records for one person are one member | `member_key`, from `crm_member_id` | Members | [`silver_crm_member`](../contracts/members/crm/contracts/silver/silver_crm_member.yaml), matched in [`silver_crm_member_match`](../contracts/members/crm/contracts/silver/silver_crm_member_match.yaml) |
| Loyalty card | The card a member shows at the till; a lost card is replaced and the old one kept | `card_no` | Members | [`silver_crm_card`](../contracts/members/crm/contracts/silver/silver_crm_card.yaml) |
| Approved card mapping | A card the CRM export does not contain, mapped to a member by CRM Operations, with approver and reason | `card_no` | Members | [`silver_crm_card_mapping`](../contracts/members/crm/contracts/silver/silver_crm_card_mapping.yaml) |
| Till transaction | A store sale or return, with the card scanned, if any | `txn_id` | Sales | [`silver_pos_transaction`](../contracts/sales/pos/contracts/silver/silver_pos_transaction.yaml) |
| Till line | One scanned item on a transaction | `txn_id`, `line_no` | Sales | [`silver_pos_transaction_line`](../contracts/sales/pos/contracts/silver/silver_pos_transaction_line.yaml) |
| Online order | An order placed in the online shop | `order_id` | Sales | [`silver_online_order`](../contracts/sales/online/contracts/silver/silver_online_order.yaml) |
| Product | A SKU, with brand, category, VAT code and its till and stock codes | `sku` | Products | [`silver_masters_product`](../contracts/products/masters/contracts/silver/silver_masters_product.yaml) |
| Price, Promotion | A product's price from a date; a discount on one SKU between two dates | `sku`, `effective_from`; `promo_id` | Products | [`silver_masters_price_list`](../contracts/products/masters/contracts/silver/silver_masters_price_list.yaml), [`silver_masters_promotion`](../contracts/products/masters/contracts/silver/silver_masters_promotion.yaml) |
| Store | A store, with region, format and opening date | `store_code` | Inventory | [`silver_masters_store`](../contracts/inventory/masters/contracts/silver/silver_masters_store.yaml) |
| Stock snapshot, movement | On-hand quantity per store and day; a sale, return or receipt that changes it | see contracts | Inventory | [`silver_stock_snapshot`](../contracts/inventory/stock/contracts/silver/silver_stock_snapshot.yaml), [`silver_stock_movement`](../contracts/inventory/stock/contracts/silver/silver_stock_movement.yaml) |
| Supplier, purchase order, delivery note, goods receipt | Ordered, delivered and received quantities | `supplier_id`, `po_id` | Suppliers | [`suppliers/`](../contracts/suppliers/) |

### Relationships

None is confirmed yet by the owning teams; confirming one records it in that domain's `_domain.yaml`.

| Relationship | Joins on | Expected cardinality | Status |
| --- | --- | --- | --- |
| Till transaction presents Loyalty card | `member_ref` = `card_no` | one card, many transactions; many have no card | built: [`gold_fact_member_sales_daily`](../contracts/sales/pos/contracts/gold/gold_fact_member_sales_daily.yaml) |
| Loyalty card belongs to Member | `crm_member_id`, then the matching rule | one member, one or more cards | built: [`gold_dim_member_card`](../contracts/members/crm/contracts/gold/gold_dim_member_card.yaml) |
| Till transaction happens in Store | `store_code` | one store, many transactions | curated |
| Till line sells Product | `pos_code`, mapped to `sku` by the product master | one product, many lines | curated; Gold lines keep `pos_code` |
| Online order line sells Product | `sku` | one product, many lines | curated |
| Stock is held at Store, of Product | `store_code`; `stock_code` mapped to `sku` | one store or product, many snapshots | curated |
| Delivery note and Goods receipt answer a Purchase order | `po_id` | one order line, at most one delivery and one receipt line | curated |
| Member places Online order | none | one member, many orders | **no key** |

### Shared vocabulary

| Term | Definition | Defined in |
| --- | --- | --- |
| Member | One person, after matching: CRM merges first, then the same e-mail (any case), or the same phone when there is no e-mail | `silver_crm_member_match` |
| Matched member | A till sale whose card is in the card file (active or replaced) or has an approved mapping | `gold_fact_member_sales_daily` |
| No member ID captured | A till sale with no card. It may be a guest or a missed scan; the till does not say which | `gold_fact_member_sales_daily` |
| Unresolved member reference | A till sale with a card number the CRM does not know. It stays in sales and is never given to another member | `gold_fact_member_sales_daily` |
| Net sales (illustrative Finance definition) | Store and completed online sales, staff sales excluded, each transaction counted once, returns deducted on the day they happen, VAT excluded | The generator's `data/warehouse/definitions.json`; store part in `gold_fact_member_sales_daily` |
| Net sales (existing warehouse) | Store sales only, staff sales included, duplicates loaded as received, returns only on the sale day | The generator's `data/warehouse/definitions.json` |

"Illustrative" because whose definition is approved is a decision for the business, not for this project.

### Where the ontology has gaps

- **Online orders are not linked to members.** They carry their own customer ID and email; an explicit account-to-member mapping is the next rule to write.
- **Freshness targets are empty.** Each `_domain.yaml` declares `freshness: {}`.
- **Conflicting stock rows are de-duplicated, not held**, and stock codes with no product are not checked.

Each gap is a question for the owning team, not a fix the platform makes alone.

## How much of the sales figure can be tied to members?

A ten-minute story for someone from CRM or IT, in three screens. The data is the 14-day small dataset (12 to 25 November 2026, seed `20261125`). The figures below are **output from the Databricks run** and match the generator's expected figures to the satang. Store sales, staff sales excluded, net of returns, VAT excluded.

### Screen 1: Can I tie it back to Finance?

Start from a total Finance already trusts. Store net sales in the member-sales product are **฿10,003,162.64**. Adding completed online sales (฿794,170.11) gives the illustrative Finance figure of ฿10,797,332.75, and the [bridge below](#explain-why-the-sales-figures-differ), a Gold table on Databricks, takes the warehouse figure to it with no residual.

### Screen 2: How much can I attribute to members?

Open [`gold_fact_member_sales_daily`](../contracts/sales/pos/contracts/gold/gold_fact_member_sales_daily.yaml): one row per day, store, bucket and staff flag.

| Bucket | Transactions | Net sales | Share |
| --- | --- | --- | --- |
| Matched member | 3,919 | ฿5,504,637.35 | 55.0% |
| No member ID captured | 3,158 | ฿4,373,849.59 | 43.7% |
| Unresolved member reference | 94 | ฿124,675.70 | 1.2% |
| **Store net sales** | | **฿10,003,162.64** | |

The three buckets add back to the total, by construction and by check: [`gold_dim_member_card`](../contracts/members/crm/contracts/gold/gold_dim_member_card.yaml) holds one row per card (a dataset rule fails the run otherwise), so joining sales to cards cannot multiply them.

**By store, one stands out.** Every store links 53 to 60% of its sales to members, except **ST09 at 39.8%**, with 15.1% unresolved. Read naively, ST09's members shop less. The buckets say otherwise: its members are presenting cards the CRM does not know.

**For the skincare offer** (`PROMO-SKIN-01`, one skincare SKU at 20% off from 18 to 21 November), the same split applies to the offer's store sales: matched member ฿127,586.56, no member ID captured ฿99,560.23, unresolved ฿5,338.36. In the report, filter **On offer**.

### Screen 3: What happens when something goes wrong?

Drill into ST09. From 19 November it issued 94 new cards in store that never reached the CRM card export. CRM Operations checks them and approves a mapping, one row per card with approver, time and reason ([`silver_crm_card_mapping`](../contracts/members/crm/contracts/silver/silver_crm_card_mapping.yaml); a mapping without an approver or a reason is quarantined). Re-run:

| Bucket | Before | After the approved mapping |
| --- | --- | --- |
| Matched member | ฿5,504,637.35 | ฿5,628,447.63 |
| No member ID captured | ฿4,373,849.59 | ฿4,373,849.59 |
| Unresolved member reference | ฿124,675.70 | ฿865.42 |
| **Store net sales** | **฿10,003,162.64** | **฿10,003,162.64** |

The member view improves; the trading total does not move. ST09's matched share rises from 39.8% to 54.9%, in line with the other stores: its "weak member participation" was a card-registration backlog. The ฿865.42 left is card `7000999999999901` (transaction `TST042026111600030`): nobody has approved a mapping for it, so it stays unresolved rather than being guessed.

*Talking point:* a data issue was investigated and fixed without rewriting the trading result, and the fix carries its approver and reason.

### What the rule does, written down

Open [`silver_crm_member_match`](../contracts/members/crm/contracts/silver/silver_crm_member_match.yaml). One row per CRM record with the member it belongs to and the rule that matched it: CRM merges first, then the same e-mail (any case) or the same phone when there is no e-mail (`0` and `+66` alike). On Databricks, 4,006 CRM records resolve to 4,000 members: 5 merged in the CRM and 1 matched by the rule (`M004001` to `M000011`). The match key is stored only as a hash; no name, e-mail or phone leaves the CRM's Silver table, and none appears in Gold.

A lost card does not lose its history: 117 cards were replaced, and a sale on an old card (`7000000000000842`, transaction `TST042026111300016`) still links to its member, `M000041`. The existing warehouse maps active cards only and drops those sales.

### The decision

Is member linkage reliable enough to use this cut when reviewing a promotion, or is the coverage gap at a store worth fixing first? The buckets answer it per store. Observed member spend is what happened among sales that can be linked; what a promotion *caused* needs a comparison group, which this project does not claim.

## Explain why the sales figures differ

A ten-minute story for someone from finance.

### The two figures

| | Net sales, VAT excluded |
| --- | --- |
| Existing warehouse | ฿10,260,550.90 |
| Illustrative Finance definition | ฿10,797,332.75 |
| Difference | ฿536,781.85 |

The warehouse is 5.0% below the illustrative Finance figure; equivalently, that figure is 5.2% above the warehouse.

### The bridge, one rule at a time

| Step | Kind | Baht |
| --- | --- | --- |
| Existing warehouse | | 10,260,550.90 |
| Remove the duplicate till event (`TST022026111500037`, loaded twice) | correction | −777.57 |
| Add completed online sales, net of refunds | scope | +794,170.11 |
| Exclude staff sales | policy | −216,820.03 |
| Deduct returns made after the sale day, on the return day (e.g. `RTST012026111700048`) | policy | −39,790.66 |
| **Illustrative Finance definition** | | **10,797,332.75** |
| Residual | | 0.00 |

A correction fixes an error. A scope change adds sales the warehouse never covered. A policy is a choice Finance makes. Kept apart, each can be agreed on its own. *Produced on Databricks by [`gold_fact_sales_reconciliation`](../contracts/sales/warehouse/contracts/gold/gold_fact_sales_reconciliation.yaml): the warehouse total is read from its own extract, every step is computed from governed tables, and a dataset rule flags any residual. Each line equals the generator's expected figure.*

### What gets checked before a sale counts

Open [`silver_pos_transaction`](../contracts/sales/pos/contracts/silver/silver_pos_transaction.yaml): `txn_id` is the primary key and duplicates are removed (7,316 Bronze events become 7,315 on Databricks); every transaction needs a store and a timestamp, or it is quarantined with the rule it broke; `staff_sale` and `original_txn_id` are kept.

### Change a rule and see the impact first

Finance asks whether staff purchases should count. The member-sales product keeps them in their own rows (`staff_sale = true`), so both answers are visible before anyone decides: ฿10,003,162.64 without staff sales, and ฿216,820.03 more with them. Changing the definition is a change to one contract, reviewed in a pull request; the warehouse's *Daily Sales by Store* report is the recorded consumer of the warehouse figure (`data/warehouse/dependencies.json`), so its owner is in the review.

## Make data issues visible before reporting

Each planted issue has an intended outcome. The last column says what the contracts in this repository do today.

| What happens in the data | Intended outcome | Today |
| --- | --- | --- |
| A till transaction arrives twice (`TST022026111500037`) | Count it once | De-duplicated on `txn_id`; verified on Databricks |
| One person has two CRM records (`M000011`, `M004001`) | Count one member | Matched by `silver_crm_member_match`; verified on Databricks |
| A member presents a replaced card (`7000000000000842`) | Link the sale to the member | Linked; verified on Databricks |
| A store's new cards are missing from the CRM export (ST09, 94 cards) | Keep the sales, show them as unresolved, resolve on approval | Verified on Databricks, before and after the approved mapping |
| A till sale presents a card nobody knows (`7000999999999901`) | Keep the sale, flag the card | Stays unresolved; verified on Databricks |
| A return arrives the next day (`RTST012026111700048`) | Deduct it on the return date | Deducted on the return date in the member-sales product |
| An online order is pending, then cancelled | Not counted as a sale | Counted only once its final status is completed, in the reconciliation; verified on Databricks |
| The product master spells one category two ways ("Skin Care", "Skincare") | One controlled category list | Not yet: both appear in the report |
| One store's stock feed is late (ST07) | Mark stock as stale | Not yet: no freshness targets declared |
| A stock file has conflicting duplicates (ST03) | Hold conflicting rows | Not yet: reduced to the latest row |
| A delivery records 48 received against 60 ordered (`PO-00001`) | Show the shortfall | Both quantities in Silver; no Gold product yet |

## Make the checks and limitations clear

- **Explain exclusions.** Quarantined rows keep the rule they broke; de-duplicated rows are visible as the difference between Bronze and Silver counts.
- **Label synthetic results.** Every figure here is an example, not operational or customer evidence.
- **Limit member exposure.** Names, phone numbers and emails stay in the CRM's Silver table; matching stores only a hash, and nothing personal reaches Gold. Member keys can still link people, so access and permitted uses must be agreed.
- **Do not claim causation.** Member spend around a promotion is observed; uplift needs a comparison group.

## Reuse engineering patterns across sources

Here, 72 contracts across six domains run through one set of drivers:

| Repeated work | Here |
| --- | --- |
| Ingestion configuration per source | Format, location and schema declared in each Bronze contract |
| Cleaning and casting in notebooks | Declared transformations in Silver contracts |
| Quality checks kept elsewhere | Rules in the contract; failures quarantined with the rule they broke |
| De-duplication rewritten per job | `deduplicate` with an explicit key and ordering |
| Matching rules hidden in code | The member-matching rule is a contract anyone can read |
| Deployment per job | One Databricks Asset Bundle for every system |

New connectors, custom logic and orchestration changes still need engineering. The loyalty-card, matching, member-sales, warehouse and reconciliation contracts were written by hand after the Lakehouse Studio export; they follow the same format and run through the same drivers.

## Work with an existing warehouse

The warehouse is an input, not something to replace. Its extracts and definitions come from the generator (`data/warehouse/`): `DW_MEMBER_DIM` (one row per CRM record), `DW_MEMBER_CARD` (active cards only), `DW_SALES_FACT`, `definitions.json` and `dependencies.json`.

The governed output sits beside it, not over it. `gold_fact_member_sales_daily` is a small table a report can read next to `DW_SALES_FACT`: the warehouse figure stays as it is, and the difference is explained by the bridge and the buckets. Where it should be delivered in another environment, and where member identity is already resolved there, are questions for the warehouse owner.

## Not built yet

- **Margin and repeat purchase.** Gross margin needs cost prices with effective dates, and a 30-day repeat rate needs at least 30 days after the offer for every member counted. The dataset has neither, so neither figure is shown.
- **Online orders linked to members.**
- **Stock freshness, conflicting-row holds and supplier shortfall products** (see the gaps above).

## What this is not

LakeWell-Retail is a reference project with synthetic data. It shows the pattern; it does not prove production performance, financial accuracy or regulatory compliance. Confirm business definitions, permissions and service levels with the real owners before relying on any of it.

<sub>The diagram on this page is generated from the contracts by [`scripts/render_business_case_diagrams.py`](../scripts/render_business_case_diagrams.py). Re-run it after changing contracts.</sub>
