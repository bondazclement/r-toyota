# orphee-core — noyau C11 portable (SPEC §6).
# À M0 le noyau se limite à l'arena et aux macros de configuration : c'est le
# témoin de portabilité compilé sur gcc/clang/aarch64/arm-none-eabi en CI.

add_library(orphee_core STATIC
    src/arena.c
    src/version.c
)

target_include_directories(orphee_core PUBLIC include)
target_link_libraries(orphee_core PRIVATE orphee_warnings)

if(CMAKE_SYSTEM_NAME STREQUAL "Generic")
    target_compile_options(orphee_core PRIVATE -ffreestanding)
endif()

if(NOT CMAKE_CROSSCOMPILING)
    add_subdirectory(tests)
endif()
