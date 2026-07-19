/*
 * compile.c — TOML miroir → binaire .orph (SPEC §5.3, format : contracts/README.md).
 *
 * Stratégie : parsing TOML avec contrôles de plage, construction FlatBuffers
 * (flatcc), puis validation sémantique complète du binaire produit
 * (orphc_validate_buffer est l'unique source de vérité des règles).
 *
 * Notes flatcc : les fonctions `_create` générées exigent des réfs non nulles ;
 * les champs optionnels passent par start/add-conditionnel/end. Les objets
 * enfants sont entièrement construits avant l'ouverture des frames parents
 * (réfs collectées en tableaux), jamais pendant qu'un vecteur est ouvert.
 * La construction est déterministe : mêmes données → mêmes octets, ce qui
 * fonde le test round-trip compile(decompile(x)) == x.
 */
#include "names.h"
#include "orphc.h"

#include <inttypes.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "flatcc/flatcc_builder.h"
#include "score_builder.h"
#include "toml.h"

typedef struct ctx {
    char *err;
    size_t errlen;
    int failed;
} ctx;

static void failf(ctx *c, const char *fmt, ...) {
    if (c->failed) {
        return;
    }
    c->failed = 1;
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(c->err, c->errlen, fmt, ap);
    va_end(ap);
}

/* --- Lecture TOML avec contrôles de plage ------------------------------- */

static int64_t req_int(ctx *c, toml_table_t *t, const char *key, int64_t lo, int64_t hi,
                       const char *where) {
    toml_datum_t d = toml_int_in(t, key);
    if (!d.ok) {
        failf(c, "%s : clé entière `%s` manquante ou invalide", where, key);
        return 0;
    }
    if (d.u.i < lo || d.u.i > hi) {
        failf(c, "%s : `%s` = %" PRId64 " hors plage [%" PRId64 ", %" PRId64 "]", where, key, d.u.i,
              lo, hi);
        return 0;
    }
    return d.u.i;
}

static int64_t opt_int(ctx *c, toml_table_t *t, const char *key, int64_t lo, int64_t hi,
                       int64_t dflt, const char *where) {
    if (toml_key_exists(t, key) == 0) {
        return dflt;
    }
    return req_int(c, t, key, lo, hi, where);
}

/* Chaîne optionnelle : retourne une copie malloc ou NULL si absente. */
static char *opt_str(ctx *c, toml_table_t *t, const char *key, const char *where) {
    if (toml_key_exists(t, key) == 0) {
        return NULL;
    }
    toml_datum_t d = toml_string_in(t, key);
    if (!d.ok) {
        failf(c, "%s : `%s` doit être une chaîne", where, key);
        return NULL;
    }
    return d.u.s;
}

static char *req_str(ctx *c, toml_table_t *t, const char *key, const char *where) {
    char *s = opt_str(c, t, key, where);
    if (s == NULL && !c->failed) {
        failf(c, "%s : clé chaîne `%s` manquante", where, key);
    }
    return s;
}

/* Enum nommée : mappe une chaîne TOML via names.c. */
static uint8_t req_enum(ctx *c, toml_table_t *t, const char *key, int (*from_name)(const char *),
                        const char *where) {
    char *s = req_str(c, t, key, where);
    if (s == NULL) {
        return 0;
    }
    int v = from_name(s);
    if (v < 0) {
        failf(c, "%s : valeur `%s` inconnue pour `%s`", where, s, key);
    }
    free(s);
    return v < 0 ? 0 : (uint8_t)v;
}

static uint8_t opt_enum(ctx *c, toml_table_t *t, const char *key, int (*from_name)(const char *),
                        uint8_t dflt, const char *where) {
    if (toml_key_exists(t, key) == 0) {
        return dflt;
    }
    return req_enum(c, t, key, from_name, where);
}

/* --- Construction des sections ------------------------------------------ */

/* Élément i d'un tableau de tables ; NULL + erreur si l'élément n'est pas une
 * table (ex. `note = [1, 2]` au lieu de [[track.note]]). */
static toml_table_t *elem_table(ctx *c, toml_array_t *arr, int i, const char *what) {
    toml_table_t *t = toml_table_at(arr, i);
    if (t == NULL) {
        failf(c, "[[%s]] #%d : une table TOML est attendue (syntaxe [[%s]])", what, i, what);
    }
    return t;
}

/* Réf de chaîne : 0 = champ absent ; un échec du builder est distingué de
 * l'absence (une réf nulle pour une chaîne fournie = erreur franche). */
static flatbuffers_string_ref_t build_opt_str_ref(ctx *c, flatcc_builder_t *b, char *owned) {
    if (owned == NULL) {
        return 0;
    }
    flatbuffers_string_ref_t ref = flatbuffers_string_create_str(b, owned);
    free(owned);
    if (ref == 0) {
        failf(c, "échec du builder FlatBuffers (mémoire insuffisante ?)");
    }
    return ref;
}

static orphee_TempoPoint_vec_ref_t build_tempo_map(ctx *c, flatcc_builder_t *b,
                                                   toml_table_t *root) {
    toml_array_t *arr = toml_array_in(root, "tempo");
    int n = arr ? toml_array_nelem(arr) : 0;
    if (n == 0) {
        failf(c, "[[tempo]] : au moins un point de tempo est requis");
        return 0;
    }
    orphee_TempoPoint_vec_start(b);
    for (int i = 0; i < n && !c->failed; i++) {
        toml_table_t *t = elem_table(c, arr, i, "tempo");
        if (t == NULL) {
            break;
        }
        char where[48];
        snprintf(where, sizeof where, "[[tempo]] #%d", i);
        uint32_t tick = (uint32_t)req_int(c, t, "tick", 0, UINT32_MAX, where);
        int has_mpq = toml_key_exists(t, "micros_per_quarter") != 0;
        int has_bpm = toml_key_exists(t, "bpm") != 0;
        uint32_t mpq = 0;
        if (has_mpq == has_bpm) {
            failf(c, "%s : exactement un de `micros_per_quarter` ou `bpm` est requis", where);
        } else if (has_mpq) {
            mpq = (uint32_t)req_int(c, t, "micros_per_quarter", 1, UINT32_MAX, where);
        } else {
            toml_datum_t d = toml_double_in(t, "bpm");
            if (!d.ok) {
                toml_datum_t di = toml_int_in(t, "bpm");
                if (di.ok) {
                    d.ok = 1;
                    d.u.d = (double)di.u.i;
                }
            }
            if (!d.ok || d.u.d <= 0.0 || d.u.d > 60000000.0) {
                failf(c, "%s : `bpm` invalide", where);
            } else {
                mpq = (uint32_t)(60000000.0 / d.u.d + 0.5);
            }
        }
        orphee_TempoPoint_vec_push_create(b, tick, mpq);
    }
    return orphee_TempoPoint_vec_end(b);
}

static orphee_TimeSigPoint_vec_ref_t build_time_sigs(ctx *c, flatcc_builder_t *b,
                                                     toml_table_t *root) {
    toml_array_t *arr = toml_array_in(root, "time_signature");
    int n = arr ? toml_array_nelem(arr) : 0;
    if (n == 0) {
        return 0;
    }
    orphee_TimeSigPoint_vec_start(b);
    for (int i = 0; i < n && !c->failed; i++) {
        toml_table_t *t = elem_table(c, arr, i, "time_signature");
        if (t == NULL) {
            break;
        }
        char where[48];
        snprintf(where, sizeof where, "[[time_signature]] #%d", i);
        uint32_t tick = (uint32_t)req_int(c, t, "tick", 0, UINT32_MAX, where);
        uint8_t num = (uint8_t)req_int(c, t, "numerator", 1, 255, where);
        uint8_t den = (uint8_t)req_int(c, t, "denominator", 1, 255, where);
        orphee_TimeSigPoint_vec_push_create(b, tick, num, den);
    }
    return orphee_TimeSigPoint_vec_end(b);
}

static orphee_KeyPoint_vec_ref_t build_keys(ctx *c, flatcc_builder_t *b, toml_table_t *root) {
    toml_array_t *arr = toml_array_in(root, "key");
    int n = arr ? toml_array_nelem(arr) : 0;
    if (n == 0) {
        return 0;
    }
    orphee_KeyPoint_vec_start(b);
    for (int i = 0; i < n && !c->failed; i++) {
        toml_table_t *t = elem_table(c, arr, i, "key");
        if (t == NULL) {
            break;
        }
        char where[48];
        snprintf(where, sizeof where, "[[key]] #%d", i);
        uint32_t tick = (uint32_t)req_int(c, t, "tick", 0, UINT32_MAX, where);
        uint8_t tonic = req_enum(c, t, "tonic", orphc_pitch_class_from_name, where);
        uint8_t mode = req_enum(c, t, "mode", orphc_key_mode_from_name, where);
        orphee_KeyPoint_vec_push_create(b, tick, tonic, mode);
    }
    return orphee_KeyPoint_vec_end(b);
}

static orphee_Note_vec_ref_t build_notes(ctx *c, flatcc_builder_t *b, toml_table_t *trk,
                                         int track_index) {
    toml_array_t *arr = toml_array_in(trk, "note");
    int n = arr ? toml_array_nelem(arr) : 0;
    if (n == 0) {
        return 0;
    }
    orphee_Note_vec_start(b);
    for (int i = 0; i < n && !c->failed; i++) {
        toml_table_t *t = elem_table(c, arr, i, "track.note");
        if (t == NULL) {
            break;
        }
        char where[64];
        snprintf(where, sizeof where, "[[track]] #%d [[note]] #%d", track_index, i);
        uint32_t tick = (uint32_t)req_int(c, t, "tick", 0, UINT32_MAX, where);
        uint32_t duration = (uint32_t)req_int(c, t, "duration", 1, UINT32_MAX, where);
        uint8_t pitch = (uint8_t)req_int(c, t, "pitch", 0, 127, where);
        uint8_t velocity = (uint8_t)req_int(c, t, "velocity", 1, 127, where);
        uint8_t channel = (uint8_t)opt_int(c, t, "channel", 0, 15, 0, where);
        uint8_t articulation =
            opt_enum(c, t, "articulation", orphc_articulation_from_name, 0, where);
        uint32_t raw = (uint32_t)opt_int(c, t, "raw_onset_us", 0, UINT32_MAX, 0, where);
        uint8_t confidence = (uint8_t)opt_int(c, t, "confidence", 0, 255, 255, where);
        orphee_Note_vec_push_create(b, tick, duration, pitch, velocity, channel, articulation, raw,
                                    confidence);
    }
    return orphee_Note_vec_end(b);
}

static orphee_ControlPoint_vec_ref_t build_controls(ctx *c, flatcc_builder_t *b, toml_table_t *trk,
                                                    int track_index) {
    toml_array_t *arr = toml_array_in(trk, "control");
    int n = arr ? toml_array_nelem(arr) : 0;
    if (n == 0) {
        return 0;
    }
    orphee_ControlPoint_vec_start(b);
    for (int i = 0; i < n && !c->failed; i++) {
        toml_table_t *t = elem_table(c, arr, i, "track.control");
        if (t == NULL) {
            break;
        }
        char where[64];
        snprintf(where, sizeof where, "[[track]] #%d [[control]] #%d", track_index, i);
        uint32_t tick = (uint32_t)req_int(c, t, "tick", 0, UINT32_MAX, where);
        uint8_t kind = req_enum(c, t, "kind", orphc_control_kind_from_name, where);
        int needs_number = kind == orphee_ControlKind_Cc || kind == orphee_ControlKind_PolyPressure;
        uint8_t number = needs_number ? (uint8_t)req_int(c, t, "number", 0, 127, where)
                                      : (uint8_t)opt_int(c, t, "number", 0, 127, 0, where);
        int64_t vmax = kind == orphee_ControlKind_PitchBend ? 16383 : 127;
        uint16_t value = (uint16_t)req_int(c, t, "value", 0, vmax, where);
        orphee_ControlPoint_vec_push_create(b, tick, kind, number, value);
    }
    return orphee_ControlPoint_vec_end(b);
}

/* Construit une piste complète (enfants d'abord, table ensuite). */
static orphee_Track_ref_t build_track(ctx *c, flatcc_builder_t *b, toml_table_t *trk, int index) {
    char where[48];
    snprintf(where, sizeof where, "[[track]] #%d", index);
    uint16_t id = (uint16_t)req_int(c, trk, "id", 0, UINT16_MAX, where);
    flatbuffers_string_ref_t name = build_opt_str_ref(c, b, opt_str(c, trk, "name", where));
    uint8_t kind = req_enum(c, trk, "kind", orphc_track_kind_from_name, where);

    orphee_InstrumentRef_ref_t iref = 0;
    toml_table_t *inst = toml_table_in(trk, "instrument");
    if (inst != NULL) {
        flatbuffers_string_ref_t iid =
            build_opt_str_ref(c, b, opt_str(c, inst, "id", "[track.instrument]"));
        uint8_t program =
            (uint8_t)opt_int(c, inst, "program", 0, ORPHC_MAX_PROGRAM, 0, "[track.instrument]");
        uint16_t bank =
            (uint16_t)opt_int(c, inst, "bank", 0, ORPHC_MAX_BANK, 0, "[track.instrument]");
        if (!c->failed) {
            orphee_InstrumentRef_start(b);
            if (iid != 0) {
                orphee_InstrumentRef_id_add(b, iid);
            }
            orphee_InstrumentRef_program_add(b, program);
            orphee_InstrumentRef_bank_add(b, bank);
            iref = orphee_InstrumentRef_end(b);
        }
    }

    orphee_Note_vec_ref_t notes = build_notes(c, b, trk, index);
    orphee_ControlPoint_vec_ref_t controls = build_controls(c, b, trk, index);
    if (c->failed) {
        return 0;
    }
    orphee_Track_start(b);
    orphee_Track_id_add(b, id);
    if (name != 0) {
        orphee_Track_name_add(b, name);
    }
    orphee_Track_kind_add(b, kind);
    if (iref != 0) {
        orphee_Track_instrument_binding_add(b, iref);
    }
    if (notes != 0) {
        orphee_Track_notes_add(b, notes);
    }
    if (controls != 0) {
        orphee_Track_controls_add(b, controls);
    }
    return orphee_Track_end(b);
}

static orphee_Track_vec_ref_t build_tracks(ctx *c, flatcc_builder_t *b, toml_table_t *root) {
    toml_array_t *arr = toml_array_in(root, "track");
    int n = arr ? toml_array_nelem(arr) : 0;
    if (n == 0) {
        return 0;
    }
    orphee_Track_ref_t *refs = calloc((size_t)n, sizeof *refs);
    if (refs == NULL) {
        failf(c, "mémoire insuffisante");
        return 0;
    }
    for (int i = 0; i < n && !c->failed; i++) {
        toml_table_t *trk = elem_table(c, arr, i, "track");
        if (trk == NULL) {
            break;
        }
        refs[i] = build_track(c, b, trk, i);
    }
    orphee_Track_vec_ref_t out = 0;
    if (!c->failed) {
        orphee_Track_vec_start(b);
        for (int i = 0; i < n; i++) {
            orphee_Track_vec_push(b, refs[i]);
        }
        out = orphee_Track_vec_end(b);
    }
    free(refs);
    return out;
}

static orphee_ChordEvent_vec_ref_t build_chords(ctx *c, flatcc_builder_t *b, toml_table_t *root) {
    toml_array_t *arr = toml_array_in(root, "chord");
    int n = arr ? toml_array_nelem(arr) : 0;
    if (n == 0) {
        return 0;
    }
    orphee_ChordEvent_vec_start(b);
    for (int i = 0; i < n && !c->failed; i++) {
        toml_table_t *t = elem_table(c, arr, i, "chord");
        if (t == NULL) {
            break;
        }
        char where[48];
        snprintf(where, sizeof where, "[[chord]] #%d", i);
        uint32_t tick = (uint32_t)req_int(c, t, "tick", 0, UINT32_MAX, where);
        uint32_t duration = (uint32_t)req_int(c, t, "duration", 1, UINT32_MAX, where);
        uint8_t quality = req_enum(c, t, "quality", orphc_chord_quality_from_name, where);
        uint8_t root_pc = 0;
        if (quality != orphee_ChordQuality_N) {
            root_pc = req_enum(c, t, "root", orphc_pitch_class_from_name, where);
        } else if (toml_key_exists(t, "root")) {
            failf(c, "%s : `root` interdit pour quality = \"N\"", where);
        }
        uint8_t bass = 255;
        if (toml_key_exists(t, "bass")) {
            bass = req_enum(c, t, "bass", orphc_pitch_class_from_name, where);
        }
        uint8_t confidence = (uint8_t)opt_int(c, t, "confidence", 0, 255, 255, where);
        orphee_ChordEvent_vec_push_create(b, tick, duration, root_pc, quality, bass, confidence);
    }
    return orphee_ChordEvent_vec_end(b);
}

static orphee_Marker_vec_ref_t build_markers(ctx *c, flatcc_builder_t *b, toml_table_t *root) {
    toml_array_t *arr = toml_array_in(root, "marker");
    int n = arr ? toml_array_nelem(arr) : 0;
    if (n == 0) {
        return 0;
    }
    orphee_Marker_ref_t *refs = calloc((size_t)n, sizeof *refs);
    if (refs == NULL) {
        failf(c, "mémoire insuffisante");
        return 0;
    }
    for (int i = 0; i < n && !c->failed; i++) {
        toml_table_t *t = elem_table(c, arr, i, "marker");
        if (t == NULL) {
            break;
        }
        char where[48];
        snprintf(where, sizeof where, "[[marker]] #%d", i);
        uint32_t tick = (uint32_t)req_int(c, t, "tick", 0, UINT32_MAX, where);
        flatbuffers_string_ref_t label = build_opt_str_ref(c, b, opt_str(c, t, "label", where));
        if (!c->failed) {
            orphee_Marker_start(b);
            orphee_Marker_tick_add(b, tick);
            if (label != 0) {
                orphee_Marker_label_add(b, label);
            }
            refs[i] = orphee_Marker_end(b);
        }
    }
    orphee_Marker_vec_ref_t out = 0;
    if (!c->failed) {
        orphee_Marker_vec_start(b);
        for (int i = 0; i < n; i++) {
            orphee_Marker_vec_push(b, refs[i]);
        }
        out = orphee_Marker_vec_end(b);
    }
    free(refs);
    return out;
}

static orphee_Provenance_ref_t build_provenance(ctx *c, flatcc_builder_t *b, toml_table_t *root) {
    toml_table_t *prov = toml_table_in(root, "provenance");
    if (prov == NULL) {
        return 0;
    }
    const char *where = "[provenance]";
    flatbuffers_string_ref_t generator =
        build_opt_str_ref(c, b, opt_str(c, prov, "generator", where));
    flatbuffers_string_ref_t version =
        build_opt_str_ref(c, b, opt_str(c, prov, "generator_version", where));
    flatbuffers_string_ref_t source =
        build_opt_str_ref(c, b, opt_str(c, prov, "source_hash", where));
    uint64_t created =
        (uint64_t)opt_int(c, prov, "created_unix", 0, ORPHC_MAX_CREATED_UNIX, 0, where);

    orphee_ModuleVersion_vec_ref_t modules = 0;
    toml_array_t *arr = toml_array_in(prov, "module");
    int n = arr ? toml_array_nelem(arr) : 0;
    if (n > 0) {
        orphee_ModuleVersion_ref_t *refs = calloc((size_t)n, sizeof *refs);
        if (refs == NULL) {
            failf(c, "mémoire insuffisante");
            return 0;
        }
        for (int i = 0; i < n && !c->failed; i++) {
            toml_table_t *m = elem_table(c, arr, i, "provenance.module");
            if (m == NULL) {
                break;
            }
            flatbuffers_string_ref_t mname =
                build_opt_str_ref(c, b, req_str(c, m, "name", "[[provenance.module]]"));
            flatbuffers_string_ref_t mver =
                build_opt_str_ref(c, b, req_str(c, m, "version", "[[provenance.module]]"));
            if (!c->failed) {
                orphee_ModuleVersion_start(b);
                orphee_ModuleVersion_name_add(b, mname);
                orphee_ModuleVersion_version_add(b, mver);
                refs[i] = orphee_ModuleVersion_end(b);
            }
        }
        if (!c->failed) {
            orphee_ModuleVersion_vec_start(b);
            for (int i = 0; i < n; i++) {
                orphee_ModuleVersion_vec_push(b, refs[i]);
            }
            modules = orphee_ModuleVersion_vec_end(b);
        }
        free(refs);
    }
    if (c->failed) {
        return 0;
    }
    orphee_Provenance_start(b);
    if (generator != 0) {
        orphee_Provenance_generator_add(b, generator);
    }
    if (version != 0) {
        orphee_Provenance_generator_version_add(b, version);
    }
    if (source != 0) {
        orphee_Provenance_source_hash_add(b, source);
    }
    orphee_Provenance_created_unix_add(b, created);
    if (modules != 0) {
        orphee_Provenance_modules_add(b, modules);
    }
    return orphee_Provenance_end(b);
}

/* --- Point d'entrée ------------------------------------------------------ */

int orphc_compile(const char *toml_path, const char *orph_path, char *err, size_t errlen) {
    ctx c = {.err = err, .errlen = errlen, .failed = 0};
    err[0] = '\0';

    FILE *fp = fopen(toml_path, "r");
    if (fp == NULL) {
        snprintf(err, errlen, "impossible d'ouvrir %s", toml_path);
        return -1;
    }
    char toml_err[200];
    toml_table_t *root = toml_parse_file(fp, toml_err, sizeof toml_err);
    fclose(fp);
    if (root == NULL) {
        snprintf(err, errlen, "TOML invalide (%s) : %s", toml_path, toml_err);
        return -1;
    }

    toml_table_t *score = toml_table_in(root, "score");
    if (score == NULL) {
        toml_free(root);
        snprintf(err, errlen, "table [score] manquante");
        return -1;
    }

    flatcc_builder_t builder;
    flatcc_builder_init(&builder);
    /* Tout est construit dans le contexte du buffer : l'alignement des champs
     * (u64 de Provenance notamment) n'est correct que dans ce cadre. */
    flatcc_builder_start_buffer(&builder, orphee_Score_file_identifier, 0, 0);

    uint16_t format_version = (uint16_t)req_int(&c, score, "format_version", ORPHC_FORMAT_VERSION,
                                                ORPHC_FORMAT_VERSION, "[score]");
    uint16_t ppq = (uint16_t)req_int(&c, score, "ppq", ORPHC_PPQ, ORPHC_PPQ, "[score]");
    flatbuffers_string_ref_t title =
        build_opt_str_ref(&c, &builder, opt_str(&c, score, "title", "[score]"));

    orphee_TempoPoint_vec_ref_t tempo_map = build_tempo_map(&c, &builder, root);
    orphee_TimeSigPoint_vec_ref_t time_sigs = build_time_sigs(&c, &builder, root);
    orphee_KeyPoint_vec_ref_t keys = build_keys(&c, &builder, root);
    orphee_Track_vec_ref_t tracks = build_tracks(&c, &builder, root);
    orphee_ChordEvent_vec_ref_t chords = build_chords(&c, &builder, root);
    orphee_Marker_vec_ref_t markers = build_markers(&c, &builder, root);
    orphee_Provenance_ref_t provenance = build_provenance(&c, &builder, root);

    toml_free(root);

    int rc = -1;
    if (!c.failed) {
        orphee_Score_start(&builder);
        orphee_Score_format_version_add(&builder, format_version);
        orphee_Score_ppq_add(&builder, ppq);
        if (title != 0) {
            orphee_Score_title_add(&builder, title);
        }
        if (tempo_map != 0) {
            orphee_Score_tempo_map_add(&builder, tempo_map);
        }
        if (time_sigs != 0) {
            orphee_Score_time_sig_map_add(&builder, time_sigs);
        }
        if (keys != 0) {
            orphee_Score_key_map_add(&builder, keys);
        }
        if (tracks != 0) {
            orphee_Score_tracks_add(&builder, tracks);
        }
        if (chords != 0) {
            orphee_Score_chords_add(&builder, chords);
        }
        if (markers != 0) {
            orphee_Score_markers_add(&builder, markers);
        }
        if (provenance != 0) {
            orphee_Score_provenance_add(&builder, provenance);
        }
        flatcc_builder_end_buffer(&builder, orphee_Score_end(&builder));

        size_t size = 0;
        void *buf = flatcc_builder_finalize_buffer(&builder, &size);
        if (buf == NULL) {
            snprintf(err, errlen, "échec de finalisation FlatBuffers");
        } else if (orphc_validate_buffer(buf, size, err, errlen) == 0 &&
                   orphc_write_file(orph_path, buf, size, err, errlen) == 0) {
            rc = 0;
        }
        free(buf);
    }
    flatcc_builder_clear(&builder);
    return rc;
}
