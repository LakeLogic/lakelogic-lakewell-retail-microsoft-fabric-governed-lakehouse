"""Every planted issue must really be in the generated data, and the same seed must give the same bytes."""
import csv
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from generators.generate import generate, tree_hash  # noqa: E402


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    out = str(tmp_path_factory.mktemp("retail"))
    m = generate(os.environ.get("RETAIL_SCALE", "small"), out, 20261125)
    return out, m


def rows(out, rel):
    with open(os.path.join(out, rel), encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def events(out, rel):
    with open(os.path.join(out, rel), encoding="utf-8") as fh:
        return [json.loads(l) for l in fh if l.strip()]


def test_same_seed_same_bytes(tmp_path):
    a, b = str(tmp_path / "a"), str(tmp_path / "b")
    os.makedirs(a), os.makedirs(b)
    generate("small", a, 7)
    generate("small", b, 7)
    assert tree_hash(a) == tree_hash(b)


def test_every_planted_issue_listed(data):
    _, m = data
    for n in ["1_", "2_", "3_", "4_", "5_", "6_", "7_", "8_", "9_", "10_"]:
        assert any(k.startswith(n) for k in m["planted"]), n
    assert m["synthetic"] is True


def test_all_emails_are_example_test(data):
    out, m = data
    for f in (x for x in os.listdir(os.path.join(out, "crm")) if x.startswith("members_")):
        for r in rows(out, f"crm/{f}"):
            assert r["email"].lower().endswith("@example.test")


def test_duplicate_member_matches_on_email_and_phone(data):
    out, m = data
    a_id, b_id = m["planted"]["1_duplicate_member"]["crm_ids"]
    allm = {r["crm_member_id"]: r for f in os.listdir(os.path.join(out, "crm")) if f.startswith("members_") for r in rows(out, f"crm/{f}")}
    a, b = allm[a_id], allm[b_id]
    assert a["email"].lower() == b["email"].lower() and a["email"] != b["email"]
    assert "+66" + a["phone"][1:] == b["phone"]


def test_non_member_and_unknown_member(data):
    out, m = data
    allm = {r["crm_member_id"] for f in os.listdir(os.path.join(out, "crm")) if f.startswith("members_") for r in rows(out, f"crm/{f}")}
    ev = {e["txn_id"]: e for f in os.listdir(os.path.join(out, "pos")) for e in events(out, f"pos/{f}")}
    assert ev[m["planted"]["2_non_member_sale"]["txn_id"]]["member_ref"] is None
    ref = ev[m["planted"]["3_unknown_member"]["txn_id"]]["member_ref"]
    cards = {r["card_no"] for f in os.listdir(os.path.join(out, "crm")) if f.startswith("cards_") for r in rows(out, f"crm/{f}")}
    assert ref and ref not in cards and ref not in allm


def test_a_replaced_card_still_maps_to_its_member(data):
    out, m = data
    p = m["planted"]["6b_replaced_card_scanned"]
    cards = {r["card_no"]: r for f in os.listdir(os.path.join(out, "crm")) if f.startswith("cards_") for r in rows(out, f"crm/{f}")}
    old = cards[p["card_no"]]
    assert old["status"] == "Replaced" and old["crm_member_id"] == p["crm_member_id"]
    assert cards[old["replaced_by"]]["crm_member_id"] == p["crm_member_id"]
    # the warehouse maps active cards only, so it loses this member
    dw = {r["CARD_NO"] for r in rows(out, "warehouse/DW_MEMBER_CARD.csv")}
    assert p["card_no"] not in dw


def test_every_till_member_reference_is_a_card_number(data):
    out, m = data
    refs = {e["member_ref"] for f in os.listdir(os.path.join(out, "pos")) for e in events(out, f"pos/{f}") if e["member_ref"]}
    assert refs and all(r.isdigit() and len(r) == 16 for r in refs)


def test_member_split_adds_up_and_people_are_fewer_than_records(data):
    out, m = data
    e = m["expected"]
    store = sum(v for k, v in e["member_sales_baht"].items() if k.startswith("store_"))
    online = e["member_sales_baht"]["online_no_member_key"]
    assert abs(store + online - sum(e["net_sales_agreed_baht"].values())) < 1
    assert e["members"]["people"] < e["members"]["crm_records"]


def test_duplicate_transaction_twice_in_same_file(data):
    out, m = data
    p = m["planted"]["4_duplicate_transaction"]
    ids = [e["txn_id"] for e in events(out, p["file"])]
    assert ids.count(p["txn_id"]) == 2


def test_return_arrives_next_day(data):
    out, m = data
    p = m["planted"]["5_next_day_return"]
    from datetime import date, timedelta
    sale = date.fromisoformat(p["sale_date"])
    ret_file = f"pos/events_{(sale + timedelta(days=1)).isoformat()}.jsonl"
    assert p["return_date"] == (sale + timedelta(days=1)).isoformat()
    assert any(e["txn_id"] == p["return_txn_id"] and e["original_txn_id"] == p["original_txn_id"] for e in events(out, ret_file))


def test_late_stock_feed_missing_while_others_present(data):
    out, m = data
    p = m["planted"]["6_late_stock_feed"]
    assert not os.path.exists(os.path.join(out, p["missing_file"]))
    last = os.path.basename(p["missing_file"]).replace("stock_snapshot_", "").replace(".csv", "")
    present = [s for s in os.listdir(os.path.join(out, "stock")) if os.path.isdir(os.path.join(out, "stock", s))]
    assert len(present) >= 10 and any(os.path.exists(os.path.join(out, "stock", s, f"stock_snapshot_{last}.csv")) for s in present)


def test_duplicate_stock_rows(data):
    out, m = data
    p = m["planted"]["7_duplicate_stock_rows"]
    r = rows(out, p["file"])
    keys = [(x["store_code"], x["stock_code"]) for x in r]
    assert len(keys) - len(set(keys)) == p["identical_duplicates"] + p["conflicting_duplicates"]


def test_column_change_dependency_recorded(data):
    out, m = data
    deps = json.load(open(os.path.join(out, "warehouse/dependencies.json"), encoding="utf-8"))
    hit = [r["report"] for r in deps["reports"] if "DW_PRODUCT_DIM.CATEGORY_NM" in r["reads"]]
    assert hit == m["planted"]["8_column_change_affects_report"]["affected_reports"]


def test_pending_orders_later_cancelled(data):
    out, m = data
    ids = m["planted"]["9_online_order_counted_before_completion"]["pending_then_cancelled"]
    assert ids
    first, final = {}, {}
    for f in sorted(os.listdir(os.path.join(out, "online"))):
        for e in json.load(open(os.path.join(out, "online", f), encoding="utf-8")):
            if e["event"] == "order":
                first[e["order_id"]] = e["status"]
            elif e["event"] == "status_update":
                final[e["order_id"]] = e["status"]
    assert all(first[i] == "pending" and final[i] == "cancelled" for i in ids)


def test_delivery_note_differs_from_purchase_order(data):
    pdfplumber = pytest.importorskip("pdfplumber")
    out, m = data
    p = m["planted"]["10_delivery_differs_from_order"]
    with pdfplumber.open(os.path.join(out, p["delivery_note"])) as pdf:
        text = pdf.pages[0].extract_text()
    assert f"Purchase order: {p['po_id']}" in text
    # The lines are a ruled SKU / Delivered qty table (read by the documents contract with pdfplumber).
    assert "SKU Delivered qty" in text and f"{p['sku']} {p['delivered']}" in text
    po = [r for r in rows(out, "suppliers/purchase_orders.csv") if r["po_id"] == p["po_id"] and r["sku"] == p["sku"]][0]
    assert int(po["ordered_qty"]) == p["ordered"] != p["delivered"]


def test_goods_receipt_books_the_shortfall(data):
    out, m = data
    p = m["planted"]["10_delivery_differs_from_order"]
    gr = [r for r in rows(out, "suppliers/goods_receipts.csv") if r["po_id"] == p["po_id"] and r["sku"] == p["sku"]]
    assert len(gr) == 1 and int(gr[0]["received_qty"]) == p["delivered"]
    assert gr[0]["delivery_note_no"] in p["delivery_note"]


def test_two_net_sales_definitions_disagree(data):
    _, m = data
    a, w = m["expected"]["net_sales_agreed_baht"], m["expected"]["net_sales_existing_warehouse_baht"]
    assert any(abs(a[d] - w[d]) > 1 for d in a)


def test_reconciliation_bridge_closes_with_no_residual(data):
    out, m = data
    b = m["expected"]["reconciliation_bridge_baht"]
    assert abs(b["existing_warehouse"] + sum(s["baht"] for s in b["steps"]) - b["illustrative_finance_definition"]) < 0.01
    assert b["residual"] == 0
    assert {s["kind"] for s in b["steps"]} == {"correction", "scope", "policy"}


def test_replay_moves_only_unresolved_sales_and_keeps_the_total(data):
    out, m = data
    e = m["expected"]["member_buckets_store_baht"]
    before, after = e["before_replay"], e["after_replay"]
    assert abs(sum(before.values()) - sum(after.values())) < 0.01
    assert after["no_member_id_captured"] == before["no_member_id_captured"]
    assert after["unresolved_member_reference"] < before["unresolved_member_reference"]
    assert after["unresolved_member_reference"] > 0  # the unknown card has no approved mapping and stays unresolved


def test_the_backlog_store_stands_out(data):
    out, m = data
    by_store = m["expected"]["member_buckets_store_baht"]["by_store"]
    worst = max(by_store, key=lambda st: by_store[st]["unresolved_member_reference"])
    assert worst == m["planted"]["6c_card_backlog_store"]["store"]


def test_the_warehouse_extract_adds_up_to_the_warehouse_figure(data):
    out, m = data
    total = sum(float(r["NET_AMT"]) for r in rows(out, "warehouse/DW_SALES_FACT.csv"))
    assert abs(total - m["expected"]["reconciliation_bridge_baht"]["existing_warehouse"]) < 0.01


def test_landing_files_sit_under_the_date_folders_the_bronze_contracts_read(data):
    """Every Bronze contract reads `partition: format: y_%Y/m_%m/d_%d/h_%H`, so every landing
    and replay file sits four date folders below its table folder."""
    import re
    out, _ = data
    pattern = re.compile(r"^(landing/[^/]+/[^/]+/[^/]+|replay/[^/]+/[^/]+/[^/]+)/y_\d{4}/m_\d{2}/d_\d{2}/h_\d{2}/[^/]+$")
    landed = []
    for root, _dirs, files in os.walk(out):
        for f in files:
            rel = os.path.relpath(os.path.join(root, f), out).replace("\\", "/")
            if rel.startswith(("landing/", "replay/")):
                landed.append(rel)
                assert pattern.match(rel), rel
    assert landed
    # Streamed feeds land one JSON Lines file per minute, in the hour folder of their events.
    import re as _re
    assert any(_re.search(r"/sales/pos/pos_transaction/y_2026/m_11/d_25/h_(\d{2})/pos_transaction_2026-11-25T\1-\d{2}\.jsonl$", p)
               for p in landed)
    assert any("/suppliers/documents/delivery_note_line/" in p and p.endswith(".pdf") for p in landed)
    assert any("/sales/feedback/customer_feedback/" in p for p in landed)
