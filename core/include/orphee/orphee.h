/**
 * orphee-core — noyau audio universel (SPEC §6).
 *
 * Règles de portabilité (SPEC §6.1) : C11 strict, aucune allocation dynamique
 * dans le chemin audio (l'hôte fournit une arena), libc restreinte à
 * <stdint.h>, <stddef.h>, <string.h>, <math.h>, aucun I/O, blocs de taille
 * fixe, limites fixées à la compilation, chemins float32 et q31 sous macro.
 */
#ifndef ORPHEE_ORPHEE_H
#define ORPHEE_ORPHEE_H

#include <stdint.h>

#define ORPHEE_VERSION_MAJOR 0
#define ORPHEE_VERSION_MINOR 1
#define ORPHEE_VERSION_PATCH 0

/* --- Limites de compilation (SPEC §6.1.5), surchargées par l'hôte --- */

#ifndef ORPHEE_BLOCK_SIZE
#define ORPHEE_BLOCK_SIZE 128
#endif
#if ORPHEE_BLOCK_SIZE != 64 && ORPHEE_BLOCK_SIZE != 128
#error "ORPHEE_BLOCK_SIZE doit valoir 64 ou 128 (SPEC §6.1.4)"
#endif

#ifndef ORPHEE_MAX_VOICES
#define ORPHEE_MAX_VOICES 64
#endif

#ifndef ORPHEE_MAX_TRACKS
#define ORPHEE_MAX_TRACKS 32
#endif

/* --- Chemin numérique : float32 (défaut) ou q31 (ORPHEE_FIXED_POINT) --- */

#ifdef ORPHEE_FIXED_POINT
typedef int32_t orphee_sample_t; /**< Échantillon Q1.31. */
#else
typedef float orphee_sample_t; /**< Échantillon float32. */
#endif

/** Constantes du format de partition `.orph` (SPEC §5.1). */
#define ORPHEE_SCORE_PPQ            960u
#define ORPHEE_SCORE_FORMAT_VERSION 1u

/**
 * Version du noyau, chaîne statique "MAJOR.MINOR.PATCH".
 * @realtime safe
 */
const char *orphee_version(void);

#include "orphee/arena.h" /* IWYU pragma: export */

#endif /* ORPHEE_ORPHEE_H */
