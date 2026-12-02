"""Synthetic data for the LakeWell-Retail blueprint. ILLUSTRATIVE: every value is made up.

    cd scripts/retail_data && python -m generators.generate --scale small --out ../../data --seed 20261125

Writes one folder per source under <out>/, plus <out>/manifest.json, which lists every planted issue
with the keys needed to find it, and the expected daily net sales under the agreed definition and
under the "existing warehouse" definition. The same seed always produces the same bytes.

Sources (landing layout)
    crm/members_<date>.csv                       daily CSV export
    crm/cards_<date>.csv                         loyalty cards: the number the till scans, mapped to a member
    pos/events_<date>.jsonl                      store POS events (one JSON object per line)
    online/orders_<date>.json                    online shop events (JSON array)
    stock/<store>/stock_snapshot_<date>.csv|.parquet   per-store stock feed
    stock/movements_<date>.csv                   stock movements, all stores
    masters/{stores,products,price_list,promotions,suppliers}.csv
    suppliers/purchase_orders.csv, suppliers/goods_receipts.csv, suppliers/delivery_notes/DN-<n>.pdf
    warehouse/                                   the "existing warehouse": DDL, extracts, definitions, dependencies
    landing/<domain>/<system>/<table>/y_YYYY/m_MM/d_DD/h_HH/   the same data shaped like the Bronze contracts, ready to copy into the Volumes
    replay/members/crm/crm_card_mapping/y_.../  an approved card mapping, landed only to demonstrate an exception replay
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from .pdf import write_text_pdf

END = date(2026, 11, 25)
TZ = timezone(timedelta(hours=7))  # Asia/Bangkok
#: The shortest run that still holds every planted case (the late return lands on day 6).
MIN_DAYS = 7

#: Stock and supplier feeds cover the last this-many days: their story (stock-outs, short deliveries)
#: needs months, not years, and daily per-store snapshots are the bulkiest data.
OPS_DAYS = 180
#: How streamed history lands: "minute" (one file per minute of events, the live feed) or "day"
#: (one file per day, as a broker sink compacts history; a 2-year backfill is ~730 files a feed).
STREAM_GRAIN = "minute"
#: Busier days, Thailand: New Year, Songkran, the 11.11 and 12.12 online sales, December.
#: None falls in the 12-25 November test windows, so their figures do not move.
SEASON = {(1, 1): 0.6, (4, 13): 1.4, (4, 14): 1.4, (4, 15): 1.3, (11, 11): 1.5, (12, 12): 1.5}


def season(d: date) -> float:
    """How much busier than usual a day is (1.0 = a normal day)."""
    return SEASON.get((d.month, d.day), 1.15 if d.month == 12 else 1.0)

SCALES = {
    "small": dict(stores=12, products=300, members=4000, days=14, txns=40, assortment=150),
    "medium": dict(stores=30, products=2000, members=40000, days=30, txns=120, assortment=400),
}
CATEGORIES = ["Skincare", "Haircare", "Vitamins & Supplements", "Baby", "Personal care", "Cosmetics", "Health devices"]
TH_WORD = {"Skincare": "ผลิตภัณฑ์บำรุงผิว", "Haircare": "ผลิตภัณฑ์ดูแลเส้นผม", "Vitamins & Supplements": "วิตามินและอาหารเสริม",
           "Baby": "ผลิตภัณฑ์เด็ก", "Personal care": "ดูแลส่วนตัว", "Cosmetics": "เครื่องสำอาง", "Health devices": "อุปกรณ์สุขภาพ"}
BRANDS = ["Lumina", "Aoi", "NaturaLeaf", "PureDay", "Kaew", "Sabai", "MinoCare", "Orchid & Co", "BlueTide", "Hana"]
FIRST = ["Somchai", "Malee", "Anan", "Pim", "Niran", "Siri", "Kanda", "Preecha", "Lek", "Mali", "Thanin", "Ploy", "Chai", "Nok", "Arun", "Dao"]
LAST = ["Srisai", "Wong", "Chaiyo", "Boon", "Kaew", "Sang", "Rattan", "Mee", "Thong", "Suk", "Dee", "Lert", "Pan", "Yim"]
SUPPLIERS = ["Siam Beauty Supply", "Chao Phraya Health", "Andaman Personal Care", "Lanna Naturals", "Isan Wholesale"]
REGIONS = ["Bangkok", "Central", "North", "Northeast", "South", "East"]
FORMATS = ["Mall", "Street", "Hypermarket"]
#: The twelve stores, named for their town. member: the chance a till sale carries a loyalty card
#: (10-30%: highest in malls and long-established city stores, lowest in hypermarkets and the
#: tourist towns, where most shoppers are visitors). volume: busier than an average store (1.0).
STORE_PLAN = [
    ("Siam Square", "Bangkok", "Mall", 0.28, 1.45),
    ("Sukhumvit", "Bangkok", "Street", 0.24, 1.25),
    ("Bang Na", "Bangkok", "Hypermarket", 0.17, 1.35),
    ("Nonthaburi", "Central", "Hypermarket", 0.15, 1.10),
    ("Ayutthaya", "Central", "Street", 0.19, 0.75),
    ("Chiang Mai Nimman", "North", "Mall", 0.25, 1.05),
    ("Chiang Rai", "North", "Street", 0.18, 0.70),
    ("Khon Kaen", "Northeast", "Mall", 0.22, 0.90),
    ("Udon Thani", "Northeast", "Hypermarket", 0.14, 0.85),
    ("Phuket Patong", "South", "Street", 0.11, 1.00),
    ("Hat Yai", "South", "Mall", 0.21, 0.90),
    ("Pattaya", "East", "Street", 0.12, 0.95),
]
#: Seasonal promotions: a whole category on offer for Thailand's busiest shopping days.
SEASONAL_PROMOS = [("SONGKRAN", 4, 13, 4, "Personal care", 20), ("1111", 11, 11, 1, "Cosmetics", 25),
                   ("1212", 12, 12, 1, "Health devices", 25), ("NEWYEAR", 12, 29, 4, "Vitamins & Supplements", 15)]


def bkk(d: date, hour: int, minute: int, second: int = 0) -> str:
    return datetime(d.year, d.month, d.day, hour, minute, second, tzinfo=TZ).isoformat()


def vat_ex(gross_satang: int) -> int:
    """Gross (VAT 7% included) to net of VAT, in satang, rounded half up."""
    sign = -1 if gross_satang < 0 else 1
    return sign * ((abs(gross_satang) * 100 + 53) // 107)


#: The Bronze contracts read landing as `y_%Y/m_%m/d_%d/h_%H` folders; a daily feed lands at 06:00.
FEED_HOUR = 6


def landed(table_dir: str, day: date, filename: str, hour: int = FEED_HOUR) -> str:
    """A landing file under its date folders: `<table>/y_2026/m_11/d_18/h_06/<file>`."""
    return f"{table_dir}/y_{day:%Y}/m_{day:%m}/d_{day:%d}/h_{hour:02d}/{filename}"


def stream_files(W: "Writer", table_dir: str, day: date, stem: str, rows) -> None:
    """Write an event feed the way a broker's storage sink lands it: one JSON Lines file per
    minute of event time, under that hour's folder (`.../h_09/pos_transaction_2026-11-25T09-14.jsonl`).
    ``rows`` are ``(event_ts, record)`` pairs; a child row (a till line, an order line) carries
    its parent event's time, so it lands in the same minute as the event it belongs to."""
    if STREAM_GRAIN == "day":  # history: one file per day, under h_00
        recs = [rec for _, rec in rows]
        if recs:
            W.text(landed(table_dir, day, f"{stem}_{day.isoformat()}.jsonl", hour=0),
                   "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs))
        return
    by_minute: dict[str, list] = {}
    for ts, rec in rows:
        by_minute.setdefault(str(ts)[11:16], []).append(rec)  # "HH:MM" of the local timestamp
    for hm in sorted(by_minute):
        hour = int(hm[:2])
        W.text(landed(table_dir, day, f"{stem}_{day.isoformat()}T{hm.replace(':', '-')}.jsonl", hour=hour),
               "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in by_minute[hm]))


class Writer:
    def __init__(self, root: str):
        self.root = root
        self.files: list[str] = []

    def path(self, *parts: str) -> str:
        p = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        self.files.append(os.path.relpath(p, self.root).replace("\\", "/"))
        return p

    def csv(self, rel: str, header: list[str], rows) -> None:
        with open(self.path(*rel.split("/")), "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)

    def text(self, rel: str, body: str) -> None:
        with open(self.path(*rel.split("/")), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(body)


def generate(scale: str, out: str, seed: int, days: int | None = None, stream_grain: str = "minute",
             ops_days: int = OPS_DAYS) -> dict:
    # `days` overrides the scale's period, so one scale runs a 2-day check, the 14-day baseline
    # and a 2-year history with the same stores, products and members.
    cfg = dict(SCALES[scale], **({"days": days} if days else {}))
    if cfg["days"] < MIN_DAYS:
        raise ValueError(f"at least {MIN_DAYS} days: the planted cases need them (a return made the day after its sale, on day 6)")
    rng = random.Random(seed)
    global STREAM_GRAIN
    STREAM_GRAIN = stream_grain
    W = Writer(out)
    days = [END - timedelta(days=cfg["days"] - 1 - i) for i in range(cfg["days"])]
    START = days[0]
    manifest: dict = {"synthetic": True, "label": "Illustrative blueprint. All data is synthetic.", "seed": seed, "scale": scale, "days": cfg["days"],
                      "window": [START.isoformat(), END.isoformat()], "planted": {}, "expected": {}}

    # ---------------------------------------------------------------- masters
    plan = [STORE_PLAN[i] if i < len(STORE_PLAN) else (f"Store {i + 1:02d}", REGIONS[i % len(REGIONS)], FORMATS[i % len(FORMATS)], 0.18, 1.0)
            for i in range(cfg["stores"])]
    stores = [dict(code=f"ST{i + 1:02d}", name=f"LakeWell {town}", region=region, fmt=fmt, member=member, volume=volume,
                   opened=(date(2015, 1, 1) + timedelta(days=97 * i)).isoformat())
              for i, (town, region, fmt, member, volume) in enumerate(plan)]
    member_chance = {s["code"]: s["member"] for s in stores}
    products = []
    for i in range(cfg["products"]):
        cat = CATEGORIES[i % len(CATEGORIES)]
        # classification is inconsistent in the master on purpose: about 8% of Skincare rows say "Skin Care"
        label = "Skin Care" if cat == "Skincare" and rng.random() < 0.08 else cat
        products.append(dict(sku=f"SKU{i + 1:06d}", pos=f"P{1000000 + i}", stock=f"S-{i + 1:05d}",
                             name=f"{rng.choice(BRANDS)} {cat.split()[0]} {i + 1:04d}", th=f"{TH_WORD[cat]} {i + 1:04d}",
                             brand=BRANDS[i % len(BRANDS)], cat=label, true_cat=cat, vat="V7",
                             price=rng.randrange(3500, 89900, 100), supplier=SUPPLIERS[i % len(SUPPLIERS)]))
    by_sku = {p["sku"]: p for p in products}
    by_pos = {p["pos"]: p for p in products}
    promo_product = next(p for p in products if p["true_cat"] == "Skincare")
    # 18-21 November in any run of 8 days or more; a shorter check run puts it on its last days.
    promo_days = set(days[-8:-4]) if len(days) >= 8 else set(days[-4:])  # noqa: the 7-day check run
    promo_pct = 20
    # The promotion calendar, from its own RNG so changing it moves no other figure:
    # PROMO-SKIN-01 (the story the report follows), a 4-day offer on three products every month
    # (4th-7th, the category rotating), and the seasonal whole-category offers. No two overlap.
    prng = random.Random(seed + 13)
    promos = [dict(promo_id="PROMO-SKIN-01", skus=[promo_product["sku"]], days=sorted(promo_days), pct=promo_pct)]
    in_window = set(days)
    months = sorted({(d.year, d.month) for d in days})
    for k, (y, mo) in enumerate(months):
        cat = CATEGORIES[k % len(CATEGORIES)]
        pdays = [date(y, mo, dd) for dd in range(4, 8) if date(y, mo, dd) in in_window]
        if pdays:
            pool = [p for p in products if p["true_cat"] == cat and p is not promo_product]
            promos.append(dict(promo_id=f"PROMO-{y}-{mo:02d}-{cat.split()[0].upper()}",
                               skus=[p["sku"] for p in prng.sample(pool, min(3, len(pool)))], days=pdays,
                               pct=prng.choice([10, 15, 20, 25])))
    for name, mo, dd, length, cat, pct in SEASONAL_PROMOS:
        for y in sorted({d.year for d in days}):
            pdays = [x for x in (date(y, mo, dd) + timedelta(days=i) for i in range(length)) if x in in_window]
            if pdays:
                promos.append(dict(promo_id=f"PROMO-{name}-{y}", skus=[p["sku"] for p in products if p["true_cat"] == cat],
                                   days=pdays, pct=pct))
    promo_on: dict[date, dict[str, int]] = defaultdict(dict)  # day -> sku -> discount %
    for pr in promos:
        for d in pr["days"]:
            for sku in pr["skus"]:
                assert sku not in promo_on[d], f"two promotions on {sku} on {d}"
                promo_on[d][sku] = pr["pct"]
    promo_rows = [[pr["promo_id"], sku, min(pr["days"]).isoformat(), max(pr["days"]).isoformat(), pr["pct"]]
                  for pr in promos for sku in pr["skus"]]

    W.csv("masters/stores.csv", ["store_code", "store_name", "region", "format", "opened_date"],
          [[s["code"], s["name"], s["region"], s["fmt"], s["opened"]] for s in stores])
    # The same store master, landed for the Bronze store contract: the tills' ST01-ST12 with
    # region and format, so reports can name stores instead of showing codes.
    W.csv(landed("landing/inventory/masters/store", END, "stores.csv"), ["store_code", "store_name", "region", "format", "opened_date"],
          [[s["code"], s["name"], s["region"], s["fmt"], s["opened"]] for s in stores])
    W.csv("masters/products.csv", ["sku", "pos_code", "stock_code", "name_en", "name_th", "brand", "category", "vat_code", "supplier_name"],
          [[p["sku"], p["pos"], p["stock"], p["name"], p["th"], p["brand"], p["cat"], p["vat"], p["supplier"]] for p in products])
    price_rows = [[p["sku"], START.isoformat(), f"{p['price'] / 100:.2f}"] for p in products]
    for p in rng.sample(products, max(3, len(products) // 50)):  # a few mid-window price changes
        p["price_after"] = p["price"] + 1000
        p["price_change_day"] = days[len(days) // 2]
        price_rows.append([p["sku"], p["price_change_day"].isoformat(), f"{p['price_after'] / 100:.2f}"])
    W.csv("masters/price_list.csv", ["sku", "effective_from", "price_baht"], price_rows)
    W.csv("masters/promotions.csv", ["promo_id", "sku", "start_date", "end_date", "discount_pct"],
          promo_rows)
    W.csv("masters/suppliers.csv", ["supplier_id", "supplier_name"], [[f"SUP{i + 1:02d}", n] for i, n in enumerate(SUPPLIERS)])
    # landing copies for the Products domain's Bronze contracts (same columns)
    W.csv(landed("landing/products/masters/product", END, "products.csv"),
          ["sku", "pos_code", "stock_code", "name_en", "name_th", "brand", "category", "vat_code", "supplier_name"],
          [[p["sku"], p["pos"], p["stock"], p["name"], p["th"], p["brand"], p["cat"], p["vat"], p["supplier"]] for p in products])
    W.csv(landed("landing/products/masters/price_list", END, "price_list.csv"), ["sku", "effective_from", "price_baht"], price_rows)
    W.csv(landed("landing/products/masters/promotion", END, "promotions.csv"), ["promo_id", "sku", "start_date", "end_date", "discount_pct"],
          promo_rows)
    sup_id ={n: f"SUP{i + 1:02d}" for i, n in enumerate(SUPPLIERS)}

    def price_of(p, d: date) -> int:
        return p["price_after"] if "price_change_day" in p and d >= p["price_change_day"] else p["price"]

    assortment = {}
    for s in stores:
        pool = [p for p in products if p is not promo_product]
        chosen = rng.sample(pool, min(cfg["assortment"], len(pool)))
        assortment[s["code"]] = [promo_product] + chosen

    # ---------------------------------------------------------------- members (CRM)
    members = []
    n_members = cfg["members"]
    later_joiners = max(3, n_members // 200)
    # Joiners during the period, capped at a third of members: over two years 20 a day made every
    # member a joiner, so nobody existed on the first day. 7 and 14 days never reach the cap.
    n_late = min(later_joiners * (len(days) - 1), n_members // 3)
    for i in range(n_members):
        late = i >= n_members - n_late
        join = days[1 + (i - (n_members - n_late)) % (len(days) - 1)] if late else \
            START - timedelta(days=rng.randrange(1, 1800))
        first, last = rng.choice(FIRST), rng.choice(LAST)
        members.append(dict(id=f"M{i + 1:06d}", name=f"{first} {last}", email=f"{first}.{last}{i + 1}@example.test".lower(),
                            phone=f"08{rng.randrange(10000000, 99999999)}", status=rng.choice(["Active"] * 8 + ["Lapsed"] * 2),
                            joined=join, c_mk=rng.choice(["Y", "Y", "N", ""]), c_pr=rng.choice(["Y", "N", ""]), c_sh=rng.choice(["N", "N", "Y", ""]),
                            merged_into=""))
    # Planted 1: a second record for the same person. Different id, upper-cased e-mail, +66 phone, joined later.
    a = members[10]
    b = dict(a, id=f"M{n_members + 1:06d}", email=a["email"].upper(), phone="+66" + a["phone"][1:], joined=days[2], merged_into="")
    members.append(b)
    # A properly mapped duplicate (explicit merged_into), so both cases exist.
    for k in range(20, 25):
        dup = dict(members[k], id=f"M{n_members + 2 + k - 20:06d}", joined=days[1], merged_into=members[k]["id"], status="Merged")
        members.append(dup)
    member_ids = {m["id"] for m in members}
    head = ["crm_member_id", "full_name", "email", "phone", "status", "joined_date", "consent_marketing", "consent_profiling",
            "consent_sharing", "merged_into"]
    for d in days:
        rows = [m for m in members if (m["joined"] <= START if d == START else m["joined"] == d)]
        W.csv(f"crm/members_{d.isoformat()}.csv", head,
              [[m["id"], m["name"], m["email"], m["phone"], m["status"], m["joined"].isoformat(), m["c_mk"], m["c_pr"], m["c_sh"], m["merged_into"]] for m in rows])

    # Loyalty cards: the till sees a card number, never a CRM id. Every member has one card; about 3% lost theirs
    # and were issued a replacement (old card Replaced, replaced_by = new card). The merged duplicates keep their
    # own cards, so a card can point at a Merged record. Own RNG, so adding cards changes no other figure.
    crng = random.Random(seed + 7)
    cards: list[dict] = []
    card_of: dict[str, str] = {}
    old_card_of: dict[str, str] = {}
    card_seq = [7000_0000_0000_0000]

    def next_card() -> str:
        card_seq[0] += crng.randrange(1, 40)
        return str(card_seq[0])

    for m in members:
        no = next_card()
        cards.append(dict(card_no=no, member=m["id"], issued=m["joined"], status="Active", replaced_by=""))
        card_of[m["id"]] = no
        if not m["merged_into"] and m["joined"] < START and (crng.random() < 0.03 or m is members[40]):
            new = next_card()
            cards[-1].update(status="Replaced", replaced_by=new)
            span = min(365, (START - m["joined"]).days)
            cards.append(dict(card_no=new, member=m["id"], issued=START - timedelta(days=crng.randrange(1, span + 1)),
                              status="Active", replaced_by=""))
            old_card_of[m["id"]], card_of[m["id"]] = no, new
    card_member = {c["card_no"]: c["member"] for c in cards}
    for d in days:
        rows = [c for c in cards if (c["issued"] <= START if d == START else c["issued"] == d)]
        W.csv(f"crm/cards_{d.isoformat()}.csv", ["card_no", "crm_member_id", "issued_date", "status", "replaced_by"],
              [[c["card_no"], c["member"], c["issued"].isoformat(), c["status"], c["replaced_by"]] for c in rows])

    # Planted: store ST09 issued new cards in the second week that never reached the CRM export (a registration
    # backlog). Its till sales carry card numbers nobody can resolve until CRM approves a mapping for them.
    backlog_store, backlog_from = "ST09", days[max(len(days) // 2, len(days) - 7)]
    unregistered: dict[str, str] = {}

    def unregistered_card(mid: str) -> str:
        if mid not in unregistered:
            unregistered[mid] = str(7100_0000_0000_0000 + len(unregistered) + 1)
        return unregistered[mid]

    for d in days:
        mrows = [m for m in members if (m["joined"] <= START if d == START else m["joined"] == d)]
        W.csv(landed("landing/members/crm/crm_member", d, f"members_{d.isoformat()}.csv"), head,
              [[m["id"], m["name"], m["email"], m["phone"], m["status"], m["joined"].isoformat(), m["c_mk"], m["c_pr"], m["c_sh"], m["merged_into"]] for m in mrows])
        crows = [c for c in cards if (c["issued"] <= START if d == START else c["issued"] == d)]
        W.csv(landed("landing/members/crm/crm_card", d, f"cards_{d.isoformat()}.csv"), ["card_no", "crm_member_id", "issued_date", "status", "replaced_by"],
              [[c["card_no"], c["member"], c["issued"].isoformat(), c["status"], c["replaced_by"]] for c in crows])

    _members_cache: dict[date, list] = {}

    def members_on(d: date):
        # Cached per day: rebuilding this list for every transaction made 40,000 members x 100,000 transactions.
        if d not in _members_cache:
            _members_cache[d] = [m for m in members if m["joined"] <= d and not m["merged_into"]]
        return _members_cache[d]

    # ---------------------------------------------------------------- store POS
    events_by_day: dict[date, list[dict]] = defaultdict(list)
    facts: list[dict] = []  # canonical sales facts for expected figures: event_date, channel, sku, qty, gross, staff, txn
    movements: dict[date, list[list]] = defaultdict(list)
    mv_id = [0]
    seq = defaultdict(int)
    txn_store: dict[str, dict] = {}
    planted: dict[str, object] = {}

    def add_movement(d, store, p, hour, typ, qty):
        mv_id[0] += 1
        movements[d].append([f"MV{mv_id[0]:08d}", store, p["stock"], bkk(d, hour, rng.randrange(60)), typ, qty])

    def make_txn(d: date, store: str, forced_member=None, force_member_none=False, staff=None):
        seq[(store, d)] += 1
        tid = f"T{store}{d:%Y%m%d}{seq[(store, d)]:05d}"
        lines = []
        for _ in range(rng.choice([1, 1, 2, 2, 3, 4])):
            p = by_sku[prng.choice(sorted(promo_on[d]))] if (promo_on.get(d) and prng.random() < 0.12) else rng.choice(assortment[store])
            qty = rng.choice([1, 1, 1, 2, 3])
            price = price_of(p, d)
            disc = price * qty * promo_on[d][p["sku"]] // 100 if p["sku"] in promo_on.get(d, {}) else 0
            lines.append(dict(pos_code=p["pos"], qty=qty, unit_price=f"{price / 100:.2f}", discount=f"{disc / 100:.2f}"))
        if force_member_none:
            ref = None
        elif forced_member is not None:
            ref = forced_member
        elif rng.random() < member_chance[store]:
            m = rng.choice(members_on(d))
            # the card scanned; 10% of the time a member with a replaced card still presents the old one
            ref = card_of[m["id"]] if rng.random() < 0.9 else old_card_of.get(m["id"], card_of[m["id"]])
            if store == backlog_store and d >= backlog_from and crng.random() < 0.6:
                ref = unregistered_card(m["id"])
        else:
            ref = None
        is_staff = staff if staff is not None else rng.random() < 0.02
        h, mi = rng.randrange(9, 22), rng.randrange(60)
        ev = dict(event_type="sale", txn_id=tid, store_code=store, event_ts=bkk(d, h, mi, rng.randrange(60)), lines=lines,
                  member_ref=ref, tender=rng.choice(["cash", "card", "qr"]), staff_sale=is_staff, original_txn_id=None)
        events_by_day[d].append(ev)
        txn_store[tid] = dict(ev=ev, day=d, hour=h)
        for ln in lines:
            p = by_pos[ln["pos_code"]]
            gross = round(float(ln["unit_price"]) * 100) * ln["qty"] - round(float(ln["discount"]) * 100)
            facts.append(dict(day=d, channel="store", sku=p["sku"], qty=ln["qty"], gross=gross, staff=is_staff, txn=tid, store=store))
            add_movement(d, store, p, h, "sale", -ln["qty"])
        return ev

    def make_return(orig: dict, d: date):
        o = orig["ev"]
        ln = o["lines"][0]
        rid = "R" + o["txn_id"]
        ev = dict(event_type="return", txn_id=rid, store_code=o["store_code"], event_ts=bkk(d, rng.randrange(10, 21), rng.randrange(60)),
                  lines=[dict(ln)], member_ref=o["member_ref"], tender=o["tender"], staff_sale=o["staff_sale"], original_txn_id=o["txn_id"])
        events_by_day[d].append(ev)
        p = by_pos[ln["pos_code"]]
        gross = round(float(ln["unit_price"]) * 100) * ln["qty"] - round(float(ln["discount"]) * 100)
        facts.append(dict(day=d, channel="store", sku=p["sku"], qty=-ln["qty"], gross=-gross, staff=o["staff_sale"], txn=rid, store=o["store_code"],
                          returns_day_after=(d != orig["day"]), sale_day=orig["day"]))
        add_movement(d, o["store_code"], p, 12, "return", ln["qty"])
        return ev

    pending_returns: dict[date, list[dict]] = defaultdict(list)
    for di, d in enumerate(days):
        for r in pending_returns.get(d, []):
            make_return(r, d)
        boost = (1.3 if d.weekday() >= 5 else 1.0) * season(d)
        for s in stores:
            n = int(rng.randint(int(cfg["txns"] * 0.7), int(cfg["txns"] * 1.3)) * boost * s["volume"])
            made = []
            for _ in range(n):
                made.append(make_txn(d, s["code"]))
            for ev in made:
                if rng.random() < 0.03 and not ev["staff_sale"]:
                    t = txn_store[ev["txn_id"]]
                    if rng.random() < 0.7 or d == days[-1]:
                        make_return(t, d)
                    else:
                        pending_returns[days[di + 1]].append(t)

    # Planted POS cases, each added as extra transactions so the generic data is not disturbed.
    d_pl = days[3]
    dup_target = make_txn(d_pl, "ST02", force_member_none=True, staff=False)
    nonmember = make_txn(days[2], "ST01", force_member_none=True, staff=False)
    unknown = make_txn(days[4], "ST04", forced_member="7000999999999901", staff=False)
    nextday = make_txn(days[5], "ST01", forced_member=card_of[members[30]["id"]], staff=False)
    make_return(txn_store[nextday["txn_id"]], days[6])
    txn_a = make_txn(days[5], "ST01", forced_member=card_of[a["id"]], staff=False)
    txn_b = make_txn(days[5], "ST01", forced_member=card_of[b["id"]], staff=False)
    # Planted 4: the same transaction arrives twice in the same file.
    events_by_day[d_pl].append(dict(dup_target))
    for d in days:
        evs = events_by_day[d]
        W.text(f"pos/events_{d.isoformat()}.jsonl", "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in evs))

    planted["1_duplicate_member"] = dict(crm_ids=[a["id"], b["id"]], same_person_by="email (case) and phone (0 vs +66)",
                                         pos_txns=[txn_a["txn_id"], txn_b["txn_id"]])
    planted["2_non_member_sale"] = dict(txn_id=nonmember["txn_id"], member_ref=None)
    planted["3_unknown_member"] = dict(txn_id=unknown["txn_id"], member_ref="7000999999999901", why="card number not in the card file")
    old_cards = set(old_card_of.values())
    old_scan = next(ev for d in days for ev in events_by_day[d] if ev["member_ref"] in old_cards)
    planted["6b_replaced_card_scanned"] = dict(txn_id=old_scan["txn_id"], card_no=old_scan["member_ref"],
                                              crm_member_id=card_member[old_scan["member_ref"]],
                                              why="the member lost this card and has a new one; the card file still maps it")
    planted["6c_card_backlog_store"] = dict(store=backlog_store, from_date=backlog_from.isoformat(), cards=len(unregistered),
                                           why="cards issued in store but missing from the CRM export; resolved by the approved mapping in replay/")
    # an empty mapping file, so the mapping table exists before any mapping is approved
    W.csv(landed("landing/members/crm/crm_card_mapping", END, "approved_none.csv"), ["card_no", "crm_member_id", "approved_by", "approved_at", "reason"], [])
    W.csv(landed("replay/members/crm/crm_card_mapping", END, f"approved_{END.isoformat()}.csv", hour=9),
          ["card_no", "crm_member_id", "approved_by", "approved_at", "reason"],
          [[c, mid, "CRM Operations", f"{END.isoformat()}T10:00:00+07:00", f"Card issued in store {backlog_store}; not yet in the CRM export"]
           for mid, c in sorted(unregistered.items(), key=lambda kv: kv[1])])
    for d in days:
        evs = events_by_day[d]
        # Till events stream: one file per minute, as a broker sink would land them.
        stream_files(W, "landing/sales/pos/pos_transaction", d, "pos_transaction", [
            (e["event_ts"], {k: e[k] for k in ("txn_id", "event_type", "store_code", "event_ts", "member_ref", "tender",
                                               "staff_sale", "original_txn_id")}) for e in evs])
        stream_files(W, "landing/sales/pos/pos_transaction_line", d, "pos_transaction_line", [
            (e["event_ts"], dict(txn_id=e["txn_id"], line_no=i + 1, pos_code=ln["pos_code"], qty=ln["qty"],
                                 unit_price=float(ln["unit_price"]), discount=float(ln["discount"])))
            for e in evs for i, ln in enumerate(e["lines"])])
    planted["4_duplicate_transaction"] = dict(txn_id=dup_target["txn_id"], file=f"pos/events_{d_pl.isoformat()}.jsonl", copies=2)
    planted["5_next_day_return"] = dict(return_txn_id="R" + nextday["txn_id"], original_txn_id=nextday["txn_id"],
                                        sale_date=days[5].isoformat(), return_date=days[6].isoformat())

    # ---------------------------------------------------------------- online shop
    online_events: dict[date, list[dict]] = defaultdict(list)
    n_orders = max(10, cfg["txns"] * cfg["stores"] // 8)
    oid = [0]
    email_of = {m["id"]: m["email"] for m in members}
    pending_updates: dict[date, list[dict]] = defaultdict(list)
    pending_ids: list[tuple[str, str]] = []
    for di, d in enumerate(days):
        online_events[d].extend(pending_updates.get(d, []))
        for _ in range(n_orders):
            oid[0] += 1
            order_id = f"W{oid[0]:07d}"
            linked = rng.random() < 0.4
            m = rng.choice(members_on(d)) if linked else None
            cust = f"OC{rng.randrange(100000, 999999)}"
            lines = []
            for _ in range(rng.choice([1, 1, 2, 3])):
                p = by_sku[prng.choice(sorted(promo_on[d]))] if (promo_on.get(d) and prng.random() < 0.15) else rng.choice(products)
                qty = rng.choice([1, 1, 2])
                price = price_of(p, d)
                disc = price * qty * promo_on[d][p["sku"]] // 100 if p["sku"] in promo_on.get(d, {}) else 0
                lines.append(dict(sku=p["sku"], qty=qty, unit_price=f"{price / 100:.2f}", discount=f"{disc / 100:.2f}"))
            status = "pending" if (rng.random() < 0.12 and di < len(days) - 1) else "completed"
            ev = dict(event="order", order_id=order_id, placed_at=bkk(d, rng.randrange(0, 24), rng.randrange(60)), status=status,
                      online_customer_id=cust, email=(email_of[m["id"]] if m else f"guest{oid[0]}@example.test"), lines=lines)
            online_events[d].append(ev)
            if status == "pending":
                final = "cancelled" if rng.random() < 0.3 else "completed"
                pending_updates[days[di + 1]].append(dict(event="status_update", order_id=order_id, status=final,
                                                          updated_at=bkk(days[di + 1], rng.randrange(8, 20), rng.randrange(60))))
                pending_ids.append((order_id, final))
            counted = status == "completed"
            if status == "pending":
                counted = (final == "completed")
            if counted:
                for ln in lines:
                    gross = round(float(ln["unit_price"]) * 100) * ln["qty"] - round(float(ln["discount"]) * 100)
                    facts.append(dict(day=d, channel="online", sku=ln["sku"], qty=ln["qty"], gross=gross, staff=False, txn=order_id, store=None))
                if rng.random() < 0.03 and di < len(days) - 1:
                    ln = lines[0]
                    online_events[days[di + 1]].append(dict(event="refund", order_id=order_id, refunded_at=bkk(days[di + 1], 11, 5),
                                                            lines=[dict(sku=ln["sku"], qty=ln["qty"], unit_price=ln["unit_price"], discount=ln["discount"])]))
                    gross = round(float(ln["unit_price"]) * 100) * ln["qty"] - round(float(ln["discount"]) * 100)
                    facts.append(dict(day=days[di + 1], channel="online", sku=ln["sku"], qty=-ln["qty"], gross=-gross, staff=False, txn="refund-" + order_id, store=None))
    for d in days:
        W.text(f"online/orders_{d.isoformat()}.json", json.dumps(online_events[d], ensure_ascii=False, indent=0))
        # landing copies shaped like the Bronze contracts (JSON lines): orders, their events, their lines
        orders = [e for e in online_events[d] if e["event"] == "order"]
        # Online order events stream too (order.created, status updates, refunds), one file per minute.
        stream_files(W, "landing/sales/online/online_order", d, "online_order", [
            (e["placed_at"], {k: e[k] for k in ("order_id", "placed_at", "status", "online_customer_id", "email")}) for e in orders])
        evs = []
        for e in online_events[d]:
            if e["event"] == "order":
                evs.append(dict(order_id=e["order_id"], event="order", status=e["status"], event_ts=e["placed_at"]))
            elif e["event"] == "status_update":
                evs.append(dict(order_id=e["order_id"], event="status_update", status=e["status"], event_ts=e["updated_at"]))
            else:  # a refund returns the order's first line in full
                evs.append(dict(order_id=e["order_id"], event="refund", status="refunded", event_ts=e["refunded_at"]))
        stream_files(W, "landing/sales/online/online_order_event", d, "online_order_event", [(x["event_ts"], x) for x in evs])
        stream_files(W, "landing/sales/online/online_order_line", d, "online_order_line", [
            (e["placed_at"], dict(order_id=e["order_id"], line_no=i + 1, sku=ln["sku"], qty=ln["qty"], unit_price=float(ln["unit_price"]),
                                  discount=float(ln["discount"]))) for e in orders for i, ln in enumerate(e["lines"])])
    cancelled_after_pending = [o for o, f in pending_ids if f == "cancelled"]
    planted["9_online_order_counted_before_completion"] = dict(pending_then_cancelled=cancelled_after_pending[:5],
                                                              rule="an order counts only once its final status is completed",
                                                              pending_orders=len(pending_ids))

    # ---------------------------------------------------------------- purchase orders and delivery notes
    po_rows, dn_n, po_n = [], 0, 0
    deliveries: dict[date, list[tuple[str, dict, int]]] = defaultdict(list)
    sup_from = days[max(1, len(days) - ops_days)]  # purchase orders and delivery notes cover the last ops_days
    for di, d in enumerate(days[1:], 1):
        if d < sup_from:
            continue
        for s in rng.sample(stores, min(3, len(stores))):
            po_n += 1
            po_id = f"PO-{po_n:05d}"
            sup = rng.choice(SUPPLIERS)
            items = rng.sample([p for p in assortment[s["code"]] if p["supplier"] == sup] or assortment[s["code"]][:3], 3) \
                if len([p for p in assortment[s["code"]] if p["supplier"] == sup]) >= 3 else rng.sample(assortment[s["code"]], 3)
            for p in items:
                oq = rng.choice([48, 60, 96, 120])
                po_rows.append([po_id, sup_id[sup], s["code"], p["sku"], oq, (d - timedelta(days=0)).isoformat(), (d - timedelta(days=3)).isoformat()])
                deliveries[d].append((po_id, dict(store=s["code"], sup=sup, p=p), oq))
    # Planted 10: one line is delivered short.
    short_po_line = None
    for d in days[1:]:
        if deliveries[d]:
            po_id, info, oq = deliveries[d][0]
            short_po_line = (po_id, info, oq, d)
            break
    W.csv("suppliers/purchase_orders.csv", ["po_id", "supplier_id", "deliver_to_store", "sku", "ordered_qty", "expected_date", "ordered_date"], po_rows)
    notes_by_po: dict[str, list] = defaultdict(list)
    for d in days[1:]:
        for po_id, info, oq in deliveries[d]:
            got = int(oq * 0.8) if (short_po_line and (po_id, info["p"]["sku"]) == (short_po_line[0], short_po_line[1]["p"]["sku"])) else oq
            notes_by_po[(po_id, d)].append((info, oq, got))
            add_movement(d, info["store"], info["p"], 8, "receipt", got)
            if got != oq:
                planted["10_delivery_differs_from_order"] = dict(po_id=po_id, sku=info["p"]["sku"], store=info["store"], ordered=oq, delivered=got,
                                                                  delivery_note=None)
    receipt_rows: list[list] = []
    for (po_id, d), items in sorted(notes_by_po.items()):
        dn_n += 1
        dn = f"DN-{dn_n:05d}"
        info0 = items[0][0]
        lines = ["DELIVERY NOTE (synthetic example)", f"Supplier: {info0['sup']}", f"Delivery note no: {dn}", f"Purchase order: {po_id}",
                 f"Delivered to: {info0['store']}", f"Date: {d.isoformat()}", ""]
        table = (["SKU", "Delivered qty"], [[info["p"]["sku"], got] for info, oq, got in items])
        write_text_pdf(W.path("suppliers", "delivery_notes", f"{dn}.pdf"), lines, table)
        # The same PDF, landed for the documents contract (extracted with pdfplumber in Bronze).
        write_text_pdf(W.path(*landed("landing/suppliers/documents/delivery_note_line", d, f"{dn}.pdf").split("/")), lines, table)
        for info, oq, got in items:
            receipt_rows.append([f"GR-{dn_n:05d}", po_id, dn, info["store"], info["p"]["sku"], got, d.isoformat()])
        if "10_delivery_differs_from_order" in planted and planted["10_delivery_differs_from_order"]["po_id"] == po_id:
            planted["10_delivery_differs_from_order"]["delivery_note"] = f"suppliers/delivery_notes/{dn}.pdf"

    # The store books in what arrived; the shortfall shows against the order, not the note.
    W.csv("suppliers/goods_receipts.csv", ["receipt_id", "po_id", "delivery_note_no", "store_code", "sku", "received_qty", "received_date"], receipt_rows)

    # ---------------------------------------------------------------- stock movements, balances, snapshots
    ops_from = days[max(0, len(days) - ops_days)]  # stock and supplier files cover the last ops_days
    for d in days:
        if d < ops_from:
            continue
        W.csv(f"stock/movements_{d.isoformat()}.csv", ["movement_id", "store_code", "stock_code", "movement_ts", "movement_type", "quantity"], movements[d])
        W.csv(landed("landing/inventory/stock/stock_movement", d, f"movements_{d.isoformat()}.csv"),
              ["movement_id", "store_code", "stock_code", "movement_ts", "movement_type", "quantity"], movements[d])
    book: dict[tuple[str, str], int] = {}
    offset: dict[tuple[str, str], int] = defaultdict(int)
    for s in stores:
        for p in assortment[s["code"]]:
            book[(s["code"], p["stock"])] = rng.randrange(60, 220)
    mv_by_day_key: dict[date, dict] = {d: defaultdict(int) for d in days}
    for d in days:
        for _, st, sc, _, _, q in movements[d]:
            mv_by_day_key[d][(st, sc)] += q
    pq_break = None
    import pyarrow as pa
    import pyarrow.parquet as pq
    for di, d in enumerate(days):
        for k, q in mv_by_day_key[d].items():
            book[k] = book.get(k, 0) + q
        if di == max(5, len(days) - ops_days + 5):  # planted: a few balances no longer agree with the movements
            keys = [k for k in book if k[0] == "ST06"][:10]
            for k in keys:
                offset[k] = -3
            pq_break = dict(store="ST06", from_date=d.isoformat(), stock_codes=[k[1] for k in keys], difference=-3)
        if d < ops_from:
            continue
        for s in stores:
            rows = [[s["code"], p["stock"], d.isoformat(), max(0, book[(s["code"], p["stock"])] + offset[(s["code"], p["stock"])])]
                    for p in assortment[s["code"]]]
            head = ["store_code", "stock_code", "snapshot_date", "on_hand"]
            if d == END and s["code"] == "ST07":
                planted["6_late_stock_feed"] = dict(store="ST07", missing_file=f"stock/ST07/stock_snapshot_{d.isoformat()}.csv", expected_by=bkk(d, 6, 0))
                continue  # the feed never arrives
            if d == END and s["code"] == "ST03":
                dupes = rng.sample(rows, 12)
                conflicting = [[r[0], r[1], r[2], r[3] + 7] for r in rng.sample(rows, 2)]
                rows = rows + [list(r) for r in dupes] + conflicting
                planted["7_duplicate_stock_rows"] = dict(store="ST03", file=f"stock/ST03/stock_snapshot_{d.isoformat()}.csv",
                                                         identical_duplicates=12, conflicting_duplicates=2)
            if d == END and s["code"] == "ST04":
                rows += [[s["code"], "S-99999", d.isoformat(), 5] for _ in range(1)] + [[s["code"], f"S-9999{i}", d.isoformat(), 5] for i in range(1, 5)]
                planted["extra_missing_product_stock"] = dict(store="ST04", stock_codes=["S-99999"] + [f"S-9999{i}" for i in range(1, 5)])
            if d == END and s["code"] == "ST05":
                rows = [[r[0], r[1], f"{d.year + 543}-{d.month:02d}-{d.day:02d}", r[3]] for r in rows]
                planted["extra_buddhist_era_dates"] = dict(store="ST05", file=f"stock/ST05/stock_snapshot_{d.isoformat()}.csv", example=rows[0][2])
            if s["code"] == "ST10" and cfg["stores"] >= 10:
                tbl = pa.table({h: [r[i] for r in rows] for i, h in enumerate(head)})
                pq.write_table(tbl, W.path("stock", s["code"], f"stock_snapshot_{d.isoformat()}.parquet"))
            else:
                W.csv(f"stock/{s['code']}/stock_snapshot_{d.isoformat()}.csv", head, rows)
            # Landed for the Bronze contract with the planted issues kept (late, duplicate, Buddhist-era).
            # ST10's Parquet feed lands as CSV, the contract's format; its Parquet original stays above.
            W.csv(landed("landing/inventory/stock/stock_snapshot", d, f"stock_snapshot_{s['code']}_{d.isoformat()}.csv"), head, rows)
    planted["extra_inconsistent_balances"] = pq_break

    # ---------------------------------------------------------------- the existing warehouse
    dw_prod_sk = {p["pos"]: i + 1 for i, p in enumerate(products)}
    # DW_MEMBER_DIM loads CRM as is: no matching, so the duplicate person has two surrogate keys.
    mem_sk = {m["id"]: i + 1 for i, m in enumerate(members)}
    W.csv("warehouse/DW_MEMBER_DIM.csv", ["MEMBER_SK", "MEMBER_NO", "FULL_NM", "EMAIL_ADDR", "MEMBER_STATUS_CD", "JOIN_DT"],
          [[mem_sk[m["id"]], m["id"], m["name"], m["email"], m["status"][:1], m["joined"].isoformat()] for m in members])
    # DW_MEMBER_CARD holds active cards only, so a sale on a replaced card loses its member in the warehouse.
    dw_card = {c["card_no"]: mem_sk[c["member"]] for c in cards if c["status"] == "Active"}
    W.csv("warehouse/DW_MEMBER_CARD.csv", ["CARD_NO", "MEMBER_SK"], [[k, v] for k, v in dw_card.items()])
    W.csv("warehouse/DW_PRODUCT_DIM.csv", ["PROD_SK", "PROD_CD", "PROD_DESC", "CATEGORY_NM"],
          [[dw_prod_sk[p["pos"]], p["pos"], p["name"].upper(), p["cat"].upper()] for p in products])
    dw_sales = defaultdict(lambda: [0, 0])
    dw_net_day = defaultdict(int)
    for d in days:
        for ev in events_by_day[d]:
            if ev["event_type"] == "sale":
                for ln in ev["lines"]:
                    gross = round(float(ln["unit_price"]) * 100) * ln["qty"] - round(float(ln["discount"]) * 100)
                    ref = ev["member_ref"]
                    msk = dw_card.get(ref, "") if ref else ""
                    dw_sales[(d, ev["store_code"], dw_prod_sk[ln["pos_code"]], msk, ev["txn_id"])][0] += ln["qty"]
                    dw_sales[(d, ev["store_code"], dw_prod_sk[ln["pos_code"]], msk, ev["txn_id"])][1] += vat_ex(gross)
                    dw_net_day[d] += vat_ex(gross)
            else:
                # warehouse rule: a return reduces sales only when it arrives on the day of the sale
                orig = txn_store.get(ev["original_txn_id"])
                if orig and orig["day"] == d:
                    for ln in ev["lines"]:
                        gross = round(float(ln["unit_price"]) * 100) * ln["qty"] - round(float(ln["discount"]) * 100)
                        dw_net_day[d] -= vat_ex(gross)
                        # the return is a negative row in the extract, so the extract adds up to the warehouse figure
                        ref = ev["member_ref"]
                        msk = dw_card.get(ref, "") if ref else ""
                        key = (d, ev["store_code"], dw_prod_sk[ln["pos_code"]], msk, ev["txn_id"])
                        dw_sales[key][0] -= ln["qty"]
                        dw_sales[key][1] -= vat_ex(gross)
    dw_rows = [[k[0].isoformat(), k[1], k[2], k[3], k[4], v[0], f"{v[1] / 100:.2f}"] for k, v in dw_sales.items()]
    W.csv("warehouse/DW_SALES_FACT.csv", ["SALE_DT", "STORE_CD", "PROD_SK", "MEMBER_SK", "TXN_NO", "QTY", "NET_AMT"], dw_rows)
    W.csv(landed("landing/sales/warehouse/warehouse_sales_fact", END, "DW_SALES_FACT.csv"),
          ["sale_dt", "store_cd", "prod_sk", "member_sk", "txn_no", "qty", "net_amt"], dw_rows)
    W.text("warehouse/schema.sql", """-- The existing warehouse (synthetic). Older naming; loaded by an older ETL job.
CREATE TABLE DW_MEMBER_DIM  (MEMBER_SK INT PRIMARY KEY, MEMBER_NO VARCHAR(10), FULL_NM VARCHAR(100), EMAIL_ADDR VARCHAR(120), MEMBER_STATUS_CD CHAR(1), JOIN_DT DATE);
CREATE TABLE DW_MEMBER_CARD (CARD_NO VARCHAR(16) PRIMARY KEY, MEMBER_SK INT);  -- active cards only
CREATE TABLE DW_PRODUCT_DIM (PROD_SK INT PRIMARY KEY, PROD_CD VARCHAR(10), PROD_DESC VARCHAR(120), CATEGORY_NM VARCHAR(40));
CREATE TABLE DW_SALES_FACT  (SALE_DT DATE, STORE_CD VARCHAR(5), PROD_SK INT, MEMBER_SK INT NULL, TXN_NO VARCHAR(30), QTY INT, NET_AMT DECIMAL(12,2));
CREATE TABLE DW_STOCK_FACT  (STOCK_DT DATE, STORE_CD VARCHAR(5), PROD_SK INT, QTY_ON_HAND INT);
""")
    W.text("warehouse/definitions.json", json.dumps({
        "synthetic": True,
        "net_sales": {"existing_warehouse": "store POS only; VAT excluded; staff sales INCLUDED; duplicate events loaded as received; "
                                            "a return reduces sales only if it arrives on the day of the sale; online orders excluded",
                      "agreed": "store and online; VAT excluded; staff sales excluded; each transaction counted once; a return or refund reduces "
                                "net sales on the day it happens; an online order counts only when completed"},
        "member": {"existing_warehouse": "one row per CRM record; no matching, so one person can have two members",
                   "agreed": "one member per person; CRM, POS and online identifiers mapped by an explicit rule"},
        "member_link": {"existing_warehouse": "a till sale links to a member only through an ACTIVE card; replaced cards and merged records are not followed",
                        "agreed": "card number to member through the full card file (any status), then merged_into, then the person rule "
                                  "(same lower-cased e-mail or same phone after 0 / +66 normalisation)"},
        "product_category": {"existing_warehouse": "upper-cased label as in the master", "agreed": "one controlled category list"},
    }, indent=2, ensure_ascii=False))
    W.text("warehouse/dependencies.json", json.dumps({
        "synthetic": True,
        "reports": [
            {"report": "Daily Sales by Store", "reads": ["DW_SALES_FACT.NET_AMT", "DW_SALES_FACT.STORE_CD", "DW_SALES_FACT.SALE_DT"], "owner_team": "Finance Reporting"},
            {"report": "Category Performance", "reads": ["DW_SALES_FACT.NET_AMT", "DW_PRODUCT_DIM.CATEGORY_NM"], "owner_team": "Finance Reporting"},
            {"report": "Member Activity", "reads": ["DW_SALES_FACT.MEMBER_SK", "DW_MEMBER_DIM.MEMBER_STATUS_CD"], "owner_team": "CRM"},
        ]}, indent=2))
    planted["8_column_change_affects_report"] = dict(proposed_change="rename DW_PRODUCT_DIM.CATEGORY_NM to CATEGORY_NAME",
                                                      affected_reports=["Category Performance"], source="warehouse/dependencies.json")

    # ---------------------------------------------------------------- expected figures
    agreed = defaultdict(int)
    for f in facts:
        if f["staff"]:
            continue
        agreed[f["day"]] += vat_ex(f["gross"])
    # duplicate event is not in `facts` twice (facts were built from the generation, not the file), so agreed counts it once.
    manifest["expected"] = dict(
        net_sales_agreed_baht={d.isoformat(): round(agreed[d] / 100, 2) for d in days},
        net_sales_existing_warehouse_baht={d.isoformat(): round(dw_net_day[d] / 100, 2) for d in days},
        promo=dict(sku=promo_product["sku"], days=sorted(x.isoformat() for x in promo_days), discount_pct=promo_pct),
        promotions=dict(count=len(promos), rows=len(promo_rows)))

    # Member-linked sales, agreed definition (store, non-staff, net of returns, VAT excluded).
    by_id = {m["id"]: m for m in members}

    def person(mid: str) -> str:
        m = by_id[mid]
        while m["merged_into"]:
            m = by_id[m["merged_into"]]
        return m["email"].lower() + "|" + m["phone"].replace("+66", "0", 1)

    ref_of = {ev["txn_id"]: ev["member_ref"] for d in days for ev in events_by_day[d]}
    split = defaultdict(int)
    by_store = defaultdict(lambda: defaultdict(int))
    after_replay = defaultdict(int)
    mapped = {c: mid for mid, c in unregistered.items()}
    people, wh_members = set(), set()
    for f in facts:
        if f["staff"]:
            continue
        if f["channel"] == "online":
            split["online_no_member_key"] += vat_ex(f["gross"])
            continue
        ref = ref_of.get(f["txn"])
        bucket = "no_member_id_captured" if not ref else ("matched_member" if ref in card_member else "unresolved_member_reference")
        by_store[f["store"]][bucket] += vat_ex(f["gross"])
        after_replay["matched_member" if (ref and (ref in card_member or ref in mapped)) else bucket] += vat_ex(f["gross"])
        if not ref:
            split["store_no_card"] += vat_ex(f["gross"])
        elif ref in card_member:
            split["store_linked"] += vat_ex(f["gross"])
            people.add(person(card_member[ref]))
            if ref in dw_card:
                wh_members.add(dw_card[ref])
                split["warehouse_view_store_linked"] += vat_ex(f["gross"])
        else:
            split["store_card_not_recognised"] += vat_ex(f["gross"])
    manifest["expected"]["member_sales_baht"] = {k: round(v / 100, 2) for k, v in sorted(split.items())}
    offer = defaultdict(int)
    for f in facts:
        if f["channel"] == "store" and not f["staff"] and f["sku"] == promo_product["sku"] and f["day"] in promo_days:
            ref = ref_of.get(f["txn"])
            offer["no_member_id_captured" if not ref else ("matched_member" if ref in card_member else "unresolved_member_reference")] += vat_ex(f["gross"])
    manifest["expected"]["offer_store_buckets_baht"] = dict(
        promo_id="PROMO-SKIN-01", sku=promo_product["sku"], **{k: round(offer[k] / 100, 2) for k in
                                                              ("matched_member", "no_member_id_captured", "unresolved_member_reference")},
        note="store, staff excluded, net of returns, VAT excluded, before the replay; lines of the promoted SKU on promotion days")
    # Store sales on promotion, all promotions (store, staff excluded, net of returns, VAT excluded).
    # A return counts on its own day, so a promoted line returned the day after counts only if that
    # day is also on offer: the same rule the Gold member sales fact applies.
    manifest["expected"]["promotions"]["store_sales_on_offer_baht"] = round(sum(
        vat_ex(f["gross"]) for f in facts
        if f["channel"] == "store" and not f["staff"] and f["sku"] in promo_on.get(f["day"], {})) / 100, 2)
    manifest["expected"]["member_buckets_store_baht"] = {
        "before_replay": {k: round(by_store_total / 100, 2) for k, by_store_total in sorted(
            {b: sum(v[b] for v in by_store.values()) for b in ("matched_member", "no_member_id_captured", "unresolved_member_reference")}.items())},
        "after_replay": {k: round(after_replay[k] / 100, 2) for k in ("matched_member", "no_member_id_captured", "unresolved_member_reference")},
        "by_store": {st: {b: round(v[b] / 100, 2) for b in ("matched_member", "no_member_id_captured", "unresolved_member_reference")}
                     for st, v in sorted(by_store.items())},
        "note": "store channel, staff sales excluded, net of returns, VAT excluded; the replay lands replay/members/crm/crm_card_mapping"}

    # Reconciliation bridge: the warehouse total to the agreed total, one line per rule, residual last.
    wh_total = sum(dw_net_day.values())
    dup_amt = sum(vat_ex(round(float(ln["unit_price"]) * 100) * ln["qty"] - round(float(ln["discount"]) * 100)) for ln in dup_target["lines"])
    online_amt = sum(vat_ex(f["gross"]) for f in facts if f["channel"] == "online")
    staff_amt = sum(vat_ex(f["gross"]) for f in facts if f["channel"] == "store" and f["staff"])
    late_returns = sum(vat_ex(f["gross"]) for f in facts if f.get("returns_day_after") and not f["staff"])
    steps = [("Remove the duplicate till event", "correction", -dup_amt),
             ("Add completed online sales, net of refunds", "scope", online_amt),
             ("Exclude staff sales", "policy", -staff_amt),
             ("Deduct returns made after the sale day, on the return day", "policy", late_returns)]
    agreed_total = sum(agreed.values())
    manifest["expected"]["reconciliation_bridge_baht"] = dict(
        existing_warehouse=round(wh_total / 100, 2),
        steps=[dict(step=n, kind=k, baht=round(v / 100, 2)) for n, k, v in steps],
        illustrative_finance_definition=round(agreed_total / 100, 2),
        residual=round((agreed_total - wh_total - sum(v for _, _, v in steps)) / 100, 2))
    manifest["expected"]["members"] = dict(
        crm_records=len(members), people=len({person(m["id"]) for m in members}), cards=len(cards),
        replaced_cards=len(old_card_of), people_with_linked_store_sales=len(people),
        warehouse_members_with_linked_sales=len(wh_members))
    # ---------------------------------------------------------------- customer feedback (unstructured text)
    # Its own random stream, so adding feedback moves no figure above. Online reviews follow completed
    # orders (order + product); store comments name a store. The comment is free text.
    frng = random.Random(seed + 11)
    good_words = ["Great service, staff were really helpful.", "Quick checkout and the shelves were well stocked.",
                  "Love the loyalty points, will come back.", "Product arrived quickly and well packed."]
    mid_words = ["Fine overall, but the queue was long.", "Okay, a few items were out of stock.",
                 "Delivery was a day late but the product is good."]
    bad_words = ["The promotion price was not applied at the till.", "My loyalty card was not recognised again.",
                 "Product was missing from the delivery.", "Staff could not find the item I asked for."]
    online_done = sorted({(f["day"], f["txn"], f["sku"]) for f in facts
                          if f["channel"] == "online" and f["qty"] > 0}, key=lambda t: (t[0], t[1], t[2]))
    feedback: dict[date, list] = defaultdict(list)
    fb_n = 0

    def comment_for(rating: int) -> str:
        pool = good_words if rating >= 4 else mid_words if rating == 3 else bad_words
        return frng.choice(pool)

    for d, order_id, sku in online_done:
        if frng.random() < 0.18:
            fb_n += 1
            r = frng.choices([1, 2, 3, 4, 5], weights=[6, 8, 16, 35, 35])[0]
            feedback[d].append(dict(feedback_id=f"FB{fb_n:06d}", channel="online_review", submitted_at=bkk(d, 20, frng.randrange(60)),
                                    store_code=None, order_id=order_id, sku=sku, rating=r, comment=comment_for(r)))
    for d in days:
        for s in stores:
            for _ in range(frng.randrange(1, 4)):
                fb_n += 1
                r = frng.choices([1, 2, 3, 4, 5], weights=[8, 10, 18, 34, 30])[0]
                # ST09's members are told their card is not recognised (the card backlog): more 1-2 stars there.
                if s["code"] == backlog_store and d >= backlog_from and frng.random() < 0.5:
                    r = frng.choice([1, 2])
                feedback[d].append(dict(feedback_id=f"FB{fb_n:06d}", channel="store_comment", submitted_at=bkk(d, frng.randrange(10, 21), frng.randrange(60)),
                                        store_code=s["code"], order_id=None, sku=None, rating=r,
                                        comment="My loyalty card was not recognised again." if s["code"] == backlog_store and r <= 2 else comment_for(r)))
    # Planted: personal data in free text, a duplicate submission, an impossible rating, an empty comment.
    all_fb = [x for d in days for x in feedback[d]]
    pii = frng.sample([x for x in all_fb if x["rating"] <= 2], 3)
    pii[0]["comment"] += " Please call me on 081-234-5678."
    pii[1]["comment"] += " Email me at somchai.k@example.com about a refund."
    pii[2]["comment"] += " My member number is M000123, phone +66 89 765 4321."
    dup_fb = frng.choice(all_fb)
    feedback[date.fromisoformat(dup_fb["submitted_at"][:10])].append(dict(dup_fb))
    bad_rating = frng.choice([x for x in all_fb if x is not dup_fb])
    bad_rating["rating"] = 6
    empty_fb = frng.choice([x for x in all_fb if x is not dup_fb and x is not bad_rating])
    empty_fb["comment"] = ""
    planted["11_personal_data_in_feedback"] = dict(feedback_ids=[x["feedback_id"] for x in pii],
                                                   why="free-text comments with a phone number, an email or a member number")
    planted["12_duplicate_feedback"] = dict(feedback_id=dup_fb["feedback_id"], copies=2)
    planted["13_rating_out_of_range"] = dict(feedback_id=bad_rating["feedback_id"], rating=6, allowed="1 to 5")
    planted["14_empty_comment"] = dict(feedback_id=empty_fb["feedback_id"])
    for d in days:
        W.text(landed("landing/sales/feedback/customer_feedback", d, f"customer_feedback_{d.isoformat()}.jsonl", hour=22),
               "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in feedback[d]))
    unique_fb = {x["feedback_id"]: x for d in days for x in feedback[d]}.values()
    valid_fb = [x for x in unique_fb if 1 <= x["rating"] <= 5]
    manifest["expected"]["feedback"] = dict(
        submissions=sum(len(feedback[d]) for d in days), unique=len(list(unique_fb)), valid_rating=len(valid_fb),
        average_rating=round(sum(x["rating"] for x in valid_fb) / len(valid_fb), 3),
        low_rating_by_store={s["code"]: sum(1 for x in valid_fb if x["store_code"] == s["code"] and x["rating"] <= 2) for s in stores},
        with_personal_data=len(pii))
    manifest["planted"] = planted
    manifest["files"] = len(W.files)

    # DW_STOCK_FACT: last-day snapshot as the old ETL loaded it (it lost ST07 and kept duplicates, so it disagrees with the feeds)
    sf = []
    for s in stores:
        if s["code"] == "ST07":
            continue
        for p in assortment[s["code"]]:
            sf.append([END.isoformat(), s["code"], dw_prod_sk[p["pos"]], max(0, book[(s["code"], p["stock"])] + offset[(s["code"], p["stock"])])])
    W.csv("warehouse/DW_STOCK_FACT.csv", ["STOCK_DT", "STORE_CD", "PROD_SK", "QTY_ON_HAND"], sf)

    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, ensure_ascii=False)
    return manifest


def tree_hash(out: str) -> str:
    h = hashlib.sha256()
    for root, _, files in sorted(os.walk(out)):
        for f in sorted(files):
            p = os.path.join(root, f)
            h.update(os.path.relpath(p, out).replace("\\", "/").encode())
            with open(p, "rb") as fh:
                h.update(fh.read())
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scale", choices=list(SCALES), default="small")
    ap.add_argument("--out", default="data")
    ap.add_argument("--seed", type=int, default=20261125)
    ap.add_argument("--days", type=int, default=None, help="override the scale's number of days (ending 2026-11-25)")
    ap.add_argument("--stream-files", choices=["minute", "day"], default="minute",
                    help="till and online events: one file per minute (live) or per day (history backfill)")
    ap.add_argument("--ops-days", type=int, default=OPS_DAYS, help="days of stock and supplier files (default 180)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    m = generate(a.scale, a.out, a.seed, a.days, a.stream_files, a.ops_days)
    print(f"wrote {m['files']} files to {a.out} ({a.scale}, {a.days or SCALES[a.scale]['days']} days); planted issues: {len(m['planted'])}")


if __name__ == "__main__":
    main()
