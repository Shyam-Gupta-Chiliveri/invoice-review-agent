"""Knowledge graph for one review batch.

Nodes are the things on the documents and in the order file: a vendor, a
document, an IBAN, a purchase order. Edges are the relationships extraction
found: who issued the document, which account it asks to pay, which order it
cites, and which vendor that order belongs to.

The shared-IBAN check is a graph query: one IBAN node reached by documents
whose vendors are not the same vendor.
"""
from __future__ import annotations

import networkx as nx

from rules import same_vendor


def _id(kind: str, key: str) -> str:
    return f"{kind}:{key}"


def build_graph(docs: list[dict], orders: dict) -> nx.DiGraph:
    g = nx.DiGraph()
    for po, order in orders.items():
        po_id = _id("po", po)
        g.add_node(po_id, type="PurchaseOrder", label=po, vendor=order.get("vendor") or "")
        if order.get("vendor"):
            vendor_id = _id("vendor", order["vendor"])
            g.add_node(vendor_id, type="Vendor", label=order["vendor"])
            g.add_edge(po_id, vendor_id, type="ORDERED_FROM")

    for doc in docs:
        if doc.get("needs_reading"):
            continue
        doc_id = _id("doc", doc["file"])
        g.add_node(doc_id, type="Document", label=doc["file"],
                   invoice_number=doc.get("invoice_number") or "", kind=doc.get("doc_kind") or "")
        if doc.get("vendor"):
            vendor_id = _id("vendor", doc["vendor"])
            g.add_node(vendor_id, type="Vendor", label=doc["vendor"])
            g.add_edge(doc_id, vendor_id, type="ISSUED_BY")
        if doc.get("iban"):
            iban_id = _id("iban", doc["iban"])
            g.add_node(iban_id, type="IBAN", label=doc["iban"])
            g.add_edge(doc_id, iban_id, type="PAYS_TO")
        if doc.get("po"):
            po_id = _id("po", doc["po"])
            if po_id not in g:
                g.add_node(po_id, type="PurchaseOrder", label=doc["po"], vendor="")
            g.add_edge(doc_id, po_id, type="REFERENCES")
    return g


def _docs_paying(g: nx.DiGraph, iban_id: str) -> list[str]:
    return [src for src, _, data in g.in_edges(iban_id, data=True) if data.get("type") == "PAYS_TO"]


def _vendor_of(g: nx.DiGraph, doc_id: str) -> str:
    for _, dst, data in g.out_edges(doc_id, data=True):
        if data.get("type") == "ISSUED_BY":
            return g.nodes[dst].get("label") or ""
    return ""


def shared_vendors(g: nx.DiGraph) -> dict[str, list[str]]:
    """file -> other vendors that pay the same IBAN. This is the IBAN-ring query."""
    rings: dict[str, list[str]] = {}
    for node, attrs in g.nodes(data=True):
        if attrs.get("type") != "IBAN":
            continue
        doc_ids = _docs_paying(g, node)
        named = [(doc_id, _vendor_of(g, doc_id)) for doc_id in doc_ids]
        for doc_id, vendor in named:
            others = sorted({
                other for other_id, other in named
                if other_id != doc_id and other and not same_vendor(other, vendor)
            })
            file_name = g.nodes[doc_id].get("label") or doc_id.split(":", 1)[-1]
            rings[file_name] = others
    return rings


def export_graph(g: nx.DiGraph, rings: dict[str, list[str]]) -> dict:
    nodes = [{"id": node, **attrs} for node, attrs in g.nodes(data=True)]
    edges = [{"source": src, "target": dst, "type": data.get("type")} for src, dst, data in g.edges(data=True)]
    shared = [
        {"iban": g.nodes[node]["label"], "vendors": sorted({_vendor_of(g, doc) for doc in _docs_paying(g, node)} - {""})}
        for node, attrs in g.nodes(data=True)
        if attrs.get("type") == "IBAN" and len({_vendor_of(g, doc) for doc in _docs_paying(g, node)} - {""}) > 1
    ]
    return {
        "nodes": nodes,
        "edges": edges,
        "counts": {
            "nodes": g.number_of_nodes(),
            "edges": g.number_of_edges(),
            "vendors": sum(1 for _, a in g.nodes(data=True) if a.get("type") == "Vendor"),
            "documents": sum(1 for _, a in g.nodes(data=True) if a.get("type") == "Document"),
            "ibans": sum(1 for _, a in g.nodes(data=True) if a.get("type") == "IBAN"),
            "purchase_orders": sum(1 for _, a in g.nodes(data=True) if a.get("type") == "PurchaseOrder"),
        },
        "queries": {
            "shared_iban_by_document": rings,
            "ibans_used_by_several_vendors": shared,
        },
    }
