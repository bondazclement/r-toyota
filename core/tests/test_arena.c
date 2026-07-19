#include "harness.h"
#include "orphee/orphee.h"

#include <stdint.h>

static void test_init_and_alloc(void) {
    _Alignas(16) uint8_t mem[256];
    orphee_arena arena;
    CHECK_EQ_INT(orphee_arena_init(&arena, mem, sizeof mem), 0);
    CHECK_EQ_INT(orphee_arena_remaining(&arena), 256);

    void *a = orphee_arena_alloc(&arena, 10, 1);
    CHECK(a == mem);
    void *b = orphee_arena_alloc(&arena, 4, 8);
    CHECK(b == mem + 16); /* 10 arrondi à 16 */
    CHECK_EQ_INT(arena.used, 20);
    CHECK_EQ_INT(arena.peak, 20);
}

static void test_alignment(void) {
    _Alignas(64) uint8_t mem[512];
    orphee_arena arena;
    orphee_arena_init(&arena, mem, sizeof mem);
    orphee_arena_alloc(&arena, 1, 1);
    for (size_t align = 1; align <= 64; align *= 2) {
        void *p = orphee_arena_alloc(&arena, 3, align);
        CHECK(p != NULL);
        CHECK_EQ_INT((uintptr_t)p % align, 0);
    }
}

static void test_exhaustion(void) {
    _Alignas(8) uint8_t mem[32];
    orphee_arena arena;
    orphee_arena_init(&arena, mem, sizeof mem);
    CHECK(orphee_arena_alloc(&arena, 32, 1) != NULL);
    CHECK(orphee_arena_alloc(&arena, 1, 1) == NULL); /* pleine */
    CHECK_EQ_INT(arena.used, 32);

    orphee_arena_reset(&arena);
    CHECK_EQ_INT(orphee_arena_remaining(&arena), 32);
    CHECK_EQ_INT(arena.peak, 32); /* le pic survit au reset */
    /* Une demande plus grande que la capacité échoue sans déborder. */
    CHECK(orphee_arena_alloc(&arena, 1u << 20, 8) == NULL);
}

static void test_invalid_args(void) {
    _Alignas(8) uint8_t mem[64];
    orphee_arena arena;
    CHECK_EQ_INT(orphee_arena_init(&arena, NULL, 16), -1);
    CHECK_EQ_INT(orphee_arena_init(&arena, NULL, 0), 0); /* arena vide légale */
    CHECK(orphee_arena_alloc(&arena, 1, 1) == NULL);

    orphee_arena_init(&arena, mem, sizeof mem);
    CHECK(orphee_arena_alloc(&arena, 0, 8) == NULL);  /* taille nulle */
    CHECK(orphee_arena_alloc(&arena, 8, 3) == NULL);  /* alignement non puissance de 2 */
    CHECK(orphee_arena_alloc(&arena, 8, 0) == NULL);
}

static void test_calloc_zeroes(void) {
    _Alignas(8) uint8_t mem[64];
    for (size_t i = 0; i < sizeof mem; i++) {
        mem[i] = 0xAB;
    }
    orphee_arena arena;
    orphee_arena_init(&arena, mem, sizeof mem);
    uint8_t *p = (uint8_t *)orphee_arena_calloc(&arena, 32, 8);
    CHECK(p != NULL);
    int all_zero = 1;
    for (size_t i = 0; i < 32; i++) {
        all_zero &= p[i] == 0;
    }
    CHECK(all_zero);
}

static void test_version(void) {
    CHECK_EQ_STR(orphee_version(), "0.1.0");
}

int main(void) {
    RUN_TEST(test_init_and_alloc);
    RUN_TEST(test_alignment);
    RUN_TEST(test_exhaustion);
    RUN_TEST(test_invalid_args);
    RUN_TEST(test_calloc_zeroes);
    RUN_TEST(test_version);
    return harness_exit_code("core/test_arena");
}
