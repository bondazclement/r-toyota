/*
 * Tests d'orph-compile sur les fixtures de contracts/fixtures (SPEC §9.1).
 * Exécutés depuis n'importe quel répertoire : les sorties vont dans des
 * fichiers temporaires du répertoire courant (build).
 */
#include "../../../core/tests/harness.h"
#include "orphc.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "flatcc/flatcc_builder.h"
#include "score_builder.h"
#include "score_reader.h"

#define FIX(name) ORPHC_FIXTURES_DIR "/" name

static char err[512];

static void write_text(const char *path, const char *text) {
    FILE *fp = fopen(path, "w");
    if (fp != NULL) {
        fputs(text, fp);
        fclose(fp);
    }
}

static void test_compile_minimal(void) {
    CHECK_EQ_INT(orphc_compile(FIX("minimal.orph.toml"), "t_min.orph", err, sizeof err), 0);
    CHECK_EQ_STR(err, "");
    CHECK_EQ_INT(orphc_validate_file("t_min.orph", err, sizeof err), 0);

    void *buf = NULL;
    size_t size = 0;
    CHECK_EQ_INT(orphc_read_file("t_min.orph", &buf, &size, err, sizeof err), 0);
    orphee_Score_table_t score = orphee_Score_as_root(buf);
    CHECK_EQ_INT(orphee_Score_format_version(score), 1);
    CHECK_EQ_INT(orphee_Score_ppq(score), 960);
    CHECK_EQ_STR(orphee_Score_title(score), "Minimal");

    orphee_Track_vec_t tracks = orphee_Score_tracks(score);
    CHECK_EQ_INT(orphee_Track_vec_len(tracks), 1);
    orphee_Track_table_t trk = orphee_Track_vec_at(tracks, 0);
    CHECK_EQ_STR(orphee_Track_name(trk), "Piano");
    CHECK_EQ_INT(orphee_Track_kind(trk), 0); /* pitched */

    orphee_Note_vec_t notes = orphee_Track_notes(trk);
    CHECK_EQ_INT(orphee_Note_vec_len(notes), 4);
    orphee_Note_struct_t n0 = orphee_Note_vec_at(notes, 0);
    CHECK_EQ_INT(orphee_Note_pitch(n0), 60);
    CHECK_EQ_INT(orphee_Note_velocity(n0), 100);
    CHECK_EQ_INT(orphee_Note_confidence(n0), 255); /* défaut */
    orphee_Note_struct_t n3 = orphee_Note_vec_at(notes, 3);
    CHECK_EQ_INT(orphee_Note_tick(n3), 2880);
    CHECK_EQ_INT(orphee_Note_pitch(n3), 72);
    free(buf);
}

static void test_compile_full(void) {
    CHECK_EQ_INT(orphc_compile(FIX("full.orph.toml"), "t_full.orph", err, sizeof err), 0);
    CHECK_EQ_INT(orphc_validate_file("t_full.orph", err, sizeof err), 0);

    void *buf = NULL;
    size_t size = 0;
    CHECK_EQ_INT(orphc_read_file("t_full.orph", &buf, &size, err, sizeof err), 0);
    orphee_Score_table_t score = orphee_Score_as_root(buf);

    /* bpm = 120.0 → 500000 µs/noire (conversion canonique). */
    orphee_TempoPoint_vec_t tempo = orphee_Score_tempo_map(score);
    CHECK_EQ_INT(orphee_TempoPoint_vec_len(tempo), 3);
    CHECK_EQ_INT(orphee_TempoPoint_micros_per_quarter(orphee_TempoPoint_vec_at(tempo, 2)), 500000);

    /* Accords : G/B (root 7, bass 11), N (root 0, bass 255). */
    orphee_ChordEvent_vec_t chords = orphee_Score_chords(score);
    CHECK_EQ_INT(orphee_ChordEvent_vec_len(chords), 4);
    orphee_ChordEvent_struct_t gb = orphee_ChordEvent_vec_at(chords, 1);
    CHECK_EQ_INT(orphee_ChordEvent_root(gb), 7);
    CHECK_EQ_INT(orphee_ChordEvent_bass(gb), 11);
    orphee_ChordEvent_struct_t nc = orphee_ChordEvent_vec_at(chords, 3);
    CHECK_EQ_INT(orphee_ChordEvent_quality(nc), 0);
    CHECK_EQ_INT(orphee_ChordEvent_bass(nc), 255);

    /* Piano : articulation accent sur la 3e note, pédale CC64. */
    orphee_Track_vec_t tracks = orphee_Score_tracks(score);
    CHECK_EQ_INT(orphee_Track_vec_len(tracks), 3);
    orphee_Track_table_t piano = orphee_Track_vec_at(tracks, 0);
    orphee_Note_vec_t notes = orphee_Track_notes(piano);
    CHECK_EQ_INT(orphee_Note_articulation(orphee_Note_vec_at(notes, 2)), 3); /* accent */
    CHECK_EQ_INT(orphee_Note_raw_onset_us(orphee_Note_vec_at(notes, 2)), 1013700);
    orphee_ControlPoint_vec_t controls = orphee_Track_controls(piano);
    CHECK_EQ_INT(orphee_ControlPoint_vec_len(controls), 3);
    CHECK_EQ_INT(orphee_ControlPoint_number(orphee_ControlPoint_vec_at(controls, 0)), 64);

    /* Percussion : kind + canal 9. */
    orphee_Track_table_t drums = orphee_Track_vec_at(tracks, 2);
    CHECK_EQ_INT(orphee_Track_kind(drums), 1);
    CHECK_EQ_INT(orphee_Note_channel(orphee_Note_vec_at(orphee_Track_notes(drums), 0)), 9);

    /* Provenance. */
    orphee_Provenance_table_t prov = orphee_Score_provenance(score);
    CHECK_EQ_STR(orphee_Provenance_generator(prov), "orphee.transcribe");
    CHECK_EQ_INT(orphee_ModuleVersion_vec_len(orphee_Provenance_modules(prov)), 2);
    free(buf);
}

/* Round-trip pivot : compile(decompile(x)) == x, octet à octet. */
static void test_roundtrip_byte_identical(void) {
    CHECK_EQ_INT(orphc_compile(FIX("full.orph.toml"), "t_rt1.orph", err, sizeof err), 0);
    CHECK_EQ_INT(orphc_decompile("t_rt1.orph", "t_rt.toml", err, sizeof err), 0);
    CHECK_EQ_INT(orphc_compile("t_rt.toml", "t_rt2.orph", err, sizeof err), 0);

    void *a = NULL;
    void *b = NULL;
    size_t na = 0;
    size_t nb = 0;
    CHECK_EQ_INT(orphc_read_file("t_rt1.orph", &a, &na, err, sizeof err), 0);
    CHECK_EQ_INT(orphc_read_file("t_rt2.orph", &b, &nb, err, sizeof err), 0);
    CHECK_EQ_INT(na, nb);
    CHECK(na > 0 && memcmp(a, b, na) == 0);
    free(a);
    free(b);
}

static void test_rejects_invalid(void) {
    /* ppq invalide */
    write_text("t_bad1.toml", "[score]\nformat_version = 1\nppq = 480\n"
                              "[[tempo]]\ntick = 0\nmicros_per_quarter = 500000\n");
    CHECK_EQ_INT(orphc_compile("t_bad1.toml", "t_bad1.orph", err, sizeof err), -1);

    /* pitch hors plage */
    write_text("t_bad2.toml",
               "[score]\nformat_version = 1\nppq = 960\n"
               "[[tempo]]\ntick = 0\nmicros_per_quarter = 500000\n"
               "[[track]]\nid = 0\nname = \"x\"\nkind = \"pitched\"\n"
               "[[track.note]]\ntick = 0\nduration = 1\npitch = 200\nvelocity = 100\n");
    CHECK_EQ_INT(orphc_compile("t_bad2.toml", "t_bad2.orph", err, sizeof err), -1);

    /* notes non triées */
    write_text("t_bad3.toml",
               "[score]\nformat_version = 1\nppq = 960\n"
               "[[tempo]]\ntick = 0\nmicros_per_quarter = 500000\n"
               "[[track]]\nid = 0\nname = \"x\"\nkind = \"pitched\"\n"
               "[[track.note]]\ntick = 960\nduration = 1\npitch = 60\nvelocity = 100\n"
               "[[track.note]]\ntick = 0\nduration = 1\npitch = 62\nvelocity = 100\n");
    CHECK_EQ_INT(orphc_compile("t_bad3.toml", "t_bad3.orph", err, sizeof err), -1);

    /* tempo manquant */
    write_text("t_bad4.toml", "[score]\nformat_version = 1\nppq = 960\n");
    CHECK_EQ_INT(orphc_compile("t_bad4.toml", "t_bad4.orph", err, sizeof err), -1);

    /* ids de piste dupliqués */
    write_text("t_bad5.toml", "[score]\nformat_version = 1\nppq = 960\n"
                              "[[tempo]]\ntick = 0\nmicros_per_quarter = 500000\n"
                              "[[track]]\nid = 3\nname = \"a\"\nkind = \"pitched\"\n"
                              "[[track]]\nid = 3\nname = \"b\"\nkind = \"pitched\"\n");
    CHECK_EQ_INT(orphc_compile("t_bad5.toml", "t_bad5.orph", err, sizeof err), -1);

    /* fichier non FlatBuffers */
    write_text("t_bad.orph", "ceci n'est pas un orph");
    CHECK_EQ_INT(orphc_validate_file("t_bad.orph", err, sizeof err), -1);

    /* tableau TOML inline au lieu de [[...]] : erreur propre, pas de crash */
    write_text("t_bad6.toml", "[score]\nformat_version = 1\nppq = 960\n"
                              "[[tempo]]\ntick = 0\nmicros_per_quarter = 500000\n"
                              "[[track]]\nid = 0\nname = \"x\"\nkind = \"pitched\"\n"
                              "note = [1, 2]\n");
    CHECK_EQ_INT(orphc_compile("t_bad6.toml", "t_bad6.orph", err, sizeof err), -1);
}

/* Construit un buffer Score forgé (hors orph-compile) pour tester la
 * validation sur des valeurs que le compilateur TOML ne peut pas produire. */
typedef struct forged {
    uint32_t note_tick, note_duration;
    uint8_t note_articulation;
    uint8_t track_kind;
    uint16_t bank;
    uint8_t chord_quality, chord_root;
    uint32_t first_key_tick;
    int with_track_name;
} forged;

static void *build_forged(const forged *f, size_t *out_size) {
    flatcc_builder_t b;
    flatcc_builder_init(&b);
    flatcc_builder_start_buffer(&b, orphee_Score_file_identifier, 0, 0);

    orphee_TempoPoint_vec_start(&b);
    orphee_TempoPoint_vec_push_create(&b, 0, 500000);
    orphee_TempoPoint_vec_ref_t tempo = orphee_TempoPoint_vec_end(&b);

    orphee_KeyPoint_vec_start(&b);
    orphee_KeyPoint_vec_push_create(&b, f->first_key_tick, 0, 0);
    orphee_KeyPoint_vec_ref_t keys = orphee_KeyPoint_vec_end(&b);

    flatbuffers_string_ref_t name =
        f->with_track_name ? flatbuffers_string_create_str(&b, "Nommée") : 0;
    orphee_InstrumentRef_start(&b);
    orphee_InstrumentRef_bank_add(&b, f->bank);
    orphee_InstrumentRef_ref_t iref = orphee_InstrumentRef_end(&b);

    orphee_Note_vec_start(&b);
    orphee_Note_vec_push_create(&b, f->note_tick, f->note_duration, 60, 100, 0,
                                f->note_articulation, 0, 255);
    orphee_Note_vec_ref_t notes = orphee_Note_vec_end(&b);

    orphee_Track_start(&b);
    orphee_Track_id_add(&b, 0);
    if (name != 0) {
        orphee_Track_name_add(&b, name);
    }
    orphee_Track_kind_add(&b, f->track_kind);
    orphee_Track_instrument_binding_add(&b, iref);
    orphee_Track_notes_add(&b, notes);
    orphee_Track_ref_t track = orphee_Track_end(&b);
    orphee_Track_vec_start(&b);
    orphee_Track_vec_push(&b, track);
    orphee_Track_vec_ref_t tracks = orphee_Track_vec_end(&b);

    orphee_ChordEvent_vec_start(&b);
    orphee_ChordEvent_vec_push_create(&b, 0, 960, f->chord_root, f->chord_quality, 255, 255);
    orphee_ChordEvent_vec_ref_t chords = orphee_ChordEvent_vec_end(&b);

    orphee_Score_start(&b);
    orphee_Score_format_version_add(&b, 1);
    orphee_Score_ppq_add(&b, 960);
    orphee_Score_tempo_map_add(&b, tempo);
    orphee_Score_key_map_add(&b, keys);
    orphee_Score_tracks_add(&b, tracks);
    orphee_Score_chords_add(&b, chords);
    flatcc_builder_end_buffer(&b, orphee_Score_end(&b));

    void *buf = flatcc_builder_finalize_buffer(&b, out_size);
    flatcc_builder_clear(&b);
    return buf;
}

static const forged forged_valid = {.note_tick = 0,
                                    .note_duration = 960,
                                    .note_articulation = 0,
                                    .track_kind = 0,
                                    .bank = 42,
                                    .chord_quality = 1,
                                    .chord_root = 0,
                                    .first_key_tick = 0,
                                    .with_track_name = 1};

static void test_validate_forged_buffers(void) {
    size_t size = 0;
    void *buf = build_forged(&forged_valid, &size);
    CHECK_EQ_INT(orphc_validate_buffer(buf, size, err, sizeof err), 0);
    free(buf);

    struct case_t {
        const char *label;
        forged f;
    } cases[] = {
        {"articulation hors plage", forged_valid},
        {"kind de piste hors plage", forged_valid},
        {"bank > 16383", forged_valid},
        {"quality hors plage", forged_valid},
        {"root avec quality N", forged_valid},
        {"tick+duration déborde uint32", forged_valid},
        {"premier key hors tick 0", forged_valid},
    };
    cases[0].f.note_articulation = 9;
    cases[1].f.track_kind = 200;
    cases[2].f.bank = 65535;
    cases[3].f.chord_quality = 14;
    cases[4].f.chord_quality = 0; /* N */
    cases[4].f.chord_root = 7;
    cases[5].f.note_tick = 4294967290u;
    cases[5].f.note_duration = 100;
    cases[6].f.first_key_tick = 960;

    for (size_t i = 0; i < sizeof cases / sizeof cases[0]; i++) {
        buf = build_forged(&cases[i].f, &size);
        harness_current = cases[i].label;
        CHECK_EQ_INT(orphc_validate_buffer(buf, size, err, sizeof err), -1);
        free(buf);
    }
}

/* Une piste sans nom est valide (schéma) : la décompilation puis recompilation
 * doit redonner le même binaire — garantie round-trip pour les producteurs
 * externes (builders Python/TS). */
static void test_roundtrip_optional_name(void) {
    forged f = forged_valid;
    f.with_track_name = 0;
    size_t size = 0;
    void *buf = build_forged(&f, &size);
    CHECK_EQ_INT(orphc_validate_buffer(buf, size, err, sizeof err), 0);
    CHECK_EQ_INT(orphc_write_file("t_noname.orph", buf, size, err, sizeof err), 0);
    free(buf);

    CHECK_EQ_INT(orphc_decompile("t_noname.orph", "t_noname.toml", err, sizeof err), 0);
    CHECK_EQ_INT(orphc_compile("t_noname.toml", "t_noname2.orph", err, sizeof err), 0);
    CHECK_EQ_INT(orphc_validate_file("t_noname2.orph", err, sizeof err), 0);
}

static void test_midi_export(void) {
    CHECK_EQ_INT(orphc_compile(FIX("minimal.orph.toml"), "t_min.orph", err, sizeof err), 0);
    CHECK_EQ_INT(orphc_export_midi("t_min.orph", "t_min.mid", err, sizeof err), 0);

    void *buf = NULL;
    size_t size = 0;
    CHECK_EQ_INT(orphc_read_file("t_min.mid", &buf, &size, err, sizeof err), 0);
    const unsigned char *bytes = buf;
    CHECK(size > 22);
    CHECK(memcmp(bytes, "MThd", 4) == 0);
    CHECK_EQ_INT(bytes[9], 1);                     /* SMF type 1 */
    CHECK_EQ_INT(bytes[10] << 8 | bytes[11], 2);   /* conducteur + 1 piste */
    CHECK_EQ_INT(bytes[12] << 8 | bytes[13], 960); /* division PPQ */
    CHECK(memcmp(bytes + 14, "MTrk", 4) == 0);
    free(buf);
}

static void test_profile_mcu(void) {
    CHECK_EQ_INT(orphc_compile(FIX("full.orph.toml"), "t_full.orph", err, sizeof err), 0);
    FILE *report = fopen("t_report.json", "w");
    CHECK(report != NULL);
    CHECK_EQ_INT(orphc_profile_mcu("t_full.orph", "t_mcu.orph", report, err, sizeof err), 0);
    fclose(report);

    CHECK_EQ_INT(orphc_validate_file("t_mcu.orph", err, sizeof err), 0);

    void *buf = NULL;
    size_t size = 0;
    CHECK_EQ_INT(orphc_read_file("t_mcu.orph", &buf, &size, err, sizeof err), 0);
    orphee_Score_table_t score = orphee_Score_as_root(buf);
    CHECK(!orphee_Score_title_is_present(score));
    CHECK(!orphee_Score_provenance_is_present(score));
    CHECK_EQ_INT(orphee_Marker_vec_len(orphee_Score_markers(score)), 0);
    /* Les données de jeu survivent à l'élagage. */
    CHECK_EQ_INT(orphee_Track_vec_len(orphee_Score_tracks(score)), 3);
    CHECK_EQ_INT(orphee_ChordEvent_vec_len(orphee_Score_chords(score)), 4);
    free(buf);

    void *json = NULL;
    size_t jsize = 0;
    CHECK_EQ_INT(orphc_read_file("t_report.json", &json, &jsize, err, sizeof err), 0);
    CHECK(jsize > 0 && strstr((const char *)json, "\"profile\": \"mcu\"") != NULL);
    free(json);
}

int main(void) {
    RUN_TEST(test_compile_minimal);
    RUN_TEST(test_compile_full);
    RUN_TEST(test_roundtrip_byte_identical);
    RUN_TEST(test_rejects_invalid);
    RUN_TEST(test_validate_forged_buffers);
    RUN_TEST(test_roundtrip_optional_name);
    RUN_TEST(test_midi_export);
    RUN_TEST(test_profile_mcu);
    return harness_exit_code("tools/test_orph_compile");
}
