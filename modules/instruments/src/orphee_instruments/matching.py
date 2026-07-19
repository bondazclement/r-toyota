"""Fusion et explication des appariements (SPEC §4.8) — pur calcul, sans DB.

score = α · cos(embedding) + β · (1 − dist_mahalanobis(descripteurs))

- la distance de Mahalanobis est prise à covariance diagonale : sur des
  descripteurs z-scorés corpus, c'est la distance euclidienne moyenne ;
  `1 − d` est borné à [0, 1] via une échelle douce (d/3 écarts-types) ;
- α/β par défaut viennent de la calibration du test de sortie M4
  (`calibrate`, consignée dans benchmarks/metrics.json) ;
- chaque score est accompagné des **top-5 descripteurs contributifs** en
  langage naturel (SPEC : « attaque très courte, forte inharmonicité → cordes
  pincées acier »).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import numpy as np

from orphee_instruments.descriptors import DESCRIPTOR_GLOSS, DESCRIPTOR_NAMES

DEFAULT_ALPHA = 0.6
DEFAULT_BETA = 0.4
_MAHALANOBIS_SCALE = 3.0  # d = 3 écarts-types ⇒ similarité descripteurs 0


@dataclass(frozen=True)
class FusedScore:
    score: float
    embedding_cosine: float
    descriptor_similarity: float
    explanation: list[str]


def zscore(
    vector: np.ndarray[Any, Any], mean: np.ndarray[Any, Any], std: np.ndarray[Any, Any]
) -> np.ndarray[Any, Any]:
    import numpy as np

    safe_std = np.where(np.asarray(std) > 1e-9, std, 1.0)
    return np.asarray((np.asarray(vector, dtype=np.float64) - mean) / safe_std, dtype=np.float64)


def descriptor_similarity(z_a: np.ndarray[Any, Any], z_b: np.ndarray[Any, Any]) -> float:
    """`1 − d_mahalanobis` borné : 1 = timbres identiques, 0 = ≥ 3 σ d'écart."""
    import numpy as np

    distance = float(np.sqrt(np.mean((z_a - z_b) ** 2)))
    return max(0.0, 1.0 - distance / _MAHALANOBIS_SCALE)


def fuse(
    embedding_cosine: float,
    z_track: np.ndarray[Any, Any],
    z_instrument: np.ndarray[Any, Any],
    alpha: float = DEFAULT_ALPHA,
    beta: float = DEFAULT_BETA,
    top: int = 5,
) -> FusedScore:
    similarity = descriptor_similarity(z_track, z_instrument)
    cosine = max(0.0, min(1.0, embedding_cosine))
    return FusedScore(
        score=alpha * cosine + beta * similarity,
        embedding_cosine=embedding_cosine,
        descriptor_similarity=similarity,
        explanation=explain(z_track, z_instrument, top=top),
    )


def explain(
    z_track: np.ndarray[Any, Any], z_instrument: np.ndarray[Any, Any], top: int = 5
) -> list[str]:
    """Top-N descripteurs contributifs, en langage naturel.

    Contribution = proximité des deux z-scores × caractère distinctif (|z|
    élevé des deux côtés, même signe) — un descripteur banal (z ≈ 0) ou en
    désaccord n'explique rien.
    """
    import numpy as np

    contributions: list[tuple[float, int]] = []
    for index, name in enumerate(DESCRIPTOR_NAMES):
        if name not in DESCRIPTOR_GLOSS:
            continue
        zt, zi = float(z_track[index]), float(z_instrument[index])
        if zt * zi <= 0:  # signes opposés : pas un point commun
            continue
        closeness = float(np.exp(-abs(zt - zi)))
        distinctiveness = min(abs(zt), abs(zi))
        contributions.append((closeness * distinctiveness, index))

    contributions.sort(reverse=True)
    phrases: list[str] = []
    for _, index in contributions[:top]:
        name = DESCRIPTOR_NAMES[index]
        short, low, high = DESCRIPTOR_GLOSS[name]
        z = float(z_instrument[index])
        if z >= 0.5:
            phrases.append(f"{high} ({short})")
        elif z <= -0.5:
            phrases.append(f"{low} ({short})")
        else:
            phrases.append(f"{short} similaire")
    return phrases


def pitch_weighted_cosine(
    track_embedding: np.ndarray[Any, Any],
    render_embeddings: list[tuple[int, np.ndarray[Any, Any]]],
    track_pitches: list[int],
    top: int = 3,
) -> float:
    """Re-classement fin (SPEC §4.8) : cosinus moyen des meilleurs rendus dont
    la hauteur tombe dans la tessiture effectivement jouée par la piste."""
    import numpy as np

    if not render_embeddings:
        return 0.0
    if track_pitches:
        lo, hi = min(track_pitches) - 3, max(track_pitches) + 3
        in_range = [e for pitch, e in render_embeddings if lo <= pitch <= hi]
    else:
        in_range = []
    candidates = in_range or [e for _, e in render_embeddings]
    cosines = sorted((float(np.dot(track_embedding, e)) for e in candidates), reverse=True)
    kept = cosines[: max(1, min(top, len(cosines)))]
    return sum(kept) / len(kept)


def calibrate(
    validation: list[tuple[float, np.ndarray[Any, Any], np.ndarray[Any, Any], bool]],
    alphas: tuple[float, ...] = (0.3, 0.4, 0.5, 0.6, 0.7, 0.8),
) -> tuple[float, float]:
    """Choisit (α, β=1−α) maximisant la séparation positifs/négatifs.

    `validation` : liste de (cos_embedding, z_track, z_instr, est_correct).
    Critère : écart moyen entre scores des paires correctes et incorrectes.
    """
    best = (DEFAULT_ALPHA, DEFAULT_BETA)
    best_margin = float("-inf")
    for alpha in alphas:
        beta = 1.0 - alpha
        positives: list[float] = []
        negatives: list[float] = []
        for cosine, z_track, z_instr, is_correct in validation:
            fused = fuse(cosine, z_track, z_instr, alpha=alpha, beta=beta, top=0)
            (positives if is_correct else negatives).append(fused.score)
        if not positives or not negatives:
            continue
        margin = sum(positives) / len(positives) - sum(negatives) / len(negatives)
        if margin > best_margin:
            best_margin = margin
            best = (alpha, beta)
    return best
