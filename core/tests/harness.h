/*
 * Harnais de test C maison (SPEC §9.1 : pas de framework lourd).
 * Usage : déclarer des fonctions `static void test_xxx(void)` utilisant les
 * macros CHECK*, les enregistrer avec RUN_TEST dans main, retourner
 * harness_exit_code().
 */
#ifndef ORPHEE_TEST_HARNESS_H
#define ORPHEE_TEST_HARNESS_H

#include <stdio.h>
#include <string.h>

static int harness_failures = 0;
static int harness_checks = 0;
static const char *harness_current = "?";

#define CHECK(cond)                                                                                \
    do {                                                                                           \
        harness_checks++;                                                                          \
        if (!(cond)) {                                                                             \
            harness_failures++;                                                                    \
            fprintf(stderr, "FAIL %s:%d [%s] %s\n", __FILE__, __LINE__, harness_current, #cond);   \
        }                                                                                          \
    } while (0)

#define CHECK_EQ_INT(a, b)                                                                         \
    do {                                                                                           \
        harness_checks++;                                                                          \
        long long va = (long long)(a);                                                             \
        long long vb = (long long)(b);                                                             \
        if (va != vb) {                                                                            \
            harness_failures++;                                                                    \
            fprintf(stderr, "FAIL %s:%d [%s] %s == %s (%lld != %lld)\n", __FILE__, __LINE__,       \
                    harness_current, #a, #b, va, vb);                                              \
        }                                                                                          \
    } while (0)

#define CHECK_EQ_STR(a, b)                                                                         \
    do {                                                                                           \
        harness_checks++;                                                                          \
        const char *va = (a);                                                                      \
        const char *vb = (b);                                                                      \
        if (va == NULL || vb == NULL || strcmp(va, vb) != 0) {                                     \
            harness_failures++;                                                                    \
            fprintf(stderr, "FAIL %s:%d [%s] %s == %s (\"%s\" != \"%s\")\n", __FILE__, __LINE__,   \
                    harness_current, #a, #b, va ? va : "(null)", vb ? vb : "(null)");              \
        }                                                                                          \
    } while (0)

#define RUN_TEST(fn)                                                                               \
    do {                                                                                           \
        harness_current = #fn;                                                                     \
        fn();                                                                                      \
    } while (0)

static inline int harness_exit_code(const char *suite) {
    if (harness_failures == 0) {
        printf("%s : OK (%d assertions)\n", suite, harness_checks);
        return 0;
    }
    fprintf(stderr, "%s : %d échec(s) / %d assertions\n", suite, harness_failures, harness_checks);
    return 1;
}

#endif /* ORPHEE_TEST_HARNESS_H */
