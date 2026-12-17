import json
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import PROJECT_ROOT
from app.services.rag_service import rag_service

DATASET_PATH = PROJECT_ROOT / "data" / "evaluation_dataset" / "retrieval_cases.json"


def evaluate_retrieval(session: Session, limit: int = 4) -> dict[str, Any]:
    cases = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    results = []
    scores = []
    for case in cases:
        sources = rag_service.search(session, case["query"], limit=limit)
        retrieved_documents = list(dict.fromkeys(source.filename for source in sources))
        relevant_count = sum(1 for name in retrieved_documents if name == case["expected_document"])
        precision = relevant_count / max(1, len(retrieved_documents))
        recall = 1.0 if case["expected_document"] in retrieved_documents else 0.0
        scores.append(precision)
        results.append({
            "id": case["id"], "query": case["query"], "expected_document": case["expected_document"],
            "retrieved_documents": retrieved_documents, "precision": precision, "recall": recall,
            "retrieved_terms": [term for term in case.get("expected_terms", [])
                                if any(term.lower() in source.excerpt.lower() for source in sources)],
        })
    return {
        "case_count": len(results),
        "precision_at_k": sum(scores) / len(scores) if scores else 0.0,
        "recall_at_k": sum(item["recall"] for item in results) / len(results) if results else 0.0,
        "k": limit,
        "results": results,
        "limitations": "Small synthetic retrieval set; scores do not measure answer faithfulness or replace human review.",
    }
