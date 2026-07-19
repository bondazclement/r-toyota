/*
 * profile.c — `orph-compile --profile mcu` (SPEC §5.3).
 *
 * Élague les champs inutiles à la lecture sur MCU (title, markers, provenance :
 * métadonnées d'édition/traçabilité) et émet un rapport JSON d'empreinte
 * mémoire statique : le binaire étant lu zéro-copie, l'empreinte de lecture
 * est la taille du fichier lui-même, détaillée par piste.
 */
#include "orphc.h"

#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#include "flatcc/flatcc_builder.h"
#include "score_builder.h"
#include "score_reader.h"

/* Copie le score en élaguant title/markers/provenance.
 * Appelé dans le contexte d'un buffer déjà ouvert (start_buffer). */
static int rebuild_pruned(flatcc_builder_t *b, orphee_Score_table_t score) {
    orphee_TempoPoint_vec_t tempo = orphee_Score_tempo_map(score);
    orphee_TempoPoint_vec_start(b);
    for (size_t i = 0; i < orphee_TempoPoint_vec_len(tempo); i++) {
        orphee_TempoPoint_struct_t p = orphee_TempoPoint_vec_at(tempo, i);
        orphee_TempoPoint_vec_push_create(b, orphee_TempoPoint_tick(p),
                                          orphee_TempoPoint_micros_per_quarter(p));
    }
    orphee_TempoPoint_vec_ref_t tempo_ref = orphee_TempoPoint_vec_end(b);

    orphee_TimeSigPoint_vec_ref_t sigs_ref = 0;
    orphee_TimeSigPoint_vec_t sigs = orphee_Score_time_sig_map(score);
    if (orphee_TimeSigPoint_vec_len(sigs) > 0) {
        orphee_TimeSigPoint_vec_start(b);
        for (size_t i = 0; i < orphee_TimeSigPoint_vec_len(sigs); i++) {
            orphee_TimeSigPoint_struct_t p = orphee_TimeSigPoint_vec_at(sigs, i);
            orphee_TimeSigPoint_vec_push_create(b, orphee_TimeSigPoint_tick(p),
                                                orphee_TimeSigPoint_numerator(p),
                                                orphee_TimeSigPoint_denominator(p));
        }
        sigs_ref = orphee_TimeSigPoint_vec_end(b);
    }

    orphee_KeyPoint_vec_ref_t keys_ref = 0;
    orphee_KeyPoint_vec_t keys = orphee_Score_key_map(score);
    if (orphee_KeyPoint_vec_len(keys) > 0) {
        orphee_KeyPoint_vec_start(b);
        for (size_t i = 0; i < orphee_KeyPoint_vec_len(keys); i++) {
            orphee_KeyPoint_struct_t p = orphee_KeyPoint_vec_at(keys, i);
            orphee_KeyPoint_vec_push_create(b, orphee_KeyPoint_tick(p), orphee_KeyPoint_tonic(p),
                                            orphee_KeyPoint_mode(p));
        }
        keys_ref = orphee_KeyPoint_vec_end(b);
    }

    orphee_Track_vec_ref_t tracks_ref = 0;
    orphee_Track_vec_t tracks = orphee_Score_tracks(score);
    size_t ntracks = orphee_Track_vec_len(tracks);
    orphee_Track_ref_t *track_refs = NULL;
    if (ntracks > 0) {
        track_refs = calloc(ntracks, sizeof *track_refs);
        if (track_refs == NULL) {
            return -1;
        }
        for (size_t ti = 0; ti < ntracks; ti++) {
            orphee_Track_table_t trk = orphee_Track_vec_at(tracks, ti);

            flatbuffers_string_ref_t name = 0;
            if (orphee_Track_name_is_present(trk)) {
                name = flatbuffers_string_create_str(b, orphee_Track_name(trk));
            }
            orphee_InstrumentRef_ref_t iref = 0;
            if (orphee_Track_instrument_binding_is_present(trk)) {
                orphee_InstrumentRef_table_t inst = orphee_Track_instrument_binding(trk);
                orphee_InstrumentRef_start(b);
                if (orphee_InstrumentRef_id_is_present(inst)) {
                    orphee_InstrumentRef_id_add(
                        b, flatbuffers_string_create_str(b, orphee_InstrumentRef_id(inst)));
                }
                orphee_InstrumentRef_program_add(b, orphee_InstrumentRef_program(inst));
                orphee_InstrumentRef_bank_add(b, orphee_InstrumentRef_bank(inst));
                iref = orphee_InstrumentRef_end(b);
            }

            orphee_Note_vec_ref_t notes_ref = 0;
            orphee_Note_vec_t notes = orphee_Track_notes(trk);
            if (orphee_Note_vec_len(notes) > 0) {
                orphee_Note_vec_start(b);
                for (size_t i = 0; i < orphee_Note_vec_len(notes); i++) {
                    orphee_Note_struct_t nt = orphee_Note_vec_at(notes, i);
                    orphee_Note_vec_push_create(
                        b, orphee_Note_tick(nt), orphee_Note_duration(nt), orphee_Note_pitch(nt),
                        orphee_Note_velocity(nt), orphee_Note_channel(nt),
                        orphee_Note_articulation(nt), orphee_Note_raw_onset_us(nt),
                        orphee_Note_confidence(nt));
                }
                notes_ref = orphee_Note_vec_end(b);
            }

            orphee_ControlPoint_vec_ref_t controls_ref = 0;
            orphee_ControlPoint_vec_t controls = orphee_Track_controls(trk);
            if (orphee_ControlPoint_vec_len(controls) > 0) {
                orphee_ControlPoint_vec_start(b);
                for (size_t i = 0; i < orphee_ControlPoint_vec_len(controls); i++) {
                    orphee_ControlPoint_struct_t cp = orphee_ControlPoint_vec_at(controls, i);
                    orphee_ControlPoint_vec_push_create(
                        b, orphee_ControlPoint_tick(cp), orphee_ControlPoint_kind(cp),
                        orphee_ControlPoint_number(cp), orphee_ControlPoint_value(cp));
                }
                controls_ref = orphee_ControlPoint_vec_end(b);
            }

            orphee_Track_start(b);
            orphee_Track_id_add(b, orphee_Track_id(trk));
            if (name != 0) {
                orphee_Track_name_add(b, name);
            }
            orphee_Track_kind_add(b, orphee_Track_kind(trk));
            if (iref != 0) {
                orphee_Track_instrument_binding_add(b, iref);
            }
            if (notes_ref != 0) {
                orphee_Track_notes_add(b, notes_ref);
            }
            if (controls_ref != 0) {
                orphee_Track_controls_add(b, controls_ref);
            }
            track_refs[ti] = orphee_Track_end(b);
        }
        orphee_Track_vec_start(b);
        for (size_t ti = 0; ti < ntracks; ti++) {
            orphee_Track_vec_push(b, track_refs[ti]);
        }
        tracks_ref = orphee_Track_vec_end(b);
        free(track_refs);
    }

    orphee_ChordEvent_vec_ref_t chords_ref = 0;
    orphee_ChordEvent_vec_t chords = orphee_Score_chords(score);
    if (orphee_ChordEvent_vec_len(chords) > 0) {
        orphee_ChordEvent_vec_start(b);
        for (size_t i = 0; i < orphee_ChordEvent_vec_len(chords); i++) {
            orphee_ChordEvent_struct_t ch = orphee_ChordEvent_vec_at(chords, i);
            orphee_ChordEvent_vec_push_create(b, orphee_ChordEvent_tick(ch),
                                              orphee_ChordEvent_duration(ch),
                                              orphee_ChordEvent_root(ch),
                                              orphee_ChordEvent_quality(ch),
                                              orphee_ChordEvent_bass(ch),
                                              orphee_ChordEvent_confidence(ch));
        }
        chords_ref = orphee_ChordEvent_vec_end(b);
    }

    /* title, markers, provenance : élagués. */
    orphee_Score_start(b);
    orphee_Score_format_version_add(b, orphee_Score_format_version(score));
    orphee_Score_ppq_add(b, orphee_Score_ppq(score));
    orphee_Score_tempo_map_add(b, tempo_ref);
    if (sigs_ref != 0) {
        orphee_Score_time_sig_map_add(b, sigs_ref);
    }
    if (keys_ref != 0) {
        orphee_Score_key_map_add(b, keys_ref);
    }
    if (tracks_ref != 0) {
        orphee_Score_tracks_add(b, tracks_ref);
    }
    if (chords_ref != 0) {
        orphee_Score_chords_add(b, chords_ref);
    }
    flatcc_builder_end_buffer(b, orphee_Score_end(b));
    return 0;
}

static void report_json(FILE *report, orphee_Score_table_t score, size_t in_size,
                        size_t out_size) {
    orphee_Track_vec_t tracks = orphee_Score_tracks(score);
    size_t ntracks = orphee_Track_vec_len(tracks);

    fprintf(report, "{\n");
    fprintf(report, "  \"profile\": \"mcu\",\n");
    fprintf(report, "  \"input_bytes\": %zu,\n", in_size);
    fprintf(report, "  \"output_bytes\": %zu,\n", out_size);
    fprintf(report, "  \"dropped\": [\"title\", \"markers\", \"provenance\"],\n");
    fprintf(report, "  \"read_ram_bytes\": %zu,\n", out_size); /* lecture zéro-copie */
    fprintf(report, "  \"chords\": %zu,\n",
            orphee_ChordEvent_vec_len(orphee_Score_chords(score)));
    fprintf(report, "  \"tracks\": [\n");
    for (size_t i = 0; i < ntracks; i++) {
        orphee_Track_table_t trk = orphee_Track_vec_at(tracks, i);
        size_t nnotes = orphee_Note_vec_len(orphee_Track_notes(trk));
        size_t nctrl = orphee_ControlPoint_vec_len(orphee_Track_controls(trk));
        fprintf(report,
                "    {\"id\": %u, \"notes\": %zu, \"controls\": %zu, "
                "\"note_bytes\": %zu}%s\n",
                orphee_Track_id(trk), nnotes, nctrl, nnotes * sizeof(orphee_Note_t),
                i + 1 < ntracks ? "," : "");
    }
    fprintf(report, "  ]\n}\n");
}

int orphc_profile_mcu(const char *orph_path, const char *out_path, FILE *report, char *err,
                      size_t errlen) {
    void *buf = NULL;
    size_t size = 0;
    if (orphc_read_file(orph_path, &buf, &size, err, errlen) != 0) {
        return -1;
    }
    if (orphc_validate_buffer(buf, size, err, errlen) != 0) {
        free(buf);
        return -1;
    }
    orphee_Score_table_t score = orphee_Score_as_root(buf);

    flatcc_builder_t builder;
    flatcc_builder_init(&builder);
    flatcc_builder_start_buffer(&builder, orphee_Score_file_identifier, 0, 0);
    if (rebuild_pruned(&builder, score) != 0) {
        snprintf(err, errlen, "mémoire insuffisante");
        flatcc_builder_clear(&builder);
        free(buf);
        return -1;
    }

    int rc = -1;
    size_t out_size = 0;
    void *out_buf = flatcc_builder_finalize_buffer(&builder, &out_size);
    if (out_buf == NULL) {
        snprintf(err, errlen, "échec de finalisation FlatBuffers");
    } else if (orphc_validate_buffer(out_buf, out_size, err, errlen) == 0 &&
               orphc_write_file(out_path, out_buf, out_size, err, errlen) == 0) {
        report_json(report, score, size, out_size);
        rc = 0;
    }
    free(out_buf);
    flatcc_builder_clear(&builder);
    free(buf);
    return rc;
}
