/*
 * orphc — bibliothèque de orph-compile (SPEC §5.3).
 * Toutes les fonctions retournent 0 en succès, -1 en échec avec un message
 * dans `err` (tronqué à errlen, toujours nul-terminé).
 */
#ifndef ORPHC_H
#define ORPHC_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

/* Invariants du format partagés entre compilation (compile.c) et validation
 * (validate.c) — une seule définition pour éviter toute divergence. */
#define ORPHC_FORMAT_VERSION 1
#define ORPHC_PPQ            960
#define ORPHC_MAX_BANK       16383
#define ORPHC_MAX_PROGRAM    127
/* Borne commune aux lecteurs : JS ne représente exactement que <= 2^53-1. */
#define ORPHC_MAX_CREATED_UNIX ((int64_t)9007199254740991LL)

/* compile.c — TOML miroir → binaire .orph (validé avant écriture). */
int orphc_compile(const char *toml_path, const char *orph_path, char *err, size_t errlen);

/* decompile.c — binaire .orph (validé) → TOML miroir canonique. */
int orphc_decompile(const char *orph_path, const char *toml_path, char *err, size_t errlen);

/* validate.c — vérification flatcc + règles sémantiques SPEC §5. */
int orphc_validate_file(const char *orph_path, char *err, size_t errlen);
int orphc_validate_buffer(const void *buf, size_t size, char *err, size_t errlen);

/* midi.c — export SMF type 1, PPQ 960. */
int orphc_export_midi(const char *orph_path, const char *midi_path, char *err, size_t errlen);

/* profile.c — élagage pour cible MCU + rapport d'empreinte JSON sur `report`. */
int orphc_profile_mcu(const char *orph_path, const char *out_path, FILE *report, char *err,
                      size_t errlen);

/* util.c */
int orphc_read_file(const char *path, void **out_buf, size_t *out_size, char *err, size_t errlen);
int orphc_write_file(const char *path, const void *buf, size_t size, char *err, size_t errlen);

#endif /* ORPHC_H */
