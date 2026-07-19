#include "names.h"

#include <stddef.h>
#include <string.h>

#include "score_reader.h"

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

/* Les valeurs viennent des constantes générées depuis les schémas : l'ajout
 * d'une valeur d'enum sans mise à jour de ces tables reste visible ici. */

static const name_entry track_kinds[] = {
    {"pitched", orphee_TrackKind_Pitched},
    {"percussion", orphee_TrackKind_Percussion},
    {"chord", orphee_TrackKind_Chord},
    {"automation", orphee_TrackKind_Automation},
};
DEFINE_MAP(orphc_track_kind, track_kinds)

static const name_entry chord_qualities[] = {
    {"N", orphee_ChordQuality_N},           {"maj", orphee_ChordQuality_Maj},
    {"min", orphee_ChordQuality_Min},       {"dim", orphee_ChordQuality_Dim},
    {"aug", orphee_ChordQuality_Aug},       {"sus2", orphee_ChordQuality_Sus2},
    {"sus4", orphee_ChordQuality_Sus4},     {"7", orphee_ChordQuality_Dom7},
    {"maj7", orphee_ChordQuality_Maj7},     {"min7", orphee_ChordQuality_Min7},
    {"min7b5", orphee_ChordQuality_Min7b5}, {"6", orphee_ChordQuality_Maj6},
    {"min6", orphee_ChordQuality_Min6},     {"add9", orphee_ChordQuality_Add9},
};
DEFINE_MAP(orphc_chord_quality, chord_qualities)

static const name_entry articulations[] = {
    {"none", orphee_Articulation_None},          {"staccato", orphee_Articulation_Staccato},
    {"legato", orphee_Articulation_Legato},      {"accent", orphee_Articulation_Accent},
    {"tenuto", orphee_Articulation_Tenuto},      {"marcato", orphee_Articulation_Marcato},
    {"palm_mute", orphee_Articulation_PalmMute}, {"ghost", orphee_Articulation_Ghost},
};
DEFINE_MAP(orphc_articulation, articulations)

static const name_entry control_kinds[] = {
    {"cc", orphee_ControlKind_Cc},
    {"pitch_bend", orphee_ControlKind_PitchBend},
    {"channel_pressure", orphee_ControlKind_ChannelPressure},
    {"poly_pressure", orphee_ControlKind_PolyPressure},
};
DEFINE_MAP(orphc_control_kind, control_kinds)

static const name_entry key_modes[] = {
    {"major", orphee_KeyMode_Major},
    {"minor", orphee_KeyMode_Minor},
};
DEFINE_MAP(orphc_key_mode, key_modes)

/* Entrées : dièses et bémols acceptés. Sorties canoniques : dièses. */
static const name_entry pitch_classes[] = {
    {"C", 0},  {"C#", 1}, {"Db", 1},  {"D", 2},   {"D#", 3}, {"Eb", 3},
    {"E", 4},  {"F", 5},  {"F#", 6},  {"Gb", 6},  {"G", 7},  {"G#", 8},
    {"Ab", 8}, {"A", 9},  {"A#", 10}, {"Bb", 10}, {"B", 11},
};
DEFINE_MAP(orphc_pitch_class, pitch_classes)
