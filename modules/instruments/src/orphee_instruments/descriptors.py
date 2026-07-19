"""Descripteurs timbraux interprétables — étage A (SPEC §4.8).

Vecteur `d ∈ ℝ^~120` sur `librosa`/`numpy`/`scipy` **uniquement** (essentia
est AGPL — écarté). Chaque dimension est nommée (`DESCRIPTOR_NAMES`) : c'est
ce qui rend l'appariement **explicable** (top-5 contributifs, SPEC §4.8).

Groupes :
- spectral : centroïde, étalement, asymétrie, aplatissement, flatness,
  roll-off 85/95, flux, contraste (7 bandes) — moyenne + écart-type ;
- cepstral : MFCC 20 (moyenne + écart-type + delta moyen) ;
- temporel : attaque, décroissance, centroïde temporel, ZCR, crête,
  déviation d'enveloppe ;
- harmonique : HNR, inharmonicité, déviation d'enveloppe spectrale,
  tristimulus 1-3, rapport impairs/pairs.

Les statistiques (moyenne/écart-type du corpus) pour le z-score vivent en
base : ici tout est brut et déterministe.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import numpy as np

_N_MFCC = 20
_N_CONTRAST = 7  # bandes de contraste spectral librosa (n_bands=6 → 7 lignes)
_N_HARMONICS = 12  # partiels examinés pour inharmonicité/tristimulus


def _names() -> list[str]:
    names: list[str] = []
    for stat in ("mean", "std"):
        names += [
            f"spectral_centroid_{stat}",
            f"spectral_bandwidth_{stat}",
            f"spectral_skewness_{stat}",
            f"spectral_kurtosis_{stat}",
            f"spectral_flatness_{stat}",
            f"spectral_rolloff85_{stat}",
            f"spectral_rolloff95_{stat}",
            f"spectral_flux_{stat}",
        ]
        names += [f"spectral_contrast{band}_{stat}" for band in range(_N_CONTRAST)]
        names += [f"band_energy_{band}_{stat}" for band in ("sub", "low", "mid", "high")]
    names += [f"mfcc{i:02d}_mean" for i in range(_N_MFCC)]
    names += [f"mfcc{i:02d}_std" for i in range(_N_MFCC)]
    names += [f"mfcc{i:02d}_delta" for i in range(_N_MFCC)]
    names += [
        "attack_time",
        "decay_slope",
        "temporal_centroid",
        "zcr_mean",
        "zcr_std",
        "crest_factor",
        "envelope_deviation",
    ]
    names += [
        "hnr",
        "inharmonicity",
        "spectral_envelope_deviation",
        "tristimulus1",
        "tristimulus2",
        "tristimulus3",
        "odd_even_ratio",
    ]
    return names


DESCRIPTOR_NAMES: tuple[str, ...] = tuple(_names())
DESCRIPTOR_DIM = len(DESCRIPTOR_NAMES)

# Libellés naturels pour les explications (SPEC §4.8) : (nom court, bas, haut).
DESCRIPTOR_GLOSS: dict[str, tuple[str, str, str]] = {
    "spectral_centroid_mean": ("brillance", "timbre sombre", "timbre brillant"),
    "spectral_bandwidth_mean": ("étalement spectral", "spectre concentré", "spectre large"),
    "spectral_flatness_mean": ("bruit/tonalité", "son très tonal", "son bruité"),
    "spectral_rolloff85_mean": ("énergie aiguë", "peu d'aigus", "riche en aigus"),
    "spectral_flux_mean": ("stabilité spectrale", "spectre stable", "spectre mouvant"),
    "attack_time": ("attaque", "attaque très courte", "attaque lente"),
    "decay_slope": ("décroissance", "résonance longue", "extinction rapide"),
    "temporal_centroid": ("profil d'énergie", "énergie à l'attaque", "énergie soutenue"),
    "zcr_mean": ("rugosité", "onde lisse", "onde rugueuse"),
    "crest_factor": ("dynamique", "niveau constant", "transitoires marqués"),
    "envelope_deviation": ("régularité d'enveloppe", "enveloppe régulière", "enveloppe accidentée"),
    "hnr": ("rapport harmonique/bruit", "souffle dominant", "harmoniques dominantes"),
    "inharmonicity": ("inharmonicité", "partiels justes", "partiels étirés (cordes raides)"),
    "spectral_envelope_deviation": ("relief du spectre", "spectre lisse", "formants marqués"),
    "tristimulus1": ("poids du fondamental", "fondamental discret", "fondamental dominant"),
    "tristimulus2": ("médiums (partiels 2-4)", "médiums discrets", "médiums riches"),
    "tristimulus3": ("aigus (partiels 5+)", "aigus discrets", "partiels aigus riches"),
    "odd_even_ratio": ("impairs/pairs", "partiels pairs présents", "partiels impairs dominants"),
    "band_energy_sub_mean": ("graves (<200 Hz)", "peu de graves", "graves puissants"),
    "band_energy_low_mean": ("bas-médiums", "bas-médiums discrets", "bas-médiums pleins"),
    "band_energy_mid_mean": ("médiums (1-4 kHz)", "médiums en retrait", "médiums présents"),
    "band_energy_high_mean": ("aigus (>4 kHz)", "aigus doux", "aigus scintillants"),
}


def compute_descriptors(audio: np.ndarray[Any, Any], sample_rate: int) -> np.ndarray[Any, Any]:
    """Vecteur de descripteurs (float32, `DESCRIPTOR_DIM` dimensions)."""
    import librosa
    import numpy as np
    import scipy.stats

    y = np.asarray(audio, dtype=np.float32)
    if y.ndim > 1:
        y = y.mean(axis=1)
    if len(y) < sample_rate // 10 or float(np.max(np.abs(y))) < 1e-6:
        return np.zeros(DESCRIPTOR_DIM, dtype=np.float32)
    y = y / np.max(np.abs(y))

    n_fft, hop = 2048, 512
    stft = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop))
    power = stft**2
    freqs = librosa.fft_frequencies(sr=sample_rate, n_fft=n_fft)
    frame_energy = power.sum(axis=0)
    active = frame_energy > frame_energy.max() * 1e-4
    if not active.any():
        return np.zeros(DESCRIPTOR_DIM, dtype=np.float32)

    values: list[float] = []

    # --- Spectral (moyenne puis écart-type, mêmes 15 mesures) ----------------
    centroid = librosa.feature.spectral_centroid(S=stft, sr=sample_rate)[0]
    bandwidth = librosa.feature.spectral_bandwidth(S=stft, sr=sample_rate)[0]
    flatness = librosa.feature.spectral_flatness(S=stft)[0]
    rolloff85 = librosa.feature.spectral_rolloff(S=stft, sr=sample_rate, roll_percent=0.85)[0]
    rolloff95 = librosa.feature.spectral_rolloff(S=stft, sr=sample_rate, roll_percent=0.95)[0]
    flux = np.sqrt((np.diff(stft, axis=1) ** 2).sum(axis=0))
    contrast = librosa.feature.spectral_contrast(S=stft, sr=sample_rate, n_bands=_N_CONTRAST - 1)

    # Asymétrie/aplatissement de la distribution spectrale par trame.
    prob = power / np.maximum(power.sum(axis=0, keepdims=True), 1e-12)
    mean_freq = (freqs[:, None] * prob).sum(axis=0)
    dev = freqs[:, None] - mean_freq[None, :]
    variance = np.maximum((dev**2 * prob).sum(axis=0), 1e-12)
    skewness = (dev**3 * prob).sum(axis=0) / variance**1.5
    kurtosis = (dev**4 * prob).sum(axis=0) / variance**2

    spectral_rows = [
        centroid[active],
        bandwidth[active],
        skewness[active],
        kurtosis[active],
        flatness[active],
        rolloff85[active],
        rolloff95[active],
        flux[active[1:]] if active[1:].any() else np.zeros(1),
    ] + [contrast[band][active] for band in range(_N_CONTRAST)]
    # Rapports d'énergie par bandes fixes (graves/bas-médiums/médiums/aigus).
    edges = (0.0, 200.0, 1000.0, 4000.0, float(freqs[-1]) + 1.0)
    total_energy = np.maximum(power.sum(axis=0), 1e-12)
    for low_edge, high_edge in zip(edges, edges[1:], strict=False):
        band_mask = (freqs >= low_edge) & (freqs < high_edge)
        spectral_rows.append(power[band_mask].sum(axis=0)[active] / total_energy[active])
    for stat in (np.mean, np.std):
        values += [float(stat(row)) for row in spectral_rows]

    # --- Cepstral -------------------------------------------------------------
    mfcc = librosa.feature.mfcc(y=y, sr=sample_rate, n_mfcc=_N_MFCC, hop_length=hop)
    delta = librosa.feature.delta(mfcc)
    values += [float(v) for v in mfcc[:, active].mean(axis=1)]
    values += [float(v) for v in mfcc[:, active].std(axis=1)]
    values += [float(v) for v in np.abs(delta[:, active]).mean(axis=1)]

    # --- Temporel -------------------------------------------------------------
    envelope = librosa.feature.rms(y=y, hop_length=hop)[0]
    peak_index = int(envelope.argmax())
    peak = float(envelope[peak_index])
    t10 = _first_crossing(envelope[: peak_index + 1], 0.1 * peak)
    t90 = _first_crossing(envelope[: peak_index + 1], 0.9 * peak)
    attack_time = max(0.0, (t90 - t10) * hop / sample_rate)

    tail = envelope[peak_index:]
    if len(tail) > 3 and peak > 0:
        log_tail = np.log(np.maximum(tail / peak, 1e-5))
        slope = scipy.stats.linregress(np.arange(len(tail)) * hop / sample_rate, log_tail).slope
        decay_slope = float(-slope)  # >0 : extinction ; grand = rapide
    else:
        decay_slope = 0.0

    times = np.arange(len(envelope)) * hop / sample_rate
    temporal_centroid = float((times * envelope).sum() / max(envelope.sum(), 1e-12))
    zcr = librosa.feature.zero_crossing_rate(y, hop_length=hop)[0]
    crest = float(np.max(np.abs(y)) / max(np.sqrt(np.mean(y**2)), 1e-12))
    smooth = np.convolve(envelope, np.ones(5) / 5, mode="same")
    envelope_deviation = float(np.mean(np.abs(envelope - smooth)) / max(envelope.mean(), 1e-12))
    values += [
        attack_time,
        decay_slope,
        temporal_centroid,
        float(zcr.mean()),
        float(zcr.std()),
        crest,
        envelope_deviation,
    ]

    # --- Harmonique -----------------------------------------------------------
    harmonic = librosa.effects.harmonic(y)
    noise = y - harmonic
    hnr = float(10.0 * np.log10(max(np.mean(harmonic**2), 1e-12) / max(np.mean(noise**2), 1e-12)))

    f0 = _fundamental(y, sample_rate)
    spectrum = power.mean(axis=1)
    if f0 > 0:
        amplitudes, deviations = _partials(spectrum, freqs, f0)
        total = amplitudes.sum()
        if total > 0:
            inharmonicity = float((amplitudes * deviations).sum() / total)
            tristimulus1 = float(amplitudes[0] / total)
            tristimulus2 = float(amplitudes[1:4].sum() / total)
            tristimulus3 = float(amplitudes[4:].sum() / total)
            odd = amplitudes[2::2].sum()  # partiels 3, 5, 7…
            even = amplitudes[1::2].sum()  # partiels 2, 4, 6…
            odd_even = float(np.log10((odd + 1e-12) / (even + 1e-12)))
        else:
            inharmonicity = tristimulus1 = tristimulus2 = tristimulus3 = odd_even = 0.0
    else:
        inharmonicity = tristimulus1 = tristimulus2 = tristimulus3 = odd_even = 0.0

    log_spectrum = np.log(np.maximum(spectrum, 1e-12))
    smooth_spec = np.convolve(log_spectrum, np.ones(21) / 21, mode="same")
    spectral_envelope_deviation = float(np.std(log_spectrum - smooth_spec))

    values += [
        hnr,
        inharmonicity,
        spectral_envelope_deviation,
        tristimulus1,
        tristimulus2,
        tristimulus3,
        odd_even,
    ]

    vector = np.asarray(values, dtype=np.float32)
    assert vector.shape == (DESCRIPTOR_DIM,), vector.shape
    return np.nan_to_num(vector, nan=0.0, posinf=0.0, neginf=0.0)


def _first_crossing(envelope: np.ndarray[Any, Any], threshold: float) -> int:
    import numpy as np

    above = np.nonzero(envelope >= threshold)[0]
    return int(above[0]) if len(above) else 0


def _fundamental(y: np.ndarray[Any, Any], sample_rate: int) -> float:
    """f0 par YIN sur la première seconde (rapide ; 0 si non fiable).

    YIN ne fournit pas de décision voisé/non-voisé : la fiabilité est jugée
    sur la stabilité (écart interquartile ≤ 1 demi-ton) — un bruit donne des
    estimations dispersées.
    """
    import librosa
    import numpy as np

    head = y[:sample_rate]
    if len(head) < 2048:
        return 0.0
    f0 = librosa.yin(
        head,
        fmin=float(librosa.note_to_hz("A0")),
        fmax=float(librosa.note_to_hz("C8")),
        sr=sample_rate,
        frame_length=2048,
    )
    valid = f0[np.isfinite(f0)]
    if len(valid) < 3:
        return 0.0
    midis = librosa.hz_to_midi(np.maximum(valid, 1e-6))
    q1, q3 = np.percentile(midis, (25, 75))
    if q3 - q1 > 1.0:
        return 0.0
    return float(np.median(valid))


def _partials(
    spectrum: np.ndarray[Any, Any], freqs: np.ndarray[Any, Any], f0: float
) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """Amplitude et déviation relative |f_mesuré − k·f0| / (k·f0) des partiels."""
    import numpy as np

    amplitudes = np.zeros(_N_HARMONICS)
    deviations = np.zeros(_N_HARMONICS)
    resolution = freqs[1] - freqs[0]
    for k in range(1, _N_HARMONICS + 1):
        target = k * f0
        if target >= freqs[-1]:
            break
        window = max(2, int(0.06 * target / resolution))  # ±6 % autour du partiel
        center = int(round(target / resolution))
        lo, hi = max(0, center - window), min(len(spectrum), center + window + 1)
        if hi <= lo:
            continue
        local = int(np.argmax(spectrum[lo:hi])) + lo
        amplitudes[k - 1] = float(np.sqrt(spectrum[local]))
        deviations[k - 1] = abs(freqs[local] - target) / target
    return amplitudes, deviations
