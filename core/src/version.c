#include "orphee/orphee.h"

#define ORPHEE_STR2(x) #x
#define ORPHEE_STR(x)  ORPHEE_STR2(x)

const char *orphee_version(void) {
    return ORPHEE_STR(ORPHEE_VERSION_MAJOR) "." ORPHEE_STR(ORPHEE_VERSION_MINOR) "." ORPHEE_STR(
        ORPHEE_VERSION_PATCH);
}
