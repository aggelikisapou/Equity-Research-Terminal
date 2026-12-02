"""
Module 2: network/supply-chain graphs. There is no free, reliable data source for real supply-chain
relationships (tier-1/tier-2 suppliers, major customers) or for a rigorous "business overlap" score
between competitors, so both views are explicitly a *mock data generator* - deterministic (seeded by
ticker) so the same ticker always renders the same graph, letting the frontend be developed and
tested against stable data immediately, per the brief.

NetworkX is used for what it's actually good at here: holding the graph and computing degree
centrality, which drives node size in the "Competitor Orbit" view.
"""
import hashlib

import networkx as nx

from app.core.cache import ttl_cache
from app.core.config import settings
from app.services.market_data import fetch_info
from app.services.peers import fetch_peer_metrics, get_dynamic_peers

_SUPPLIER_NAMES = ["Foundry Partners", "Component Dynamics", "Precision Materials", "Logistics Core",
                   "Assembly Works", "Circuit Supply Co"]
_CUSTOMER_NAMES = ["Global Retail Group", "Enterprise Solutions Inc", "Consumer Direct", "Channel Partners Ltd"]

# Strategic partners, broadened beyond same-sector peers to a cross-industry ecosystem (Task 4):
# cloud/AI infrastructure, pharma/health-research collaboration, and banking/treasury relationships
# are common real-world partnership categories for a large company regardless of its own sector.
_STRATEGIC_PARTNERS = {
    "AI": ["Helios Cloud Compute", "Northgate AI Infrastructure", "Vantage Silicon Labs"],
    "Pharma": ["Meridian Biotech Research", "Cascade Clinical Partners", "Arbor Health Sciences"],
    "Banking": ["Continental Trust Bank", "Summit Capital Partners", "Keystone Treasury Services"],
}

_DURATION_STATUSES = [
    "3-year agreement · Active", "5-year master agreement · Active", "Evergreen (auto-renewing) · Active",
    "2-year agreement · Renewal pending", "4-year agreement · Active", "18-month pilot agreement · Active",
]

_SUPPLIER_RELATIONSHIP_TEMPLATES = [
    "{other} manufactures a key component used in {target}'s primary product line under a multi-year "
    "supply agreement. The arrangement includes minimum volume commitments and a periodic "
    "price-renegotiation clause tied to input-cost indices.",
    "{other} provides contract manufacturing and logistics support to {target}, with shared demand "
    "forecasting used to manage capacity during seasonal or cyclical surges.",
]
_CUSTOMER_RELATIONSHIP_TEMPLATES = [
    "{other} is a major channel partner reselling {target}'s products into its own enterprise customer "
    "base. Revenue under this arrangement is recognized on a sell-through basis.",
    "{other} purchases {target}'s output under a long-term, offtake-style agreement, giving both parties "
    "multi-year revenue and supply visibility.",
]
_PARTNER_RELATIONSHIP_TEMPLATES = {
    "AI": "{other} supplies cloud compute and AI infrastructure capacity that {target} relies on for "
         "model training and inference at scale. The agreement includes joint go-to-market commitments "
         "for AI-enabled products.",
    "Pharma": "{other} collaborates with {target} on applied research combining {target}'s technology "
             "with {other}'s clinical and regulatory expertise, with shared IP provisions for any "
             "resulting innovations.",
    "Banking": "{other} provides {target} with corporate banking services, including a revolving credit "
              "facility and treasury management support, plus payment-processing infrastructure.",
}
_COMPETITOR_RELATIONSHIP_TEMPLATE = (
    "{other} and {target} compete directly in overlapping product categories; analysts track relative "
    "market-share shifts between the two names each quarter. This is a competitive relationship, not a "
    "commercial one - there is no contract or agreement between the two companies."
)


def _seed(ticker: str) -> int:
    return int(hashlib.sha256(ticker.encode()).hexdigest(), 16) % (2 ** 31)


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _mock_agreement_date(seed_val: int) -> str:
    """A deterministic date within the past ~5 years - NOT a real filing date (see module docstring:
    there's no free source for real contract terms), but stable per ticker/edge so repeat requests
    render identically."""
    years_ago = seed_val % 5
    month = 1 + (seed_val // 5) % 12
    day = 1 + (seed_val // 60) % 28
    year = 2026 - years_ago
    return f"{year:04d}-{month:02d}-{day:02d}"


def _mock_relationship(target_label: str, other_label: str, kind: str, seed_val: int,
                       industry: str | None = None) -> dict:
    """Returns {relationshipSummary, agreementDate, durationStatus} for an edge. Competitor-overlap
    edges deliberately get agreementDate=durationStatus=None: two rivals don't have a "contract"
    with each other, and fabricating one just to fill the tooltip's fields would be worse than
    leaving them blank - the frontend tooltip omits those rows when they're None."""
    if kind == "competitor":
        summary = _COMPETITOR_RELATIONSHIP_TEMPLATE.format(other=other_label, target=target_label)
        return {"relationshipSummary": summary, "agreementDate": None, "durationStatus": None}

    if kind == "supplier":
        templates = _SUPPLIER_RELATIONSHIP_TEMPLATES
        summary = templates[seed_val % len(templates)].format(other=other_label, target=target_label)
    elif kind == "customer":
        templates = _CUSTOMER_RELATIONSHIP_TEMPLATES
        summary = templates[seed_val % len(templates)].format(other=other_label, target=target_label)
    elif kind == "strategic_partner" and industry:
        summary = _PARTNER_RELATIONSHIP_TEMPLATES[industry].format(other=other_label, target=target_label)
    else:
        summary = f"{other_label} has a commercial relationship with {target_label}."

    return {
        "relationshipSummary": summary,
        "agreementDate": _mock_agreement_date(seed_val),
        "durationStatus": _DURATION_STATUSES[seed_val % len(_DURATION_STATUSES)],
    }


@ttl_cache(settings.TTL_PEERS)
def build_competitor_orbit(ticker: str) -> dict:
    info = fetch_info(ticker) or {}
    peer_symbols = get_dynamic_peers(ticker, info)
    peer_rows = fetch_peer_metrics(tuple(peer_symbols))

    g = nx.Graph()
    g.add_node(ticker, market_cap=_num(info.get("marketCap")) or 5e10, node_type="target")
    for p in peer_symbols:
        p_info = fetch_info(p) or {}
        g.add_node(p, market_cap=_num(p_info.get("marketCap")) or 2e10, node_type="competitor")
        g.add_edge(ticker, p, weight=1.0, kind="competitor")
    # Peers also partially overlap with each other (seeded, so this is stable across restarts -
    # Python's builtin hash() is randomized per-process, so _seed()'s hashlib-based digest is used
    # instead of hash() to keep the graph identical on every request).
    for i, a in enumerate(peer_symbols):
        for b in peer_symbols[i + 1:]:
            if _seed(ticker + a + b) % 3 == 0:
                g.add_edge(a, b, weight=0.5, kind="competitor")

    centrality = nx.degree_centrality(g)

    nodes = [{
        "id": n, "label": n, "type": g.nodes[n]["node_type"], "industry": None,
        "marketCap": g.nodes[n]["market_cap"], "centrality": round(centrality[n], 3), "tier": None,
    } for n in g.nodes]
    edges = []
    for u, v, d in g.edges(data=True):
        rel = _mock_relationship(u, v, "competitor", _seed(ticker + u + v))
        edges.append({"source": u, "target": v, "weight": d.get("weight", 1.0), "label": "Competitive overlap", **rel})
    return {"nodes": nodes, "edges": edges}


@ttl_cache(settings.TTL_PEERS)
def build_supply_chain(ticker: str) -> dict:
    info = fetch_info(ticker) or {}
    seed = _seed(ticker)
    target_label = info.get("shortName") or ticker

    n_tier1 = 2 + seed % 3            # 2-4 tier-1 suppliers
    n_customers = 2 + (seed // 7) % 3  # 2-4 major customers
    partner_industries = list(_STRATEGIC_PARTNERS.keys())
    n_partners = 1 + (seed // 11) % len(partner_industries)   # 1-3 strategic partners

    g = nx.DiGraph()
    g.add_node(ticker, node_type="target")

    for i in range(n_tier1):
        name = f"{_SUPPLIER_NAMES[(seed + i) % len(_SUPPLIER_NAMES)]} (Tier 1)"
        node_id = f"supplier_t1_{i}"
        g.add_node(node_id, label=name, node_type="supplier", tier=1)
        g.add_edge(node_id, ticker, weight=1.0, label="Supplies to", kind="supplier")

        n_tier2 = 1 + (seed + i) % 2
        for j in range(n_tier2):
            t2_name = f"{_SUPPLIER_NAMES[(seed + i + j + 1) % len(_SUPPLIER_NAMES)]} (Tier 2)"
            t2_id = f"supplier_t2_{i}_{j}"
            g.add_node(t2_id, label=t2_name, node_type="supplier", tier=2)
            g.add_edge(t2_id, node_id, weight=0.6, label="Supplies to", kind="supplier")

    for i in range(n_customers):
        name = _CUSTOMER_NAMES[(seed + i) % len(_CUSTOMER_NAMES)]
        node_id = f"customer_{i}"
        g.add_node(node_id, label=name, node_type="customer", tier=None)
        g.add_edge(ticker, node_id, weight=1.0, label="Sells to", kind="customer")

    # Strategic partners (Task 4): a broader, cross-industry ecosystem beyond the supply chain -
    # AI infrastructure, pharma/health research, and banking/treasury are common real-world
    # partnership categories for a large company irrespective of its own sector.
    for i in range(n_partners):
        industry = partner_industries[(seed + i) % len(partner_industries)]
        names = _STRATEGIC_PARTNERS[industry]
        name = names[(seed + i) % len(names)]
        node_id = f"partner_{i}"
        g.add_node(node_id, label=name, node_type="strategic_partner", tier=None, industry=industry)
        g.add_edge(ticker, node_id, weight=0.8, label=f"Strategic Partner ({industry})",
                  kind="strategic_partner", industry=industry)

    g.nodes[ticker]["label"] = target_label
    g.nodes[ticker]["tier"] = None

    nodes = [{
        "id": n, "label": d.get("label", n), "type": d["node_type"], "tier": d.get("tier"),
        "industry": d.get("industry"), "marketCap": None, "centrality": None,
    } for n, d in g.nodes(data=True)]

    edges = []
    for u, v, d in g.edges(data=True):
        other_label = g.nodes[v]["label"] if u == ticker else g.nodes[u]["label"]
        rel = _mock_relationship(target_label, other_label, d.get("kind", "supplier"),
                                 _seed(ticker + u + v), industry=d.get("industry"))
        edges.append({"source": u, "target": v, "weight": d.get("weight", 1.0), "label": d.get("label"), **rel})
    return {"nodes": nodes, "edges": edges}


def build_network(ticker: str, view_type: str) -> dict:
    if view_type == "splc":
        return build_supply_chain(ticker)
    return build_competitor_orbit(ticker)
