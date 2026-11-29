cmake_minimum_required(VERSION 3.20)
project(XPPLabEngineProbe LANGUAGES C)

set(XPPS_BUILD_APP OFF CACHE BOOL "" FORCE)
set(XPPS_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(XPPS_BUILD_CLI OFF CACHE BOOL "" FORCE)
add_subdirectory(../.. xpplab)

add_executable(engine_probe probe.c)
target_compile_features(engine_probe PRIVATE c_std_99)

if(EMSCRIPTEN)
  # XPPAUT defines its own strupr and strlwr. Emscripten, like the MinGW
  # headers, declares functions of the same names with different signatures.
  target_compile_options(xppengine_obj PRIVATE
    "SHELL:-include ${CMAKE_CURRENT_SOURCE_DIR}/../../engine/platform/compat/win/compat.h"
    -fno-pic
    -flto
  )
  target_link_libraries(engine_probe PRIVATE "-Wl,--whole-archive" xppengine "-Wl,--no-whole-archive")
  set_target_properties(engine_probe PROPERTIES SUFFIX ".mjs")
  target_link_options(engine_probe PRIVATE
    -flto
    --no-entry
    -sMODULARIZE
    -sEXPORT_ES6
    -sENVIRONMENT=web,node
    -sEXPORTED_FUNCTIONS=_run_fixture
    -sEXPORTED_RUNTIME_METHODS=ccall,FS
    -sALLOW_MEMORY_GROWTH
    -sSTACK_SIZE=4194304
  )
else()
  target_link_libraries(engine_probe PRIVATE xppengine)
endif()
