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

/* Copie le score en élaguant title/markers/provenance, via l'API clone de
 * flatcc : les vecteurs conservés sont copiés verbatim (contenu imbriqué
 * compris), donc tout champ ajouté au schéma est automatiquement préservé.
 * Appelé dans le contexte d'un buffer déjà ouvert (start_buffer). */
static void rebuild_pruned(flatcc_builder_t *b, orphee_Score_table_t score) {
    orphee_TempoPoint_vec_ref_t tempo_ref =
        orphee_TempoPoint_vec_clone(b, orphee_Score_tempo_map(score));
    orphee_TimeSigPoint_vec_ref_t sigs_ref = 0;
    if (orphee_Score_time_sig_map_is_present(score)) {
        sigs_ref = orphee_TimeSigPoint_vec_clone(b, orphee_Score_time_sig_map(score));
    }
    orphee_KeyPoint_vec_ref_t keys_ref = 0;
    if (orphee_Score_key_map_is_present(score)) {
        keys_ref = orphee_KeyPoint_vec_clone(b, orphee_Score_key_map(score));
    }
    orphee_Track_vec_ref_t tracks_ref = 0;
    if (orphee_Score_tracks_is_present(score)) {
        tracks_ref = orphee_Track_vec_clone(b, orphee_Score_tracks(score));
    }
    orphee_ChordEvent_vec_ref_t chords_ref = 0;
    if (orphee_Score_chords_is_present(score)) {
        chords_ref = orphee_ChordEvent_vec_clone(b, orphee_Score_chords(score));
    }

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
}

static void report_json(FILE *report, orphee_Score_table_t score, size_t in_size, size_t out_size) {
    orphee_Track_vec_t tracks = orphee_Score_tracks(score);
    size_t ntracks = orphee_Track_vec_len(tracks);

    fprintf(report, "{\n");
    fprintf(report, "  \"profile\": \"mcu\",\n");
    fprintf(report, "  \"input_bytes\": %zu,\n", in_size);
    fprintf(report, "  \"output_bytes\": %zu,\n", out_size);
    fprintf(report, "  \"dropped\": [\"title\", \"markers\", \"provenance\"],\n");
    fprintf(report, "  \"read_ram_bytes\": %zu,\n", out_size); /* lecture zéro-copie */
    fprintf(report, "  \"chords\": %zu,\n", orphee_ChordEvent_vec_len(orphee_Score_chords(score)));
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
    rebuild_pruned(&builder, score);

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
