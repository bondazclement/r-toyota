#include "names.h"

#include <stddef.h>
#include <string.h>

typedef struct name_entry {
    const char *name;
    int value;
} name_entry;

static int from_name(const name_entry *table, size_t n, const char *name) {
    if (name == NULL) {
        return -1;
    }
    for (size_t i = 0; i < n; i++) {
        if (strcmp(table[i].name, name) == 0) {
            return table[i].value;
        }
    }
    return -1;
}

static const char *to_name(const name_entry *table, size_t n, uint8_t value) {
    for (size_t i = 0; i < n; i++) {
        if (table[i].value == (int)value) {
            return table[i].name;
        }
    }
    return NULL;
}

#define DEFINE_MAP(fn, table)                                                                      \
    int fn##_from_name(const char *name) {                                                         \
        return from_name(table, sizeof(table) / sizeof(table[0]), name);                           \
    }                                                                                              \
    const char *fn##_to_name(uint8_t value) {                                                      \
        return to_name(table, sizeof(table) / sizeof(table[0]), value);                            \
    }

static const name_entry track_kinds[] = {
    {"pitched", 0},
    {"percussion", 1},
    {"chord", 2},
    {"automation", 3},
};
DEFINE_MAP(orphc_track_kind, track_kinds)

static const name_entry chord_qualities[] = {
    {"N", 0},    {"maj", 1},  {"min", 2},    {"dim", 3}, {"aug", 4},  {"sus2", 5},  {"sus4", 6},
    {"7", 7},    {"maj7", 8}, {"min7", 9},   {"min7b5", 10},          {"6", 11},    {"min6", 12},
    {"add9", 13},
};
DEFINE_MAP(orphc_chord_quality, chord_qualities)

static const name_entry articulations[] = {
    {"none", 0},   {"staccato", 1}, {"legato", 2},    {"accent", 3},
    {"tenuto", 4}, {"marcato", 5},  {"palm_mute", 6}, {"ghost", 7},
};
DEFINE_MAP(orphc_articulation, articulations)

static const name_entry control_kinds[] = {
    {"cc", 0},
    {"pitch_bend", 1},
    {"channel_pressure", 2},
    {"poly_pressure", 3},
};
DEFINE_MAP(orphc_control_kind, control_kinds)

static const name_entry key_modes[] = {
    {"major", 0},
    {"minor", 1},
};
DEFINE_MAP(orphc_key_mode, key_modes)

/* Entrées : dièses et bémols acceptés. Sorties canoniques : dièses. */
static const name_entry pitch_classes[] = {
    {"C", 0},  {"C#", 1}, {"Db", 1}, {"D", 2},  {"D#", 3}, {"Eb", 3}, {"E", 4},
    {"F", 5},  {"F#", 6}, {"Gb", 6}, {"G", 7},  {"G#", 8}, {"Ab", 8}, {"A", 9},
    {"A#", 10}, {"Bb", 10}, {"B", 11},
};
DEFINE_MAP(orphc_pitch_class, pitch_classes)
