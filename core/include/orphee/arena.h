/**
 * Arena — allocateur linéaire fourni par l'hôte (SPEC §6.1.1).
 *
 * Le noyau ne fait jamais de malloc/free : l'hôte remet un bloc mémoire à
 * l'initialisation et le noyau y taille ses structures. Les allocations ont
 * lieu en phase d'initialisation ; le chemin audio n'alloue pas.
 */
#ifndef ORPHEE_ARENA_H
#define ORPHEE_ARENA_H

#include <stddef.h>
#include <stdint.h>

/** Alignement par défaut des allocations (suffisant pour tout type C11 courant). */
#define ORPHEE_ARENA_ALIGN 8u

typedef struct orphee_arena {
    uint8_t *base; /**< Bloc fourni par l'hôte. */
    size_t cap;    /**< Capacité totale en octets. */
    size_t used;   /**< Octets consommés (alignement inclus). */
    size_t peak;   /**< Pic de consommation depuis l'init (pour les rapports RAM). */
} orphee_arena;

/**
 * Initialise l'arena sur un bloc fourni par l'hôte.
 * `base` peut être non aligné : la première allocation réalignera.
 * Retourne 0, ou -1 si `base` est NULL avec `cap` non nul.
 * @realtime unsafe — init uniquement.
 */
int orphee_arena_init(orphee_arena *arena, void *base, size_t cap);

/**
 * Alloue `size` octets alignés sur `align` (puissance de deux, ≥ 1).
 * Retourne NULL si l'espace manque ou si `align` est invalide.
 * La mémoire n'est PAS mise à zéro (utiliser orphee_arena_calloc).
 * O(1), sans appel système.
 * @realtime safe
 */
void *orphee_arena_alloc(orphee_arena *arena, size_t size, size_t align);

/**
 * Comme orphee_arena_alloc, mémoire mise à zéro.
 * @realtime safe
 */
void *orphee_arena_calloc(orphee_arena *arena, size_t size, size_t align);

/**
 * Réinitialise l'arena (les pointeurs précédemment rendus deviennent invalides).
 * `peak` est conservé.
 * @realtime unsafe — réservé aux phases de reconfiguration.
 */
void orphee_arena_reset(orphee_arena *arena);

/**
 * Octets encore disponibles (avant alignement).
 * @realtime safe
 */
size_t orphee_arena_remaining(const orphee_arena *arena);

#endif /* ORPHEE_ARENA_H */
