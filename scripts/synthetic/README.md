# Synthetic data generator bundle (LakeLogic Synthetic v2)

Source: lakehouse design bp:snap-9023f849ea0e438c r1
Generated at: revision:see .lakelogic/project.yaml seal:see .lakelogic/project.yaml
Generator: lakelogic DataGenerator v2.8.2

## Fidelity profile: contract-derived

This bundle ships a **deterministic seeded generator**, not synthetic rows. It was built
from the contract **schemas only** — **no production rows were read** — so it can be shared
freely: no synthetic data crosses a boundary until *you* run `generate.py` locally.

Values are contract-derived: the generator uses semantic hints from column names (email,
name, phone, address, ...) and type-correct fakes otherwise. This is NOT profile- or
sample-informed fidelity (those are later, separately-governed modes); no distribution or
value from your production data informs these fakes.

## Permanent synthetic classification

Every artifact produced by this bundle is **synthetic, permanently** (ADR-0011 decision 6:
synthetic is not the same as anonymised). Do not re-classify generated data as production.

## PII / masked columns

Columns flagged `pii` / `sensitive` in the contracts carry a `masking` strategy. Run the
generated frames through `lakelogic.DataProcessor(<contract>).run(df)` to apply masking by
construction (`redact` -> `***REDACTED***`, `hash` -> pseudonym). The generator emits
semantically-shaped fakes for these columns; it never emits a real identifier.

## Staged rollout (use synthetic BEFORE real data)

Run any exported pipeline against THIS synthetic data first, staged:
`dry_run` -> `ddl_only` -> `live` — validate the design on synthetic before pointing it at
production. Injected-invalid rows (`invalid_ratio=0.0`) let you prove your
quality gates quarantine bad rows.

## Contents

  - `generate.py` — the standalone generator (needs `pip install lakelogic`)
  - `config.json` — the pinned config (seed, rows, window, relationships)
  - `contracts/*.yaml` — the contracts (deterministically serialized, once; the canonical source of truth)

## Config

  - seed: 7
  - rows_per_table: 100
  - invalid_ratio: 0.0
  - window: 2020-01-01T00:00:00 .. 2025-01-01T00:00:00 (module default)

## Tables

  - bronze_crm_member
  - bronze_documents_delivery_note_line
  - bronze_masters_price_list
  - bronze_masters_product
  - bronze_masters_promotion
  - bronze_masters_store
  - bronze_online_order
  - bronze_online_order_event
  - bronze_online_order_line
  - bronze_pos_transaction
  - bronze_pos_transaction_line
  - bronze_procurement_purchase_order_line
  - bronze_procurement_supplier
  - bronze_receiving_goods_receipt_line
  - bronze_stock_movement
  - bronze_stock_snapshot
  - gold_dim_crm_member
  - gold_dim_crm_member_status
  - gold_dim_date
  - gold_dim_event_type
  - gold_dim_movement_type
  - gold_dim_online_order_event_status
  - gold_dim_online_order_status
  - gold_dim_product
  - gold_dim_promotion
  - gold_dim_store
  - gold_dim_supplier
  - gold_dim_tender
  - gold_fact_delivery_note_line
  - gold_fact_delivery_note_line_daily
  - gold_fact_goods_receipt_line
  - gold_fact_goods_receipt_line_daily
  - gold_fact_online_order
  - gold_fact_online_order_event
  - gold_fact_online_order_line
  - gold_fact_pos_transaction
  - gold_fact_pos_transaction_line
  - gold_fact_price_list
  - gold_fact_price_list_daily
  - gold_fact_purchase_order_line
  - gold_fact_purchase_order_line_daily
  - gold_fact_stock_movement
  - gold_fact_stock_movement_daily
  - gold_fact_stock_snapshot
  - gold_fact_stock_snapshot_daily
  - gold_pos_dim_pos_code
  - silver_crm_member
  - silver_documents_delivery_note_line
  - silver_masters_price_list
  - silver_masters_product
  - silver_masters_promotion
  - silver_masters_store
  - silver_online_order
  - silver_online_order_event
  - silver_online_order_line
  - silver_pos_transaction
  - silver_pos_transaction_line
  - silver_procurement_purchase_order_line
  - silver_procurement_supplier
  - silver_receiving_goods_receipt_line
  - silver_stock_movement
  - silver_stock_snapshot
