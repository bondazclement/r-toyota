/*
 * decompile.c — binaire .orph → TOML miroir canonique.
 *
 * La sortie est canonique : `micros_per_quarter` toujours (jamais `bpm`),
 * altérations en dièses, tous les champs de structs explicités. Recompiler la
 * sortie redonne un binaire identique octet à octet (testé).
 */
#include "names.h"
#include "orphc.h"

#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "score_reader.h"

/* Échappe une chaîne pour un littéral TOML basique. */
static void print_toml_string(FILE *out, const char *s) {
    fputc('"', out);
    for (; *s != '\0'; s++) {
        switch (*s) {
        case '"':
            fputs("\\\"", out);
            break;
        case '\\':
            fputs("\\\\", out);
            break;
        case '\n':
            fputs("\\n", out);
            break;
        case '\t':
            fputs("\\t", out);
            break;
        case '\r':
            fputs("\\r", out);
            break;
        default:
            fputc(*s, out);
        }
    }
    fputc('"', out);
}

static void print_str_kv(FILE *out, const char *key, const char *value) {
    fprintf(out, "%s = ", key);
    /* Les enums sont bornées par orphc_validate_buffer avant décompilation ;
     * garde défensive pour ne jamais déréférencer NULL sur entrée hostile. */
    print_toml_string(out, value != NULL ? value : "?");
    fputc('\n', out);
}

static void decompile_to(FILE *out, orphee_Score_table_t score) {
    fputs("# Généré par orph-compile --decompile — format : contracts/README.md\n\n", out);
    fputs("[score]\n", out);
    fprintf(out, "format_version = %u\n", orphee_Score_format_version(score));
    fprintf(out, "ppq = %u\n", orphee_Score_ppq(score));
    if (orphee_Score_title_is_present(score)) {
        print_str_kv(out, "title", orphee_Score_title(score));
    }

    orphee_TempoPoint_vec_t tempo = orphee_Score_tempo_map(score);
    for (size_t i = 0; i < orphee_TempoPoint_vec_len(tempo); i++) {
        orphee_TempoPoint_struct_t p = orphee_TempoPoint_vec_at(tempo, i);
        fprintf(out, "\n[[tempo]]\ntick = %" PRIu32 "\nmicros_per_quarter = %" PRIu32 "\n",
                orphee_TempoPoint_tick(p), orphee_TempoPoint_micros_per_quarter(p));
    }

    orphee_TimeSigPoint_vec_t sigs = orphee_Score_time_sig_map(score);
    for (size_t i = 0; i < orphee_TimeSigPoint_vec_len(sigs); i++) {
        orphee_TimeSigPoint_struct_t p = orphee_TimeSigPoint_vec_at(sigs, i);
        fprintf(out, "\n[[time_signature]]\ntick = %" PRIu32 "\nnumerator = %u\ndenominator = %u\n",
                orphee_TimeSigPoint_tick(p), orphee_TimeSigPoint_numerator(p),
                orphee_TimeSigPoint_denominator(p));
    }

    orphee_KeyPoint_vec_t keys = orphee_Score_key_map(score);
    for (size_t i = 0; i < orphee_KeyPoint_vec_len(keys); i++) {
        orphee_KeyPoint_struct_t p = orphee_KeyPoint_vec_at(keys, i);
        fprintf(out, "\n[[key]]\ntick = %" PRIu32 "\n", orphee_KeyPoint_tick(p));
        print_str_kv(out, "tonic", orphc_pitch_class_to_name(orphee_KeyPoint_tonic(p)));
        print_str_kv(out, "mode", orphc_key_mode_to_name(orphee_KeyPoint_mode(p)));
    }

    orphee_Track_vec_t tracks = orphee_Score_tracks(score);
    for (size_t ti = 0; ti < orphee_Track_vec_len(tracks); ti++) {
        orphee_Track_table_t trk = orphee_Track_vec_at(tracks, ti);
        fprintf(out, "\n[[track]]\nid = %u\n", orphee_Track_id(trk));
        if (orphee_Track_name_is_present(trk)) {
            print_str_kv(out, "name", orphee_Track_name(trk));
        }
        print_str_kv(out, "kind", orphc_track_kind_to_name(orphee_Track_kind(trk)));

        if (orphee_Track_instrument_binding_is_present(trk)) {
            orphee_InstrumentRef_table_t inst = orphee_Track_instrument_binding(trk);
            fputs("\n[track.instrument]\n", out);
            if (orphee_InstrumentRef_id_is_present(inst)) {
                print_str_kv(out, "id", orphee_InstrumentRef_id(inst));
            }
            fprintf(out, "program = %u\nbank = %u\n", orphee_InstrumentRef_program(inst),
                    orphee_InstrumentRef_bank(inst));
        }

        orphee_Note_vec_t notes = orphee_Track_notes(trk);
        for (size_t i = 0; i < orphee_Note_vec_len(notes); i++) {
            orphee_Note_struct_t note = orphee_Note_vec_at(notes, i);
            fprintf(out,
                    "\n[[track.note]]\ntick = %" PRIu32 "\nduration = %" PRIu32
                    "\npitch = %u\nvelocity = %u\nchannel = %u\n",
                    orphee_Note_tick(note), orphee_Note_duration(note), orphee_Note_pitch(note),
                    orphee_Note_velocity(note), orphee_Note_channel(note));
            print_str_kv(out, "articulation",
                         orphc_articulation_to_name(orphee_Note_articulation(note)));
            fprintf(out, "raw_onset_us = %" PRIu32 "\nconfidence = %u\n",
                    orphee_Note_raw_onset_us(note), orphee_Note_confidence(note));
        }

        orphee_ControlPoint_vec_t controls = orphee_Track_controls(trk);
        for (size_t i = 0; i < orphee_ControlPoint_vec_len(controls); i++) {
            orphee_ControlPoint_struct_t cp = orphee_ControlPoint_vec_at(controls, i);
            fprintf(out, "\n[[track.control]]\ntick = %" PRIu32 "\n", orphee_ControlPoint_tick(cp));
            print_str_kv(out, "kind", orphc_control_kind_to_name(orphee_ControlPoint_kind(cp)));
            fprintf(out, "number = %u\nvalue = %u\n", orphee_ControlPoint_number(cp),
                    orphee_ControlPoint_value(cp));
        }
    }

    orphee_ChordEvent_vec_t chords = orphee_Score_chords(score);
    for (size_t i = 0; i < orphee_ChordEvent_vec_len(chords); i++) {
        orphee_ChordEvent_struct_t ch = orphee_ChordEvent_vec_at(chords, i);
        uint8_t quality = orphee_ChordEvent_quality(ch);
        fprintf(out, "\n[[chord]]\ntick = %" PRIu32 "\nduration = %" PRIu32 "\n",
                orphee_ChordEvent_tick(ch), orphee_ChordEvent_duration(ch));
        if (quality != orphee_ChordQuality_N) {
            print_str_kv(out, "root", orphc_pitch_class_to_name(orphee_ChordEvent_root(ch)));
        }
        print_str_kv(out, "quality", orphc_chord_quality_to_name(quality));
        if (orphee_ChordEvent_bass(ch) != 255) {
            print_str_kv(out, "bass", orphc_pitch_class_to_name(orphee_ChordEvent_bass(ch)));
        }
        fprintf(out, "confidence = %u\n", orphee_ChordEvent_confidence(ch));
    }

    orphee_Marker_vec_t markers = orphee_Score_markers(score);
    for (size_t i = 0; i < orphee_Marker_vec_len(markers); i++) {
        orphee_Marker_table_t m = orphee_Marker_vec_at(markers, i);
        fprintf(out, "\n[[marker]]\ntick = %" PRIu32 "\n", orphee_Marker_tick(m));
        if (orphee_Marker_label_is_present(m)) {
            print_str_kv(out, "label", orphee_Marker_label(m));
        }
    }

    if (orphee_Score_provenance_is_present(score)) {
        orphee_Provenance_table_t prov = orphee_Score_provenance(score);
        fputs("\n[provenance]\n", out);
        if (orphee_Provenance_generator_is_present(prov)) {
            print_str_kv(out, "generator", orphee_Provenance_generator(prov));
        }
        if (orphee_Provenance_generator_version_is_present(prov)) {
            print_str_kv(out, "generator_version", orphee_Provenance_generator_version(prov));
        }
        if (orphee_Provenance_source_hash_is_present(prov)) {
            print_str_kv(out, "source_hash", orphee_Provenance_source_hash(prov));
        }
        fprintf(out, "created_unix = %" PRIu64 "\n", orphee_Provenance_created_unix(prov));

        orphee_ModuleVersion_vec_t modules = orphee_Provenance_modules(prov);
        for (size_t i = 0; i < orphee_ModuleVersion_vec_len(modules); i++) {
            orphee_ModuleVersion_table_t m = orphee_ModuleVersion_vec_at(modules, i);
            fputs("\n[[provenance.module]]\n", out);
            if (orphee_ModuleVersion_name_is_present(m)) {
                print_str_kv(out, "name", orphee_ModuleVersion_name(m));
            }
            if (orphee_ModuleVersion_version_is_present(m)) {
                print_str_kv(out, "version", orphee_ModuleVersion_version(m));
            }
        }
    }
}

int orphc_decompile(const char *orph_path, const char *toml_path, char *err, size_t errlen) {
    void *buf = NULL;
    size_t size = 0;
    if (orphc_read_file(orph_path, &buf, &size, err, errlen) != 0) {
        return -1;
    }
    if (orphc_validate_buffer(buf, size, err, errlen) != 0) {
        free(buf);
        return -1;
    }
    FILE *out = fopen(toml_path, "w");
    if (out == NULL) {
        free(buf);
        snprintf(err, errlen, "impossible d'ouvrir %s en écriture", toml_path);
        return -1;
    }
    decompile_to(out, orphee_Score_as_root(buf));
    free(buf);
    if (fclose(out) != 0) {
        snprintf(err, errlen, "échec de fermeture de %s", toml_path);
        return -1;
    }
    return 0;
}
