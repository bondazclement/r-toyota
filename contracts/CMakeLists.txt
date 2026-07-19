# Génération C des contrats via flatcc (ADR-0002).
#
# flatcc est récupéré par FetchContent (tag épinglé) ; le CLI génère les
# en-têtes zéro-copie dans ${CMAKE_BINARY_DIR}/contracts/gen/c (jamais commis).
# Les consommateurs se lient à la cible INTERFACE `orphee_contracts_c`.

include(FetchContent)

set(FLATCC_TEST OFF CACHE BOOL "" FORCE)
set(FLATCC_INSTALL OFF CACHE BOOL "" FORCE)
set(FLATCC_ALLOW_WERROR OFF CACHE BOOL "" FORCE)

FetchContent_Declare(
    flatcc
    GIT_REPOSITORY https://github.com/dvidelabs/flatcc.git
    GIT_TAG v0.6.1
    GIT_SHALLOW TRUE
)
FetchContent_MakeAvailable(flatcc)

# flatcc est compilé avec ses propres options, pas les nôtres (-Werror).
foreach(tgt flatcc flatccrt flatcc_cli)
    if(TARGET ${tgt})
        target_compile_options(${tgt} PRIVATE -Wno-error)
    endif()
endforeach()

set(ORPHEE_SCHEMAS
    common.fbs
    score.fbs
    instrument.fbs
    audio.fbs
    event.fbs
    job.fbs
    match.fbs
)

set(ORPHEE_CONTRACTS_GEN_DIR ${CMAKE_BINARY_DIR}/contracts/gen/c)
file(MAKE_DIRECTORY ${ORPHEE_CONTRACTS_GEN_DIR})

set(_schema_paths "")
set(_gen_headers "")
foreach(schema ${ORPHEE_SCHEMAS})
    list(APPEND _schema_paths ${CMAKE_CURRENT_SOURCE_DIR}/schemas/${schema})
    cmake_path(GET schema STEM _stem)
    list(APPEND _gen_headers
        ${ORPHEE_CONTRACTS_GEN_DIR}/${_stem}_reader.h
        ${ORPHEE_CONTRACTS_GEN_DIR}/${_stem}_builder.h
        ${ORPHEE_CONTRACTS_GEN_DIR}/${_stem}_verifier.h
    )
endforeach()

add_custom_command(
    OUTPUT ${_gen_headers}
    COMMAND $<TARGET_FILE:flatcc_cli> -a -o ${ORPHEE_CONTRACTS_GEN_DIR}
            -I ${CMAKE_CURRENT_SOURCE_DIR}/schemas ${_schema_paths}
    DEPENDS flatcc_cli ${_schema_paths}
    COMMENT "flatcc: génération C des contrats"
    VERBATIM
)
add_custom_target(orphee_contracts_gen DEPENDS ${_gen_headers})

add_library(orphee_contracts_c INTERFACE)
add_dependencies(orphee_contracts_c orphee_contracts_gen)
# SYSTEM : le code généré et le runtime flatcc ne passent pas sous notre -Werror.
target_include_directories(orphee_contracts_c SYSTEM INTERFACE
    ${ORPHEE_CONTRACTS_GEN_DIR}
    ${flatcc_SOURCE_DIR}/include
)
target_link_libraries(orphee_contracts_c INTERFACE flatccrt)
