# orph-compile — CLI C du format `.orph` (SPEC §5.3).
# La logique vit dans orphc_lib (testable) ; main.c n'est que le CLI.

add_library(orphc_lib STATIC
    src/compile.c
    src/decompile.c
    src/validate.c
    src/midi.c
    src/profile.c
    src/names.c
    src/util.c
    vendor/tomlc99/toml.c
)
target_include_directories(orphc_lib PUBLIC src)
target_include_directories(orphc_lib SYSTEM PRIVATE vendor/tomlc99)
target_link_libraries(orphc_lib PUBLIC orphee_contracts_c PRIVATE orphee_warnings)

# Code vendorisé : hors périmètre de notre -Werror.
set_source_files_properties(vendor/tomlc99/toml.c PROPERTIES COMPILE_OPTIONS "-w")

add_executable(orph-compile src/main.c)
target_link_libraries(orph-compile PRIVATE orphc_lib orphee_warnings)

if(NOT CMAKE_CROSSCOMPILING)
    add_executable(test_orph_compile tests/test_orph_compile.c)
    target_link_libraries(test_orph_compile PRIVATE orphc_lib orphee_warnings)
    target_compile_definitions(test_orph_compile PRIVATE
        ORPHC_FIXTURES_DIR="${CMAKE_SOURCE_DIR}/contracts/fixtures"
    )
    add_test(NAME tools.orph_compile COMMAND test_orph_compile)
endif()
