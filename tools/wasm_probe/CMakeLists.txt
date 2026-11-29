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

  add_executable(xppaut_node ../../cli/xppaut_headless.c)
  target_link_libraries(xppaut_node PRIVATE "-Wl,--whole-archive" xppengine "-Wl,--no-whole-archive")
  set_target_properties(xppaut_node PROPERTIES SUFFIX ".mjs")
  target_link_options(xppaut_node PRIVATE
    -flto
    -sMODULARIZE
    -sEXPORT_ES6
    -sENVIRONMENT=node
    -sEXPORTED_RUNTIME_METHODS=callMain,FS
    -sALLOW_MEMORY_GROWTH
    -sSTACK_SIZE=4194304
  )
  configure_file(xppaut-node xppaut-node COPYONLY)
  configure_file(xppaut-node.mjs xppaut-node.mjs COPYONLY)
  file(CHMOD "${CMAKE_CURRENT_BINARY_DIR}/xppaut-node"
    PERMISSIONS OWNER_READ OWNER_WRITE OWNER_EXECUTE GROUP_READ GROUP_EXECUTE WORLD_READ WORLD_EXECUTE)
else()
  target_link_libraries(engine_probe PRIVATE xppengine)
endif()
