# LakeWell-Retail: A governed retail lakehouse on Databricks

**Build a retail lakehouse where sales, stock and supplier figures can be explained.**

A runnable reference project for reporting, analytics and AI, powered by LakeLogic and executable data contracts.

Every new source adds engineering work. When teams build ingestion, transformation and quality checks differently, maintenance grows, definitions drift, and finance ends up with two net-sales figures and no way to say which is right.

**LakeLogic Core standardises ingestion, transformation, validation and materialisation through executable data contracts.** Schemas, ownership, quality rules and de-duplication sit alongside processing definitions, so every source follows the same pattern.

LakeWell-Retail is a fictional health and beauty retailer with stores, an online shop, a membership programme and an existing warehouse. It spans six domains and Bronze, Silver and Gold layers, processing CSV, JSON and Parquet through batch pipelines, with Unity Catalog for governance, Delta Lake for storage and Databricks Workflows for orchestration. All data is synthetic.

**New here?** Start with [the business case](docs/business-case.md): who owns what, the business ontology, and two ten-minute stories, "How much of the sales figure can be tied to members?" and "Why do the sales figures differ?".

Domains: Sales, Members, Products, Inventory, Suppliers and Reference, one Unity Catalog catalog each. [The full blueprint](docs/blueprint.md) covers the sources, planted issues and the cross-domain products still to build.

## What you can learn

| Your focus | What to inspect |
| --- | --- |
| Finance | Two net-sales definitions side by side, and the rules that separate them |
| Architecture | Domain boundaries, shared keys and the gaps between domains |
| Engineering | Contract-driven ingestion, de-duplication, quarantine and orchestration |
| Governance | Ownership per domain, quality rules and member consent fields |
| Platform delivery | One Asset Bundle for every system, with environment configuration |

## Use this blueprint on a client project

Start with one source and one business-facing data product. Reuse the contract structure, processing patterns and deployment workflows, then agree the definitions, quality rules and service levels with the client's team, and map them to the warehouse they already run.

This repository is [Apache 2.0 licensed](LICENSE); retain the required notices when reusing it.

## Run the example

Use isolated demo catalogs. Before you start, you need:

- A Databricks workspace with Unity Catalog and serverless compute.
- An authenticated Databricks CLI for the intended workspace.
- Permission to create the `lakewell_retail_dev_*` catalogs, schemas and Volumes, or an administrator to prepare them.
- A budget for cloud usage.

**Before deploying:** review [bundle variables and the dev target](platform/databricks/databricks.yml). Synthetic inputs need no live source-system credentials.

```bash
cd platform/databricks
./deploy.sh dev
```

Windows PowerShell:

```powershell
Set-Location platform/databricks
.\deploy.ps1 -Target dev
```

Then run **`pl_data_00_mesh_orchestrator`** in Databricks Workflows. It seeds each system's landing folder with sample rows generated from its Bronze contract, then runs every system's Bronze, Silver and Gold in dependency order.

**Check parameters before running or rerunning:** demo pipelines can reset selected layers. Do not run reset-oriented jobs against production tables.

[Run on Databricks: full steps](docs/run-on-databricks.md)

### Generate the richer retail data

The contract seed gives every table a few days of plain sample rows. For the planted issues and expected figures in the business case, use the retail generator:

```bash
cd scripts/retail_data
python -m generators.generate --scale small --out ../../data     # 12 stores, 300 products, 4,000 members, 14 days
python -m pytest tests -q
```

The same seed reproduces the inputs. `data/manifest.json` lists each planted issue, its keys, the expected net sales under both definitions, the reconciliation bridge and the member buckets before and after the replay.

To run it on Databricks, copy each `data/landing/<domain>/<system>/<table>/` (with its `y_YYYY/m_MM/d_DD/h_HH/` date folders, the layout every Bronze contract reads) into `/Volumes/lakewell_retail_dev_<domain>/files/landing/<system>/<table>/`, then run, in order: `pl_data_members_crm` and `pl_data_products_masters`, then `pl_data_sales_online` and `pl_data_sales_pos`, then `pl_data_sales_warehouse`.

### Run the exception replay live

Start from the state above: ST09 shows 39.8% of its sales matched to members and 15.1% unresolved. Then land the approved card mapping and rebuild the two products that read it:

```bash
databricks fs cp data/replay/members/crm/crm_card_mapping/y_2026/m_11/d_25/h_09/approved_2026-11-25.csv \
  dbfs:/Volumes/lakewell_retail_dev_members/files/landing/crm/crm_card_mapping/y_2026/m_11/d_25/h_09/approved_2026-11-25.csv
cd platform/databricks
databricks bundle run members_crm -t dev
databricks bundle run sales_pos -t dev --params run_bronze=false,run_silver=false,reset_layers=gold
```

ST09 rises to 54.9% matched; unresolved store sales fall from ฿124,675.70 to ฿865.42 (the one card nobody approved); store net sales stay ฿10,003,162.64. To reset, move the mapping file out of the landing folder and run both jobs again with `reset_layers=bronze,silver,gold` for CRM.

## Evidence and limitations

- **What has run on the generator's data:** Membership CRM (members, loyalty cards, approved card mappings, member matching), Store POS, Online shop, Product master and the existing warehouse's sales extract, end to end on Databricks. The member-sales product and the warehouse-to-Finance reconciliation match the generator's expected figures to the satang, including the skincare offer and the state before and after the approved card mapping ([the member story](docs/business-case.md#how-much-of-the-sales-figure-can-be-tied-to-members)).
- **What has run on contract-seeded sample data only:** the other systems (two days of plain rows). 9 of 10 completed; supplier delivery notes did not. Contract descriptions came through as Unity Catalog comments, using a LakeLogic Core build not yet released.
- **What has not:** stock and supplier figures from the generator, online orders linked to members, margin and repeat purchase, and freshness targets ([not built yet](docs/business-case.md#not-built-yet)).
- Configured row failures enter quarantine; dataset gates and execution errors can stop a run.
- Synthetic tests do not establish production performance, security or financial correctness. Review permissions, service levels, recovery and costs before production use.

## Repository layout

| Folder | What it holds |
| --- | --- |
| `contracts/` | 75 contracts, by domain and system, exported from Lakehouse Studio; the ones for loyalty cards, member matching, member sales, the warehouse extract and the reconciliation were written by hand |
| `platform/databricks/` | The Asset Bundle: jobs, notebooks and deploy scripts |
| `platform/reports/` | The Power BI semantic model (`sm_lakewell_retail_member_sales.SemanticModel`, DirectQuery to the Databricks Gold tables) and report (`rpt_lakewell_retail_member_trading.Report`), in Fabric's git format, with `deploy_to_fabric.py` |
| `scripts/synthetic/` | Contract-driven sample data for each Bronze table |
| `scripts/retail_data/` | The retail generator with planted issues and expected figures, and its tests |
| `docs/` | Business case, blueprint, run guide and the source systems' DDL (`docs/source-ddl/`) |

## Explore further

[Contract specification](https://github.com/LakeLogic/open-lakehouse-contract) | [LakeLogic Core runtime](https://github.com/LakeLogic/LakeLogic) | [RideFlow, the same pattern for ride-hailing](https://github.com/LakeLogic/lakelogic-rideflow-databricks-governed-lakehouse)

Generation identifiers below record the original Studio export; later edits are not attested by the hash.

<sub>Generated by LakeLogic Lakehouse Studio · revision chv1:76c639ba4fa0c47f0dc3d38d0d252a5a83e25bf1be192620b7643c79314e0c92 · governance seal sha256:458686e33348a10e5598603e32d6ad48cd45da5c4c2d47e9311219748d9d0ebd · source snap-9023f849ea0e438c</sub>
