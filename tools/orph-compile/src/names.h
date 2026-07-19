/*
 * Correspondances chaîne ↔ enum du format miroir TOML (contracts/README.md).
 * Les *_to_name retournent NULL pour une valeur inconnue ; les *_from_name
 * retournent -1 pour une chaîne inconnue.
 */
#ifndef ORPHC_NAMES_H
#define ORPHC_NAMES_H

#include <stdint.h>

int orphc_track_kind_from_name(const char *name);
const char *orphc_track_kind_to_name(uint8_t value);

int orphc_chord_quality_from_name(const char *name);
const char *orphc_chord_quality_to_name(uint8_t value);

int orphc_articulation_from_name(const char *name);
const char *orphc_articulation_to_name(uint8_t value);

int orphc_control_kind_from_name(const char *name);
const char *orphc_control_kind_to_name(uint8_t value);

int orphc_key_mode_from_name(const char *name);
const char *orphc_key_mode_to_name(uint8_t value);

/* "C", "C#", "Db"… → 0-11 ; sortie canonique en dièses ("C#"). */
int orphc_pitch_class_from_name(const char *name);
const char *orphc_pitch_class_to_name(uint8_t value);

#endif /* ORPHC_NAMES_H */
