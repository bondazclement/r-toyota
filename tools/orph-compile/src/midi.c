/*
 * midi.c — export SMF (Standard MIDI File) type 1, division = PPQ 960.
 * Piste 0 : conducteur (tempo, métriques) ; une piste SMF par piste du Score.
 */
#include "orphc.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "score_reader.h"

/* --- Tampon dynamique ---------------------------------------------------- */

typedef struct chunk {
    uint8_t *data;
    size_t len;
    size_t cap;
    int oom;
} chunk;

static void chunk_put(chunk *c, const void *bytes, size_t n) {
    if (c->oom) {
        return;
    }
    if (c->len + n > c->cap) {
        size_t cap = c->cap ? c->cap * 2 : 1024;
        while (cap < c->len + n) {
            cap *= 2;
        }
        uint8_t *data = realloc(c->data, cap);
        if (data == NULL) {
            c->oom = 1;
            return;
        }
        c->data = data;
        c->cap = cap;
    }
    memcpy(c->data + c->len, bytes, n);
    c->len += n;
}

static void put_u8(chunk *c, uint8_t v) {
    chunk_put(c, &v, 1);
}

static void put_be16(chunk *c, uint16_t v) {
    uint8_t b[2] = {(uint8_t)(v >> 8), (uint8_t)v};
    chunk_put(c, b, 2);
}

static void put_be32(chunk *c, uint32_t v) {
    uint8_t b[4] = {(uint8_t)(v >> 24), (uint8_t)(v >> 16), (uint8_t)(v >> 8), (uint8_t)v};
    chunk_put(c, b, 4);
}

/* Quantité à longueur variable MIDI (VLQ), gros-boutiste, 7 bits par octet. */
static void put_vlq(chunk *c, uint32_t v) {
    uint8_t stack[5];
    int n = 0;
    stack[n++] = v & 0x7F;
    while ((v >>= 7) != 0) {
        stack[n++] = (v & 0x7F) | 0x80;
    }
    while (n-- > 0) {
        put_u8(c, stack[n]);
    }
}

/* --- Événements triés ---------------------------------------------------- */

typedef struct midi_event {
    uint64_t tick; /* 64 bits : tick + duration ne peut pas boucler */
    uint8_t order; /* priorité à tick égal : off (0) avant on (1) */
    uint8_t status;
    uint8_t data1;
    uint8_t data2;
    uint8_t data_len;
} midi_event;

static int event_cmp(const void *pa, const void *pb) {
    const midi_event *a = pa;
    const midi_event *b = pb;
    if (a->tick != b->tick) {
        return a->tick < b->tick ? -1 : 1;
    }
    if (a->order != b->order) {
        return a->order < b->order ? -1 : 1;
    }
    if (a->status != b->status) {
        return a->status < b->status ? -1 : 1;
    }
    if (a->data1 != b->data1) {
        return a->data1 < b->data1 ? -1 : 1;
    }
    return 0;
}

static void write_track_chunk(chunk *file, const chunk *events) {
    chunk_put(file, "MTrk", 4);
    put_be32(file, (uint32_t)events->len);
    chunk_put(file, events->data, events->len);
}

/* Fin de piste : delta 0 + FF 2F 00. */
static void put_end_of_track(chunk *c) {
    put_vlq(c, 0);
    put_u8(c, 0xFF);
    put_u8(c, 0x2F);
    put_u8(c, 0x00);
}

static int is_pow2_u8(uint8_t v) {
    return v != 0 && (v & (v - 1)) == 0;
}

static uint8_t log2_u8(uint8_t v) {
    uint8_t log = 0;
    while (v > 1) {
        v >>= 1;
        log++;
    }
    return log;
}

static int build_conductor(chunk *c, orphee_Score_table_t score, char *err, size_t errlen) {
    uint32_t last_tick = 0;

    /* Fusion tempo + métriques, déjà triées chacune : émission par balayage. */
    orphee_TempoPoint_vec_t tempo = orphee_Score_tempo_map(score);
    orphee_TimeSigPoint_vec_t sigs = orphee_Score_time_sig_map(score);
    size_t nt = orphee_TempoPoint_vec_len(tempo);
    size_t ns = orphee_TimeSigPoint_vec_len(sigs);
    size_t it = 0;
    size_t is = 0;

    while (it < nt || is < ns) {
        uint32_t tt =
            it < nt ? orphee_TempoPoint_tick(orphee_TempoPoint_vec_at(tempo, it)) : UINT32_MAX;
        uint32_t ts =
            is < ns ? orphee_TimeSigPoint_tick(orphee_TimeSigPoint_vec_at(sigs, is)) : UINT32_MAX;
        if (ts <= tt) {
            orphee_TimeSigPoint_struct_t p = orphee_TimeSigPoint_vec_at(sigs, is++);
            uint8_t den = orphee_TimeSigPoint_denominator(p);
            if (!is_pow2_u8(den)) {
                snprintf(err, errlen,
                         "export MIDI : dénominateur de métrique %u non puissance de deux", den);
                return -1;
            }
            put_vlq(c, ts - last_tick);
            last_tick = ts;
            put_u8(c, 0xFF);
            put_u8(c, 0x58);
            put_u8(c, 0x04);
            put_u8(c, orphee_TimeSigPoint_numerator(p));
            put_u8(c, log2_u8(den));
            put_u8(c, 24); /* horloges MIDI par clic de métronome */
            put_u8(c, 8);  /* triples-croches par noire */
        } else {
            orphee_TempoPoint_struct_t p = orphee_TempoPoint_vec_at(tempo, it++);
            uint32_t mpq = orphee_TempoPoint_micros_per_quarter(p);
            if (mpq > 0xFFFFFF) {
                snprintf(err, errlen, "export MIDI : tempo trop lent (µs/noire > 2^24)");
                return -1;
            }
            put_vlq(c, tt - last_tick);
            last_tick = tt;
            put_u8(c, 0xFF);
            put_u8(c, 0x51);
            put_u8(c, 0x03);
            put_u8(c, (uint8_t)(mpq >> 16));
            put_u8(c, (uint8_t)(mpq >> 8));
            put_u8(c, (uint8_t)mpq);
        }
    }
    put_end_of_track(c);
    return 0;
}

static int build_track(chunk *c, orphee_Track_table_t trk, char *err, size_t errlen) {
    if (orphee_Track_name_is_present(trk)) {
        const char *name = orphee_Track_name(trk);
        size_t len = strlen(name);
        if (len > 0x7F) {
            len = 0x7F;
        }
        put_vlq(c, 0);
        put_u8(c, 0xFF);
        put_u8(c, 0x03);
        put_vlq(c, (uint32_t)len);
        chunk_put(c, name, len);
    }

    orphee_Note_vec_t notes = orphee_Track_notes(trk);
    orphee_ControlPoint_vec_t controls = orphee_Track_controls(trk);
    size_t nnotes = orphee_Note_vec_len(notes);
    size_t nctrl = orphee_ControlPoint_vec_len(controls);
    uint8_t channel = nnotes > 0 ? orphee_Note_channel(orphee_Note_vec_at(notes, 0)) : 0;

    if (orphee_Track_instrument_binding_is_present(trk)) {
        orphee_InstrumentRef_table_t inst = orphee_Track_instrument_binding(trk);
        put_vlq(c, 0);
        put_u8(c, (uint8_t)(0xC0 | channel));
        put_u8(c, orphee_InstrumentRef_program(inst));
    }

    size_t nevents = nnotes * 2 + nctrl;
    if (nevents == 0) {
        put_end_of_track(c);
        return 0;
    }
    midi_event *events = malloc(nevents * sizeof *events);
    if (events == NULL) {
        snprintf(err, errlen, "export MIDI : mémoire insuffisante");
        return -1;
    }
    size_t k = 0;
    for (size_t i = 0; i < nnotes; i++) {
        orphee_Note_struct_t note = orphee_Note_vec_at(notes, i);
        uint8_t ch = orphee_Note_channel(note);
        uint64_t off_tick = (uint64_t)orphee_Note_tick(note) + orphee_Note_duration(note);
        events[k++] = (midi_event){.tick = orphee_Note_tick(note),
                                   .order = 1,
                                   .status = (uint8_t)(0x90 | ch),
                                   .data1 = orphee_Note_pitch(note),
                                   .data2 = orphee_Note_velocity(note),
                                   .data_len = 2};
        events[k++] = (midi_event){.tick = off_tick,
                                   .order = 0,
                                   .status = (uint8_t)(0x80 | ch),
                                   .data1 = orphee_Note_pitch(note),
                                   .data2 = 0,
                                   .data_len = 2};
    }
    for (size_t i = 0; i < nctrl; i++) {
        orphee_ControlPoint_struct_t cp = orphee_ControlPoint_vec_at(controls, i);
        uint16_t value = orphee_ControlPoint_value(cp);
        midi_event ev = {.tick = orphee_ControlPoint_tick(cp), .order = 0, .data_len = 2};
        switch (orphee_ControlPoint_kind(cp)) {
        case orphee_ControlKind_Cc:
            ev.status = (uint8_t)(0xB0 | channel);
            ev.data1 = orphee_ControlPoint_number(cp);
            ev.data2 = (uint8_t)value;
            break;
        case orphee_ControlKind_PitchBend:
            ev.status = (uint8_t)(0xE0 | channel);
            ev.data1 = (uint8_t)(value & 0x7F);
            ev.data2 = (uint8_t)(value >> 7);
            break;
        case orphee_ControlKind_ChannelPressure:
            ev.status = (uint8_t)(0xD0 | channel);
            ev.data1 = (uint8_t)value;
            ev.data_len = 1;
            break;
        case orphee_ControlKind_PolyPressure:
            ev.status = (uint8_t)(0xA0 | channel);
            ev.data1 = orphee_ControlPoint_number(cp);
            ev.data2 = (uint8_t)value;
            break;
        default:
            free(events);
            snprintf(err, errlen, "export MIDI : ControlKind inconnu");
            return -1;
        }
        events[k++] = ev;
    }

    qsort(events, k, sizeof *events, event_cmp);

    uint64_t last_tick = 0;
    for (size_t i = 0; i < k; i++) {
        put_vlq(c, (uint32_t)(events[i].tick - last_tick));
        last_tick = events[i].tick;
        put_u8(c, events[i].status);
        put_u8(c, events[i].data1);
        if (events[i].data_len == 2) {
            put_u8(c, events[i].data2);
        }
    }
    free(events);
    put_end_of_track(c);
    return 0;
}

int orphc_export_midi(const char *orph_path, const char *midi_path, char *err, size_t errlen) {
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
    orphee_Track_vec_t tracks = orphee_Score_tracks(score);
    size_t ntracks = orphee_Track_vec_len(tracks);

    chunk file = {0};
    chunk_put(&file, "MThd", 4);
    put_be32(&file, 6);
    put_be16(&file, 1); /* SMF type 1 */
    put_be16(&file, (uint16_t)(1 + ntracks));
    put_be16(&file, 960); /* division = PPQ */

    int rc = 0;
    chunk conductor = {0};
    rc = build_conductor(&conductor, score, err, errlen);
    if (rc == 0) {
        write_track_chunk(&file, &conductor);
    }
    free(conductor.data);

    for (size_t i = 0; rc == 0 && i < ntracks; i++) {
        chunk trk = {0};
        rc = build_track(&trk, orphee_Track_vec_at(tracks, i), err, errlen);
        if (rc == 0) {
            write_track_chunk(&file, &trk);
        }
        free(trk.data);
    }
    free(buf);

    if (rc == 0 && file.oom) {
        snprintf(err, errlen, "export MIDI : mémoire insuffisante");
        rc = -1;
    }
    if (rc == 0) {
        rc = orphc_write_file(midi_path, file.data, file.len, err, errlen);
    }
    free(file.data);
    return rc;
}
