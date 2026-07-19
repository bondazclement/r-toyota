/*
 * validate.c — unique source de vérité des règles sémantiques de `.orph`
 * (SPEC §5.1) : vérification structurelle flatcc puis invariants métier.
 */
#include "orphc.h"

#include <inttypes.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#include "score_reader.h"
#include "score_verifier.h"

static int failf(char *err, size_t errlen, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(err, errlen, fmt, ap);
    va_end(ap);
    return -1;
}

int orphc_validate_buffer(const void *buf, size_t size, char *err, size_t errlen) {
    int vrc = orphee_Score_verify_as_root(buf, size);
    if (vrc != 0) {
        return failf(err, errlen, "FlatBuffers invalide : %s", flatcc_verify_error_string(vrc));
    }
    orphee_Score_table_t score = orphee_Score_as_root(buf);

    if (orphee_Score_format_version(score) != ORPHC_FORMAT_VERSION) {
        return failf(err, errlen, "format_version = %u (attendu : %d)",
                     orphee_Score_format_version(score), ORPHC_FORMAT_VERSION);
    }
    if (orphee_Score_ppq(score) != ORPHC_PPQ) {
        return failf(err, errlen, "ppq = %u (attendu : %d)", orphee_Score_ppq(score), ORPHC_PPQ);
    }

    orphee_TempoPoint_vec_t tempo = orphee_Score_tempo_map(score);
    size_t ntempo = orphee_TempoPoint_vec_len(tempo);
    if (ntempo == 0) {
        return failf(err, errlen, "tempo_map vide : au moins un point requis");
    }
    if (orphee_TempoPoint_tick(orphee_TempoPoint_vec_at(tempo, 0)) != 0) {
        return failf(err, errlen, "tempo_map : le premier point doit être au tick 0");
    }
    for (size_t i = 0; i < ntempo; i++) {
        orphee_TempoPoint_struct_t p = orphee_TempoPoint_vec_at(tempo, i);
        if (orphee_TempoPoint_micros_per_quarter(p) == 0) {
            return failf(err, errlen, "tempo_map #%zu : micros_per_quarter nul", i);
        }
        if (i > 0 && orphee_TempoPoint_tick(p) <=
                         orphee_TempoPoint_tick(orphee_TempoPoint_vec_at(tempo, i - 1))) {
            return failf(err, errlen, "tempo_map : ticks non strictement croissants (#%zu)", i);
        }
    }

    orphee_TimeSigPoint_vec_t sigs = orphee_Score_time_sig_map(score);
    size_t nsigs = orphee_TimeSigPoint_vec_len(sigs);
    for (size_t i = 0; i < nsigs; i++) {
        orphee_TimeSigPoint_struct_t p = orphee_TimeSigPoint_vec_at(sigs, i);
        if (i == 0 && orphee_TimeSigPoint_tick(p) != 0) {
            return failf(err, errlen, "time_sig_map : le premier point doit être au tick 0");
        }
        if (orphee_TimeSigPoint_numerator(p) == 0 || orphee_TimeSigPoint_denominator(p) == 0) {
            return failf(err, errlen, "time_sig_map #%zu : métrique nulle", i);
        }
        if (i > 0 && orphee_TimeSigPoint_tick(p) <=
                         orphee_TimeSigPoint_tick(orphee_TimeSigPoint_vec_at(sigs, i - 1))) {
            return failf(err, errlen, "time_sig_map : ticks non strictement croissants (#%zu)", i);
        }
    }

    orphee_KeyPoint_vec_t keys = orphee_Score_key_map(score);
    size_t nkeys = orphee_KeyPoint_vec_len(keys);
    for (size_t i = 0; i < nkeys; i++) {
        orphee_KeyPoint_struct_t p = orphee_KeyPoint_vec_at(keys, i);
        if (i == 0 && orphee_KeyPoint_tick(p) != 0) {
            return failf(err, errlen, "key_map : le premier point doit être au tick 0");
        }
        if (orphee_KeyPoint_tonic(p) > 11) {
            return failf(err, errlen, "key_map #%zu : tonic > 11", i);
        }
        if (orphee_KeyPoint_mode(p) > orphee_KeyMode_Minor) {
            return failf(err, errlen, "key_map #%zu : mode inconnu (%u)", i,
                         orphee_KeyPoint_mode(p));
        }
        if (i > 0 &&
            orphee_KeyPoint_tick(p) <= orphee_KeyPoint_tick(orphee_KeyPoint_vec_at(keys, i - 1))) {
            return failf(err, errlen, "key_map : ticks non strictement croissants (#%zu)", i);
        }
    }

    orphee_Track_vec_t tracks = orphee_Score_tracks(score);
    size_t ntracks = orphee_Track_vec_len(tracks);
    uint8_t seen_ids[8192] = {0}; /* bitmap des 65536 ids possibles */
    for (size_t ti = 0; ti < ntracks; ti++) {
        orphee_Track_table_t trk = orphee_Track_vec_at(tracks, ti);
        uint16_t id = orphee_Track_id(trk);
        if (seen_ids[id >> 3] & (uint8_t)(1u << (id & 7u))) {
            return failf(err, errlen, "tracks : id %u dupliqué", id);
        }
        seen_ids[id >> 3] |= (uint8_t)(1u << (id & 7u));
        if (orphee_Track_kind(trk) > orphee_TrackKind_Automation) {
            return failf(err, errlen, "track %u : kind inconnu (%u)", id, orphee_Track_kind(trk));
        }
        if (orphee_Track_instrument_binding_is_present(trk)) {
            orphee_InstrumentRef_table_t inst = orphee_Track_instrument_binding(trk);
            if (orphee_InstrumentRef_program(inst) > ORPHC_MAX_PROGRAM) {
                return failf(err, errlen, "track %u : program > %d", id, ORPHC_MAX_PROGRAM);
            }
            if (orphee_InstrumentRef_bank(inst) > ORPHC_MAX_BANK) {
                return failf(err, errlen, "track %u : bank > %d", id, ORPHC_MAX_BANK);
            }
        }
        orphee_Note_vec_t notes = orphee_Track_notes(trk);
        size_t nnotes = orphee_Note_vec_len(notes);
        for (size_t i = 0; i < nnotes; i++) {
            orphee_Note_struct_t note = orphee_Note_vec_at(notes, i);
            if (orphee_Note_pitch(note) > 127) {
                return failf(err, errlen, "track %u note #%zu : pitch > 127", id, i);
            }
            if (orphee_Note_velocity(note) == 0 || orphee_Note_velocity(note) > 127) {
                return failf(err, errlen, "track %u note #%zu : velocity hors [1,127]", id, i);
            }
            if (orphee_Note_channel(note) > 15) {
                return failf(err, errlen, "track %u note #%zu : channel > 15", id, i);
            }
            if (orphee_Note_duration(note) == 0) {
                return failf(err, errlen, "track %u note #%zu : durée nulle", id, i);
            }
            if (orphee_Note_duration(note) > UINT32_MAX - orphee_Note_tick(note)) {
                return failf(err, errlen, "track %u note #%zu : tick + duration déborde uint32", id,
                             i);
            }
            if (orphee_Note_articulation(note) > orphee_Articulation_Ghost) {
                return failf(err, errlen, "track %u note #%zu : articulation inconnue (%u)", id, i,
                             orphee_Note_articulation(note));
            }
            if (i > 0 &&
                orphee_Note_tick(note) < orphee_Note_tick(orphee_Note_vec_at(notes, i - 1))) {
                return failf(err, errlen, "track %u : notes non triées par tick (#%zu)", id, i);
            }
        }
        orphee_ControlPoint_vec_t controls = orphee_Track_controls(trk);
        size_t nctrl = orphee_ControlPoint_vec_len(controls);
        for (size_t i = 0; i < nctrl; i++) {
            orphee_ControlPoint_struct_t cp = orphee_ControlPoint_vec_at(controls, i);
            if (orphee_ControlPoint_kind(cp) > orphee_ControlKind_PolyPressure) {
                return failf(err, errlen, "track %u control #%zu : kind inconnu (%u)", id, i,
                             orphee_ControlPoint_kind(cp));
            }
            uint16_t vmax =
                orphee_ControlPoint_kind(cp) == orphee_ControlKind_PitchBend ? 16383 : 127;
            if (orphee_ControlPoint_value(cp) > vmax) {
                return failf(err, errlen, "track %u control #%zu : value > %u", id, i, vmax);
            }
            if (orphee_ControlPoint_number(cp) > 127) {
                return failf(err, errlen, "track %u control #%zu : number > 127", id, i);
            }
            if (i > 0 &&
                orphee_ControlPoint_tick(cp) <
                    orphee_ControlPoint_tick(orphee_ControlPoint_vec_at(controls, i - 1))) {
                return failf(err, errlen, "track %u : contrôleurs non triés par tick (#%zu)", id,
                             i);
            }
        }
    }

    orphee_ChordEvent_vec_t chords = orphee_Score_chords(score);
    size_t nchords = orphee_ChordEvent_vec_len(chords);
    for (size_t i = 0; i < nchords; i++) {
        orphee_ChordEvent_struct_t ch = orphee_ChordEvent_vec_at(chords, i);
        if (orphee_ChordEvent_root(ch) > 11) {
            return failf(err, errlen, "chords #%zu : root > 11", i);
        }
        if (orphee_ChordEvent_quality(ch) > orphee_ChordQuality_Add9) {
            return failf(err, errlen, "chords #%zu : quality inconnue", i);
        }
        uint8_t bass = orphee_ChordEvent_bass(ch);
        if (bass > 11 && bass != 255) {
            return failf(err, errlen, "chords #%zu : bass invalide (%u)", i, bass);
        }
        /* N (no chord) : root et bass n'ont pas de sens — figés à 0/255 pour que
         * la décompilation (qui les omet) reste un round-trip exact. */
        if (orphee_ChordEvent_quality(ch) == orphee_ChordQuality_N &&
            (orphee_ChordEvent_root(ch) != 0 || bass != 255)) {
            return failf(err, errlen, "chords #%zu : root/bass interdits pour N", i);
        }
        if (orphee_ChordEvent_duration(ch) == 0) {
            return failf(err, errlen, "chords #%zu : durée nulle", i);
        }
        if (orphee_ChordEvent_duration(ch) > UINT32_MAX - orphee_ChordEvent_tick(ch)) {
            return failf(err, errlen, "chords #%zu : tick + duration déborde uint32", i);
        }
        if (i > 0 && orphee_ChordEvent_tick(ch) <
                         orphee_ChordEvent_tick(orphee_ChordEvent_vec_at(chords, i - 1))) {
            return failf(err, errlen, "chords : non triés par tick (#%zu)", i);
        }
    }

    orphee_Marker_vec_t markers = orphee_Score_markers(score);
    size_t nmarkers = orphee_Marker_vec_len(markers);
    for (size_t i = 1; i < nmarkers; i++) {
        if (orphee_Marker_tick(orphee_Marker_vec_at(markers, i)) <
            orphee_Marker_tick(orphee_Marker_vec_at(markers, i - 1))) {
            return failf(err, errlen, "markers : non triés par tick (#%zu)", i);
        }
    }

    if (orphee_Score_provenance_is_present(score) &&
        orphee_Provenance_created_unix(orphee_Score_provenance(score)) >
            (uint64_t)ORPHC_MAX_CREATED_UNIX) {
        return failf(err, errlen, "provenance : created_unix > 2^53-1 (non représentable en JS)");
    }
    return 0;
}

int orphc_validate_file(const char *orph_path, char *err, size_t errlen) {
    void *buf = NULL;
    size_t size = 0;
    if (orphc_read_file(orph_path, &buf, &size, err, errlen) != 0) {
        return -1;
    }
    int rc = orphc_validate_buffer(buf, size, err, errlen);
    free(buf);
    return rc;
}
