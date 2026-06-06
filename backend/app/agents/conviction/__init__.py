"""Conviction Engine — evidence-gated, self-debating, self-learning lead generation."""
from app.agents.conviction.engine import ConvictionEngine, ConvictionResult
from app.agents.conviction.schema import (
    Criterion, EvidenceItem, EvidenceStrength, Disqualifier,
    DisqualifierSeverity, ProofDossier, score_dossier,
)

__all__ = [
    "ConvictionEngine", "ConvictionResult",
    "Criterion", "EvidenceItem", "EvidenceStrength", "Disqualifier",
    "DisqualifierSeverity", "ProofDossier", "score_dossier",
]
