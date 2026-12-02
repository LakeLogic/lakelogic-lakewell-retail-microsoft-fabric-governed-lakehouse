"""Write the LakeWell-Retail member trading report (PBIR-Legacy report.json) next to its semantic model.

    python platform/reports/make_report.py

Four pages, all on sm_lakewell_retail_member_sales:
  1. Member Trading      - the headline: sales, how much is tied to members, day by day, by store.
  2. Stores & Regions    - where member matching works and where it does not (Udon Thani's card backlog).
  3. Promotions         - promoted sales over the period, by promotion, and how much a member campaign could measure.
  4. Finance Reconciliation - the warehouse figure to the Finance figure, as a waterfall.

No dates are written into titles: the period is whatever the data holds (7 days to 2 years).
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "rpt_lakewell_retail_member_trading.Report")

F, S, D, R = "gold_fact_member_sales_daily", "gold_dim_store", "gold_dim_date", "gold_fact_sales_reconciliation"
ALIAS = {F: "f", S: "s", D: "d", R: "r"}
TEAL, AMBER, GREY, RED = "#0E7C86", "#D98E04", "#9AA5B1", "#C2410C"


def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def _ref(entity):
    return {"Expression": {"SourceRef": {"Source": ALIAS[entity]}}}


def m(entity, name):
    return {"Measure": {**_ref(entity), "Property": name}, "Name": f"{entity}.{name}"}


def c(entity, name):
    return {"Column": {**_ref(entity), "Property": name}, "Name": f"{entity}.{name}"}


def qref(sel):
    return sel["Name"]


def visual(name, vtype, pos, roles, title=None, order_by=None, objects=None, renames=None, categorical=False):
    """roles: {role: [select, ...]}; every entity used is added to the query's From."""
    x, y, w, h, z = pos
    selects, entities = [], []
    for sels in roles.values():
        for s in sels:
            if s not in selects:
                selects.append(s)
            ent = s["Name"].split(".", 1)[0]
            if ent not in entities:
                entities.append(ent)
    pq = {"Version": 2, "From": [{"Name": ALIAS[e], "Entity": e, "Type": 0} for e in entities], "Select": selects}
    if order_by:
        ent, col, direction = order_by
        if ent not in entities:
            pq["From"].append({"Name": ALIAS[ent], "Entity": ent, "Type": 0})
        pq["OrderBy"] = [{"Direction": direction, "Expression": {"Column": {**_ref(ent), "Property": col}}}]
    vc = {}
    if title:
        vc["title"] = [{"properties": {"show": lit("true"), "text": lit(f"'{title}'")}}]
    single = {"visualType": vtype, "projections": {k: [{"queryRef": qref(s)} for s in v] for k, v in roles.items()},
              "prototypeQuery": pq, "vcObjects": vc}
    if vtype in ("columnChart", "clusteredColumnChart", "clusteredBarChart", "waterfallChart", "lineChart"):
        objects = {**(objects or {}),
                   "categoryAxis": [{"properties": {"showAxisTitle": lit("false"),
                                                    **({"axisType": lit("'Categorical'")} if categorical else {})}}],
                   "valueAxis": [{"properties": {"showAxisTitle": lit("false")}}]}
    if objects:
        single["objects"] = objects
    if renames:
        single["columnProperties"] = {k: {"displayName": v} for k, v in renames.items()}
    cfg = {"name": name, "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": z, "width": w, "height": h}}], "singleVisual": single}
    return {"x": x, "y": y, "z": z, "width": w, "height": h, "config": json.dumps(cfg)}


def textbox(name, pos, lines):
    x, y, w, h, z = pos
    paras = [{"textRuns": [{"value": ln, "textStyle": {"fontWeight": "bold", "fontSize": "14pt"} if i == 0 else {"fontSize": "10pt"}}]}
             for i, ln in enumerate(lines)]
    cfg = {"name": name, "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": z, "width": w, "height": h}}],
           "singleVisual": {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": paras}}]}}}
    return {"x": x, "y": y, "z": z, "width": w, "height": h, "config": json.dumps(cfg)}


CARD = {"labels": [{"properties": {"labelDisplayUnits": lit("1D"), "fontSize": lit("22D")}}],
        "categoryLabels": [{"properties": {"show": lit("false")}}]}


def card(name, entity, measure, x, y, w, z, label):
    return visual(name, "card", (x, y, w, 96, z), {"Values": [m(entity, measure)]}, label, objects=CARD)


def slicer(name, entity, column, x, y, w, z, label):
    return visual(name, "slicer", (x, y, w, 76, z), {"Values": [c(entity, column)]}, label,
                  objects={"data": [{"properties": {"mode": lit("'Dropdown'")}}],
                           "header": [{"properties": {"show": lit("false")}}],
                           "items": [{"properties": {"textSize": lit("9D")}}]})


def colors(*hexes):
    """Series colours in measure order (dataPoint per series)."""
    # The first colour is also the chart's default: a single-series chart ignores a series selector.
    first = {"properties": {"defaultColor": {"solid": {"color": lit(f"'{hexes[0][1]}'")}}}}
    return {"dataPoint": [first] + [{"properties": {"fill": {"solid": {"color": lit(f"'{h}'")}}},
                                     "selector": {"metadata": sel}} for sel, h in hexes]}


NOTE = "Synthetic data. Thai baht, VAT excluded, staff sales excluded, net of returns."
BUCKETS = [m(F, "Matched Member Sales"), m(F, "No Member ID Captured Sales"), m(F, "Unresolved Member Reference Sales")]
BUCKET_COLOURS = colors((f"{F}.Matched Member Sales", TEAL), (f"{F}.No Member ID Captured Sales", GREY),
                        (f"{F}.Unresolved Member Reference Sales", AMBER))
DATE_RANGE = visual("fsd", "slicer", (430, 4, 316, 92, 24), {"Values": [c(F, "sale_date")]}, "Dates",
                    objects={"data": [{"properties": {"mode": lit("'Between'")}}],
                             "header": [{"properties": {"show": lit("false")}}],
                             "date": [{"properties": {"textSize": lit("9D")}}],
                             "slider": [{"properties": {"show": lit("true")}}]})  # drag to set the range
FILTERS = [DATE_RANGE, slicer("fs0", S, "region", 760, 12, 120, 20, "Region"), slicer("fs1", S, "format", 888, 12, 120, 21, "Format"),
           slicer("fs2", F, "category", 1016, 12, 120, 22, "Category"), slicer("fs3", F, "on_offer", 1144, 12, 112, 23, "On offer")]


def page_filters(prefix):
    out = []
    for v in FILTERS:
        cfg = json.loads(v["config"])
        cfg["name"] = prefix + cfg["name"]
        out.append({**v, "config": json.dumps(cfg)})
    return out


trading = [
    textbox("p0t", (24, 8, 396, 84, 0), ["Member Trading", NOTE + " Margin and repeat purchase are not measured yet."]),
    *page_filters("p0"),
    card("p0c0", F, "Store Net Sales", 24, 100, 236, 1, "Store net sales"),
    card("p0c1", F, "Average Daily Sales", 270, 100, 236, 2, "Average per trading day"),
    card("p0c2", F, "Member Match Rate", 516, 100, 236, 3, "Tied to a member"),
    card("p0c3", F, "Unresolved Rate", 762, 100, 236, 4, "Card the CRM does not know"),
    card("p0c4", F, "Offer Share", 1008, 100, 248, 5, "Sold on promotion"),
    visual("p0day", "columnChart", (24, 212, 760, 488, 6), {"Category": [c(D, "full_date")], "Y": BUCKETS},
           "Store sales by day, split by member bucket", order_by=(D, "full_date", 1), objects=BUCKET_COLOURS,
           renames={f"{F}.Matched Member Sales": "Matched member", f"{F}.No Member ID Captured Sales": "No member ID",
                    f"{F}.Unresolved Member Reference Sales": "Unresolved card"}),
    visual("p0store", "clusteredBarChart", (800, 212, 456, 488, 7),
           {"Category": [c(S, "store_name")], "Y": [m(F, "Member Match Rate")]},
           "Share of sales tied to a member, by store", order_by=(S, "store_name", 1),
           objects=colors((f"{F}.Member Match Rate", TEAL))),
]

stores = [
    textbox("p1t", (24, 8, 396, 112, 0), ["Stores & Regions",
                                          "Udon Thani (ST09) issues new cards the CRM has not registered yet: its members shop, but their sales cannot be tied to them until the card mapping is approved."]),
    *page_filters("p1"),
    visual("p1mx", "pivotTable", (24, 128, 760, 572, 1),
           {"Rows": [c(S, "region"), c(S, "store_name")],
            "Values": [m(F, "Store Net Sales"), *BUCKETS, m(F, "Member Match Rate"), m(F, "Unresolved Rate")]},
           "Member buckets by region and store (they add back to the store total)",
           renames={f"{F}.Store Net Sales": "Store total", f"{F}.Matched Member Sales": "Matched",
                    f"{F}.No Member ID Captured Sales": "No member ID", f"{F}.Unresolved Member Reference Sales": "Unresolved card",
                    f"{F}.Member Match Rate": "Match rate", f"{F}.Unresolved Rate": "Unresolved rate"}),
    visual("p1unres", "clusteredBarChart", (800, 128, 456, 276, 2),
           {"Category": [c(S, "store_name")], "Y": [m(F, "Unresolved Member Reference Sales")]},
           "Sales on cards the CRM does not know", order_by=(S, "store_name", 1),
           objects=colors((f"{F}.Unresolved Member Reference Sales", AMBER))),
    visual("p1fmt", "clusteredColumnChart", (800, 414, 456, 286, 3),
           {"Category": [c(S, "format")], "Y": [m(F, "Member Match Rate"), m(F, "Unresolved Rate")]},
           "Match rate and unresolved rate by store format",
           objects=colors((f"{F}.Member Match Rate", TEAL), (f"{F}.Unresolved Rate", AMBER))),
]

offer = [
    textbox("p2t", (24, 8, 396, 84, 0), ["Promotions",
                                          "A monthly offer on three products, whole-category offers for Songkran, 11.11, 12.12 and New Year, and PROMO-SKIN-01. Promoted sales tied to a member are the part a member campaign could be measured on."]),
    *page_filters("p2"),
    card("p2c0", F, "Sales On Offer", 24, 100, 300, 1, "Sold on promotion"),
    card("p2c1", F, "Offer Share", 340, 100, 300, 2, "Share of store sales"),
    card("p2c2", F, "Offer Matched Member Sales", 656, 100, 300, 3, "Promoted sales tied to a member"),
    card("p2c3", F, "Offer Member Match Rate", 972, 100, 284, 4, "Promoted sales match rate (empty when nothing was on offer)"),
    visual("p2day", "columnChart", (24, 212, 620, 488, 5), {"Category": [c(D, "full_date")], "Y": [m(F, "Promoted Sales On The Day")]},
           "Promoted sales by day", order_by=(D, "full_date", 1),
           objects=colors((f"{F}.Promoted Sales On The Day", TEAL))),
    visual("p2cat", "clusteredBarChart", (660, 212, 596, 488, 6),
           {"Category": [c(F, "promo_id")], "Y": [m(F, "Promoted Sales On The Day"), m(F, "Offer Matched Member Sales")]},
           "Promoted sales by promotion, and the part tied to a member",
           objects=colors((f"{F}.Promoted Sales On The Day", GREY), (f"{F}.Offer Matched Member Sales", TEAL))),
]

recon = [
    textbox("p3t", (24, 8, 1232, 84, 0), ["Finance Reconciliation",
                                           "Correction: fixes an error. Scope: sales the warehouse never covered. Policy: a choice Finance makes. The bridge covers the whole period loaded; the date filter on the other pages does not apply here."]),
    card("p3c0", R, "Warehouse Net Sales", 24, 100, 300, 1, "Existing warehouse"),
    card("p3c1", R, "Finance Net Sales", 340, 100, 300, 2, "Illustrative Finance definition"),
    card("p3c2", R, "Warehouse Gap", 656, 100, 300, 3, "Gap the rules explain"),
    card("p3c3", R, "Bridge Residual", 972, 100, 284, 4, "Left unexplained"),
    visual("p3wf", "waterfallChart", (24, 212, 560, 488, 5), {"Category": [c(R, "step")], "Y": [m(R, "Waterfall Amount")]},
           "Warehouse to Finance, rule by rule (the last bar is the Finance figure)", order_by=(R, "step_order", 1),
           objects={"labels": [{"properties": {"show": lit("true"), "labelDisplayUnits": lit("1D")}}]}),
    visual("p3tbl", "tableEx", (600, 212, 656, 488, 6),
           {"Values": [c(R, "step"), m(R, "Bridge Amount"), c(R, "kind"), c(R, "reason")]},
           "Why each line exists", order_by=(R, "step_order", 1),
           # No total row: it would add the totals to the steps. Text wraps so "Why" stays on the page.
           objects={"total": [{"properties": {"totals": lit("false")}}],
                    "values": [{"properties": {"wordWrap": lit("true")}}],
                    "columnHeaders": [{"properties": {"wordWrap": lit("true")}}],
                    "columnWidth": [{"properties": {"value": lit("150D")}, "selector": {"metadata": f"{R}.step"}},
                                    {"properties": {"value": lit("110D")}, "selector": {"metadata": f"{R}.Bridge Amount"}},
                                    {"properties": {"value": lit("80D")}, "selector": {"metadata": f"{R}.kind"}},
                                    {"properties": {"value": lit("290D")}, "selector": {"metadata": f"{R}.reason"}}]},
           renames={f"{R}.step": "Step", f"{R}.kind": "Kind", f"{R}.Bridge Amount": "Baht", f"{R}.reason": "Why"}),
]


def section(name, display, visuals):
    return {"name": name, "displayName": display, "width": 1280, "height": 720, "config": json.dumps({"visibility": 0}),
            "displayOption": 1, "filters": "[]", "visualContainers": visuals}


report = {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/1.0.0/schema.json",
    "config": json.dumps({"version": "5.43", "themeCollection": {"baseTheme": {"name": "CY24SU10"}},
                          # Selecting a bar FILTERS the other visuals; highlighting faded every column to
                          # nothing for a category without the offer, so it looked as if nothing reacted.
                          "settings": {"defaultFilterActionIsDataFilter": True}}),
    "layoutOptimization": 0,
    "sections": [section("page00", "Member Trading", trading), section("page01", "Stores & Regions", stores),
                 section("page02", "Promotions", offer), section("page03", "Finance Reconciliation", recon)],
}

os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2, ensure_ascii=False)
with open(os.path.join(OUT, "definition.pbir"), "w", encoding="utf-8") as f:
    json.dump({"version": "4.0", "datasetReference": {"byPath": {"path": "../sm_lakewell_retail_member_sales.SemanticModel"}}}, f, indent=2)
with open(os.path.join(OUT, ".platform"), "w", encoding="utf-8") as f:
    json.dump({"$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
               "metadata": {"type": "Report", "displayName": "rpt_lakewell_retail_member_trading"},
               "config": {"version": "2.0", "logicalId": "28b5b695-400d-5a91-a6f5-15e9f769ebee"}}, f, indent=2)
print("written", OUT)
