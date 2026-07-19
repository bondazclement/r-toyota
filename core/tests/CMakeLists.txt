add_executable(test_arena test_arena.c)
target_link_libraries(test_arena PRIVATE orphee_core orphee_warnings)
add_test(NAME core.arena COMMAND test_arena)
