"""Embeddings timbraux — étage B (SPEC §4.8), interface enfichable.

`MelProjectionEmbedding` (par défaut) : statistiques log-mel (moyenne,
écart-type, deltas) projetées par une matrice gaussienne **figée par graine**
vers 512 d, L2-normalisées. Déterministe, hermétique, sans poids externes —
c'est le « repli déterministe » du PLAN (M4-2.3).

PANNs CNN14 / OpenL3 (embeddings appris + familles AudioSet) se branchent
derrière le même `Protocol` : leurs poids (~300 Mo, miroirs Zenodo/GitHub)
ne sont pas récupérables depuis cet environnement ni souhaitables en CI —
voir ADR-0006. `make_embedding_model` est le point de configuration
(`ORPHEE_EMBEDDING`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    import numpy as np

EMBEDDING_DIM = 512


@runtime_checkable
class EmbeddingModel(Protocol):
    name: str
    version: str
    dim: int

    def embed(self, audio: np.ndarray[Any, Any], sample_rate: int) -> np.ndarray[Any, Any]: ...


class MelProjectionEmbedding:
    """Projection aléatoire figée de statistiques log-mel (64 bandes)."""

    name = "melproj"
    version = "1"
    dim = EMBEDDING_DIM

    _SEED = 20260719  # graine figée : embeddings stables entre exécutions
    _N_MELS = 64

    def __init__(self) -> None:
        self._projection: np.ndarray[Any, Any] | None = None

    def _matrix(self, features: int) -> np.ndarray[Any, Any]:
        import numpy as np

        if self._projection is None or self._projection.shape[0] != features:
            rng = np.random.default_rng(self._SEED)
            self._projection = rng.standard_normal((features, self.dim)).astype(
                np.float32
            ) / np.sqrt(features)
        return self._projection

    def embed(self, audio: np.ndarray[Any, Any], sample_rate: int) -> np.ndarray[Any, Any]:
        import librosa
        import numpy as np

        y = np.asarray(audio, dtype=np.float32)
        if y.ndim > 1:
            y = y.mean(axis=1)
        if len(y) < sample_rate // 20 or float(np.max(np.abs(y))) < 1e-6:
            return np.zeros(self.dim, dtype=np.float32)
        y = y / np.max(np.abs(y))

        mel = librosa.feature.melspectrogram(
            y=y, sr=sample_rate, n_mels=self._N_MELS, fmax=sample_rate / 2
        )
        log_mel = np.log(np.maximum(mel, 1e-10))
        delta = np.abs(np.diff(log_mel, axis=1)) if log_mel.shape[1] > 1 else log_mel * 0
        features = np.concatenate(
            [
                log_mel.mean(axis=1),
                log_mel.std(axis=1),
                delta.mean(axis=1) if delta.shape[1] else np.zeros(self._N_MELS),
                np.percentile(log_mel, 90, axis=1),
            ]
        ).astype(np.float32)
        # Normalisation des features avant projection (robuste au niveau).
        features = (features - features.mean()) / max(float(features.std()), 1e-6)

        projected = features @ self._matrix(len(features))
        norm = float(np.linalg.norm(projected))
        return np.asarray(projected / norm if norm > 0 else projected, dtype=np.float32)


def make_embedding_model(kind: str = "melproj") -> EmbeddingModel:
    """Fabrique configurée par `ORPHEE_EMBEDDING` (panns branchable ici)."""
    if kind == "melproj":
        return MelProjectionEmbedding()
    raise ValueError(f"modèle d'embedding inconnu : {kind!r}")
