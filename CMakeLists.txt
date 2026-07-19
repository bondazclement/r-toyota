# Build C du monorepo : noyau, contrats (flatcc) et outils.
#
# Build natif : tout est construit, tests inclus.
# Builds croisés (aarch64 hosted, arm-none-eabi freestanding) : seul le noyau
# est construit — c'est le verrou de portabilité de la CI (SPEC §14.5).
# (Les contrats nécessitent d'exécuter flatcc, impossible en croisé ; les
# outils pour Pi seront traités en M6 avec des host-tools dédiés.)

cmake_minimum_required(VERSION 3.25)
project(orphee C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)

if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE RelWithDebInfo)
endif()

# SPEC §6.1.8 — appliqué à chaque cible du projet via orphee_warnings
# (les dépendances récupérées/vendorisées n'en héritent pas).
add_library(orphee_warnings INTERFACE)
target_compile_options(orphee_warnings INTERFACE -Wall -Wextra -Wpedantic -Werror)

enable_testing()

add_subdirectory(core)

if(NOT CMAKE_CROSSCOMPILING)
    add_subdirectory(contracts)
    add_subdirectory(tools/orph-compile)
endif()
