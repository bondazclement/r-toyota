#include "orphc.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int orphc_read_file(const char *path, void **out_buf, size_t *out_size, char *err, size_t errlen) {
    *out_buf = NULL;
    *out_size = 0;
    FILE *fp = fopen(path, "rb");
    if (fp == NULL) {
        snprintf(err, errlen, "impossible d'ouvrir %s en lecture", path);
        return -1;
    }
    if (fseek(fp, 0, SEEK_END) != 0) {
        goto io_error;
    }
    long len = ftell(fp);
    if (len < 0 || fseek(fp, 0, SEEK_SET) != 0) {
        goto io_error;
    }
    void *buf = malloc((size_t)len > 0 ? (size_t)len : 1);
    if (buf == NULL) {
        fclose(fp);
        snprintf(err, errlen, "mémoire insuffisante pour lire %s", path);
        return -1;
    }
    if (len > 0 && fread(buf, 1, (size_t)len, fp) != (size_t)len) {
        free(buf);
        goto io_error;
    }
    fclose(fp);
    *out_buf = buf;
    *out_size = (size_t)len;
    return 0;

io_error:
    fclose(fp);
    snprintf(err, errlen, "erreur d'E/S sur %s", path);
    return -1;
}

int orphc_write_file(const char *path, const void *buf, size_t size, char *err, size_t errlen) {
    FILE *fp = fopen(path, "wb");
    if (fp == NULL) {
        snprintf(err, errlen, "impossible d'ouvrir %s en écriture", path);
        return -1;
    }
    if (size > 0 && fwrite(buf, 1, size, fp) != size) {
        fclose(fp);
        snprintf(err, errlen, "écriture incomplète dans %s", path);
        return -1;
    }
    if (fclose(fp) != 0) {
        snprintf(err, errlen, "échec de fermeture de %s", path);
        return -1;
    }
    return 0;
}
