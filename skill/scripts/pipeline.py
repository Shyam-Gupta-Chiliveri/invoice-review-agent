"""LangChain pipeline: extract the invoice, build the knowledge graph, then decide.

The chain is three steps, each a LangChain runnable:

1. Extract — pdfplumber for a PDF text layer, OCR or Claude for a photo.
2. Graph — vendors, documents, IBANs and purchase orders, linked by what was extracted.
3. Decide — the fixed rules. The shared-IBAN finding comes from the graph query.

No model call sits in this chain, so a run stays reproducible.
"""
from __future__ import annotations

from pathlib import Path

from langchain_core.runnables import RunnableLambda

from extract import read_document
from graph import build_graph, export_graph, shared_vendors
from rules import check, decide


def _extract(state: dict) -> dict:
    docs = [read_document(path, state["extracted"], ocr=state["ocr"]) for path in state["files"]]
    return {**state, "docs": docs}


def _graph(state: dict) -> dict:
    g = build_graph(state["docs"], state["orders"])
    rings = shared_vendors(g)
    for doc in state["docs"]:
        # Empty list means the graph was queried and found no other vendor.
        doc["graph_shared_vendors"] = rings.get(doc["file"], [])
    return {**state, "graph_export": export_graph(g, rings)}


def _decide(state: dict) -> dict:
    readable = [doc for doc in state["docs"] if not doc["needs_reading"]]
    results = []
    for doc in state["docs"]:
        others = [other for other in readable if other is not doc]
        findings = check(doc, others, state["orders"])
        verdict = decide(doc, findings)
        results.append({
            **verdict,
            "file": doc["file"],
            "read_by": doc["source"],
            "document": {key: value for key, value in doc.items() if key != "file"},
            "findings": findings,
        })
    return {**state, "results": results}


def review_chain():
    """extract | graph | decide. Invoke with files, extracted dir, orders, and ocr flag."""
    return RunnableLambda(_extract) | RunnableLambda(_graph) | RunnableLambda(_decide)


def run_review(files: list[Path], extracted: Path, orders: dict, ocr: bool = True) -> dict:
    return review_chain().invoke({
        "files": files,
        "extracted": extracted,
        "orders": orders,
        "ocr": ocr,
    })
