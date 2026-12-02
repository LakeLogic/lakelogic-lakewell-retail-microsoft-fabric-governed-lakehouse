"""Render the ontology diagram in docs/business-case.md, in light and dark SVG.

lakewell_retail_ontology_{light,dark}.svg: business entities sized by how many Silver contracts
carry their key. Sizes are counted from contracts/, so re-run after contract changes:
    python scripts/render_business_case_diagrams.py
"""
import math
import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parent.parent
CONTRACTS = REPO / "contracts"
OUT = REPO / "docs" / "images"
SILVER = list(CONTRACTS.glob("*/*/contracts/silver/*.yaml"))

THEMES = {
    "light": dict(bg="#FFFFFF", ink="#0B1620", ink2="#4A5A66", line="#C3CDD4", keyc="#00616F",
                  sales="#0891B2", mem="#DB2777", prod="#D97706", inv="#059669", sup="#7C3AED",
                  fillop=0.12),
    "dark":  dict(bg="#0D1117", ink="#E8EEF0", ink2="#9AA8B2", line="#33414C", keyc="#3FC3DA",
                  sales="#22D3EE", mem="#F472B6", prod="#FBBF24", inv="#34D399", sup="#A78BFA",
                  fillop=0.16),
}
FONT = "Inter, Segoe UI, Helvetica, Arial, sans-serif"


def svg_open(W, H, t):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="{FONT}">',
            f'<rect width="{W}" height="{H}" fill="{t["bg"]}"/>']


def circle(o, t, x, y, r, colour, strong=True):
    o.append(f'<circle cx="{x}" cy="{y}" r="{r:.0f}" fill="{t["bg"]}"/>')
    o.append(f'<circle cx="{x}" cy="{y}" r="{r:.0f}" fill="{colour}" fill-opacity="{t["fillop"]}" '
             f'stroke="{colour}" stroke-width="{2.5 if strong else 1.5}"/>')


def text_block(o, t, x, y, lines, fs, weight=600, colour=None, sub=None):
    y0 = y - (len(lines) - 1) * fs * 0.6 - (7 if sub else 0)
    for i, ln in enumerate(lines):
        o.append(f'<text x="{x}" y="{y0 + i*fs*1.2 + fs*0.35:.0f}" font-size="{fs}" font-weight="{weight}" '
                 f'fill="{colour or t["ink"]}" text-anchor="middle">{ln}</text>')
    if sub:
        o.append(f'<text x="{x}" y="{y0 + len(lines)*fs*1.2 + 6:.0f}" font-size="11.5" fill="{t["ink2"]}" text-anchor="middle">{sub}</text>')


def key_label(o, t, x1, y1, x2, y2, lab):
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    w = 7.2 * len(lab) + 12
    o.append(f'<rect x="{mx-w/2:.0f}" y="{my-10:.0f}" width="{w:.0f}" height="20" rx="3" fill="{t["bg"]}" stroke="{t["line"]}"/>')
    o.append(f'<text x="{mx:.0f}" y="{my+4:.0f}" font-size="11.5" font-family="Consolas, monospace" fill="{t["keyc"]}" text-anchor="middle">{lab}</text>')


def legend(o, t, items, notes, x=24, y=30):
    o.append(f'<text x="{x}" y="{y}" font-size="13" font-weight="600" fill="{t["ink"]}">Owning domain</text>')
    for i, (d, name) in enumerate(items):
        yy = y + 24 + i * 22
        o.append(f'<circle cx="{x+7}" cy="{yy-4}" r="6" fill="{t[d]}" fill-opacity="{t["fillop"]*2}" stroke="{t[d]}" stroke-width="2"/>')
        o.append(f'<text x="{x+20}" y="{yy}" font-size="12.5" fill="{t["ink2"]}">{name}</text>')
    base = y + 24 + len(items) * 22 + 12
    for i, n in enumerate(notes):
        o.append(f'<text x="{x}" y="{base + i*16}" font-size="11.5" fill="{t["ink2"]}">{n}</text>')



# ── Ontology ────────────────────────────────────────────────────────────────

def key_count(key):
    pat = re.compile(rf"name: {key}\b")
    return sum(1 for f in SILVER if pat.search(f.read_text(encoding="utf-8")))


ENTITIES = {  # id: (label, domain, key or None, x, y)
    "product":  ("Product", "prod", "sku", 480, 470),
    "store":    ("Store", "inv", "store_code", 210, 300),
    "sale":     ("Till\ntransaction", "sales", "txn_id", 230, 640),
    "order":    ("Online\norder", "sales", "order_id", 500, 780),
    "member":   ("Member", "mem", "crm_member_id", 110, 905),
    "card":     ("Loyalty\ncard", "mem", "card_no", 110, 760),
    "stock":    ("Stock", "inv", "stock_code", 440, 190),
    "price":    ("Price", "prod", None, 720, 230),
    "promo":    ("Promotion", "prod", None, 800, 360),
    "po":       ("Purchase\norder line", "sup", "po_id", 760, 610),
    "supplier": ("Supplier", "sup", "supplier_id", 900, 470),
    "dn":       ("Delivery\nnote", "sup", None, 930, 740),
    "gr":       ("Goods\nreceipt", "sup", None, 760, 880),
}
RELATIONS = [  # (a, b, key shown on the line, dashed = the contracts do not join it yet)
    ("sale", "store", "store_code", False), ("sale", "product", "pos_code → sku", False),
    ("order", "product", "sku", False), ("price", "product", "sku", False), ("promo", "product", "", False),
    ("stock", "store", "store_code", False), ("stock", "product", "stock_code → sku", False),
    ("po", "product", "sku", False), ("po", "supplier", "supplier_id", False),
    ("dn", "po", "po_id", False), ("gr", "po", "po_id", False), ("gr", "dn", "", False),
    ("card", "member", "crm_member_id", False), ("sale", "card", "member_ref = card_no", False),
    ("member", "order", "no key", True),
]


def render_ontology(t):
    o = svg_open(1020, 980, t)
    sizes = {k: key_count(v[2]) if v[2] else 0 for k, v in ENTITIES.items()}
    for a, b, lab, dashed in RELATIONS:
        x1, y1, x2, y2 = ENTITIES[a][3], ENTITIES[a][4], ENTITIES[b][3], ENTITIES[b][4]
        dash = ' stroke-dasharray="6 6"' if dashed else ""
        o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{t["line"]}" stroke-width="1.5"{dash}/>')
        if lab:
            key_label(o, t, x1, y1, x2, y2, lab)
    for k, (label, dom, _key, x, y) in ENTITIES.items():
        n = sizes[k]
        circle(o, t, x, y, 34 + 15 * math.sqrt(n) if n else 40, t[dom], strong=bool(n))
        fs = 17 if n >= 5 else (14 if n else 12.5)
        sub = f"{n} contract{'s' if n != 1 else ''}" if n else None
        text_block(o, t, x, y, label.split("\n"), fs, 600 if n else 500, sub=sub)
    legend(o, t, [("sales", "Sales"), ("mem", "Members"), ("prod", "Products"), ("inv", "Inventory"), ("sup", "Suppliers")],
           ["Size: Silver contracts carrying", "the entity's key. Labels on", "lines: the key that joins them.",
            "Dashed: not joined by the", "contracts yet."])
    o.append("</svg>")
    return "\n".join(o)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, theme in THEMES.items():
        (OUT / f"lakewell_retail_ontology_{name}.svg").write_text(render_ontology(theme), encoding="utf-8")
    print("keys:", {k: key_count(v[2]) for k, v in ENTITIES.items() if v[2]})
