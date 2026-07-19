/*
 * orph-compile — CLI du format `.orph` (SPEC §5.3).
 *
 *   orph-compile score.toml -o score.orph        compilation TOML → binaire
 *   orph-compile --decompile score.orph -o score.toml
 *   orph-compile --validate score.orph
 *   orph-compile --to-midi score.orph -o score.mid
 *   orph-compile --profile mcu score.orph -o pruned.orph   (rapport JSON sur stdout)
 *   orph-compile --version
 */
#include "orphc.h"

#include <stdio.h>
#include <string.h>

#define ORPHC_VERSION "0.1.0"

static void usage(FILE *out) {
    fputs("usage :\n"
          "  orph-compile <score.toml> -o <score.orph>\n"
          "  orph-compile --decompile <score.orph> -o <score.toml>\n"
          "  orph-compile --validate <score.orph>\n"
          "  orph-compile --to-midi <score.orph> -o <score.mid>\n"
          "  orph-compile --profile mcu <score.orph> -o <out.orph>\n"
          "  orph-compile --version\n",
          out);
}

typedef enum mode { MODE_COMPILE, MODE_DECOMPILE, MODE_VALIDATE, MODE_MIDI, MODE_PROFILE } mode;

int main(int argc, char **argv) {
    mode m = MODE_COMPILE;
    const char *input = NULL;
    const char *output = NULL;
    int i = 1;

    if (argc >= 2 && strcmp(argv[1], "--version") == 0) {
        printf("orph-compile %s\n", ORPHC_VERSION);
        return 0;
    }
    if (argc >= 2 && (strcmp(argv[1], "--help") == 0 || strcmp(argv[1], "-h") == 0)) {
        usage(stdout);
        return 0;
    }

    if (i < argc && strcmp(argv[i], "--decompile") == 0) {
        m = MODE_DECOMPILE;
        i++;
    } else if (i < argc && strcmp(argv[i], "--validate") == 0) {
        m = MODE_VALIDATE;
        i++;
    } else if (i < argc && strcmp(argv[i], "--to-midi") == 0) {
        m = MODE_MIDI;
        i++;
    } else if (i < argc && strcmp(argv[i], "--profile") == 0) {
        if (i + 1 >= argc || strcmp(argv[i + 1], "mcu") != 0) {
            fputs("erreur : seul `--profile mcu` est supporté\n", stderr);
            return 2;
        }
        m = MODE_PROFILE;
        i += 2;
    }

    for (; i < argc; i++) {
        if (strcmp(argv[i], "-o") == 0) {
            if (i + 1 >= argc) {
                fputs("erreur : -o attend un chemin\n", stderr);
                return 2;
            }
            output = argv[++i];
        } else if (input == NULL) {
            input = argv[i];
        } else {
            fprintf(stderr, "erreur : argument inattendu `%s`\n", argv[i]);
            usage(stderr);
            return 2;
        }
    }

    if (input == NULL || (m != MODE_VALIDATE && output == NULL)) {
        usage(stderr);
        return 2;
    }

    char err[512];
    int rc = -1;
    switch (m) {
    case MODE_COMPILE:
        rc = orphc_compile(input, output, err, sizeof err);
        break;
    case MODE_DECOMPILE:
        rc = orphc_decompile(input, output, err, sizeof err);
        break;
    case MODE_VALIDATE:
        rc = orphc_validate_file(input, err, sizeof err);
        if (rc == 0) {
            printf("%s : valide\n", input);
        }
        break;
    case MODE_MIDI:
        rc = orphc_export_midi(input, output, err, sizeof err);
        break;
    case MODE_PROFILE:
        rc = orphc_profile_mcu(input, output, stdout, err, sizeof err);
        break;
    }

    if (rc != 0) {
        fprintf(stderr, "erreur : %s\n", err);
        return 1;
    }
    return 0;
}
