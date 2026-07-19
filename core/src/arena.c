#include "orphee/arena.h"

#include <string.h>

static int is_pow2(size_t x) {
    return x != 0 && (x & (x - 1)) == 0;
}

int orphee_arena_init(orphee_arena *arena, void *base, size_t cap) {
    if (base == NULL && cap != 0) {
        return -1;
    }
    arena->base = (uint8_t *)base;
    arena->cap = cap;
    arena->used = 0;
    arena->peak = 0;
    return 0;
}

void *orphee_arena_alloc(orphee_arena *arena, size_t size, size_t align) {
    if (!is_pow2(align) || size == 0) {
        return NULL;
    }
    uintptr_t cur = (uintptr_t)arena->base + arena->used;
    uintptr_t aligned = (cur + (align - 1)) & ~(uintptr_t)(align - 1);
    size_t pad = (size_t)(aligned - cur);

    /* Garde contre tout débordement d'arithmétique de taille. */
    if (pad > arena->cap - arena->used || size > arena->cap - arena->used - pad) {
        return NULL;
    }
    arena->used += pad + size;
    if (arena->used > arena->peak) {
        arena->peak = arena->used;
    }
    return (void *)aligned;
}

void *orphee_arena_calloc(orphee_arena *arena, size_t size, size_t align) {
    void *ptr = orphee_arena_alloc(arena, size, align);
    if (ptr != NULL) {
        memset(ptr, 0, size);
    }
    return ptr;
}

void orphee_arena_reset(orphee_arena *arena) {
    arena->used = 0;
}

size_t orphee_arena_remaining(const orphee_arena *arena) {
    return arena->cap - arena->used;
}
