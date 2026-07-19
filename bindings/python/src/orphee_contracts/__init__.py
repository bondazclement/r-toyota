"""Lecture Python des contrats Orphée.

Le sous-paquet ``gen`` est produit par ``contracts/generate.py`` (flatc épinglé,
``--gen-onefile``) et n'est jamais commité. Ce paquet expose des aides typées
au-dessus du code généré, dont la **représentation canonique** d'un score —
structure pivot commune aux lecteurs C, Python et TS pour les tests round-trip
(job CI ``m0-roundtrip``).
"""

from orphee_contracts.score import (
    SCORE_FILE_IDENTIFIER,
    load_score,
    score_to_canonical,
)

__all__ = ["SCORE_FILE_IDENTIFIER", "load_score", "score_to_canonical"]
