cmake_minimum_required(VERSION 3.20)
project(XPPLabEngineProbe LANGUAGES C)

set(XPPS_BUILD_APP OFF CACHE BOOL "" FORCE)
set(XPPS_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(XPPS_BUILD_CLI OFF CACHE BOOL "" FORCE)
add_subdirectory(../.. xpplab)

add_executable(engine_probe probe.c)
target_compile_features(engine_probe PRIVATE c_std_99)

add_executable(auto_probe EXCLUDE_FROM_ALL ../../tests/auto_smoke.c)
target_compile_features(auto_probe PRIVATE c_std_99)

if(EMSCRIPTEN)
  # XPPAUT defines its own strupr and strlwr. Emscripten, like the MinGW
  # headers, declares functions of the same names with different signatures.
  target_compile_options(xppengine_obj PRIVATE
    "SHELL:-include \"${CMAKE_CURRENT_SOURCE_DIR}/../../engine/platform/compat/win/compat.h\""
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
    # Stateful seed qualification uses the probe only, never the public lab.
    -sEXPORTED_FUNCTIONS=_run_fixture,_xppe_load,_xppe_set,_xppe_apply_set,_xppe_run,_xppe_column,_xppe_error,_xppe_get,_malloc,_free
    -sEXPORTED_RUNTIME_METHODS=ccall,FS,HEAPF64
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

  add_executable(lab_engine probe.c)
  target_link_libraries(lab_engine PRIVATE "-Wl,--whole-archive" xppengine "-Wl,--no-whole-archive")
  set_target_properties(lab_engine PROPERTIES SUFFIX ".mjs")
  target_link_options(lab_engine PRIVATE
    -flto
    --no-entry
    -sMODULARIZE
    -sEXPORT_ES6
    -sENVIRONMENT=worker
    -sEXPORTED_FUNCTIONS=_xppe_load,_xppe_set_number,_xppe_run,_xppe_run_diagnostics,_xppe_rhs,_xppe_nullcline,_xppe_equilibrium,_xppe_equilibrium_check,_xppe_manifold_count,_xppe_manifold,_xppe_api_version,_xppe_rows,_xppe_column,_xppe_halt_flag,_xppe_error,_xppe_count,_xppe_name,_xppe_get,_malloc,_free
    -sEXPORTED_RUNTIME_METHODS=ccall,FS,HEAPF64,HEAPF32,HEAP32
    -sALLOW_MEMORY_GROWTH
    -sMAXIMUM_MEMORY=134217728
    -sSTACK_SIZE=4194304
  )

  # These two fixed teaching examples also exercise the native saddle API.
  foreach(fixture IN ITEMS tilted_saddle flip_saddle)
    set(model "${CMAKE_CURRENT_SOURCE_DIR}/../../tests/models/${fixture}.ode")
    set_property(TARGET lab_engine APPEND PROPERTY LINK_DEPENDS "${model}")
    target_link_options(lab_engine PRIVATE "SHELL:--embed-file \"${model}@/${fixture}.ode\"")
  endforeach()

  # A separate, lazy-loaded worker carries only the eight qualified models.
  # Embed their canonical sources so a lesson and its download use identical bytes.
  add_executable(lab_auto EXCLUDE_FROM_ALL lab_auto.c)
  target_link_libraries(lab_auto PRIVATE "-Wl,--whole-archive" xppengine "-Wl,--no-whole-archive")
  set_target_properties(lab_auto PROPERTIES SUFFIX ".mjs")
  target_link_options(lab_auto PRIVATE
    -flto --no-entry -sMODULARIZE -sEXPORT_ES6 -sENVIRONMENT=worker
    -sEXPORTED_FUNCTIONS=_lab_auto_point,_xppe_api_version,_xppe_set_option,_xppe_run,_xppe_run_diagnostics,_xppe_auto_seed,_xppe_load,_xppe_apply_set,_xppe_auto_set_workdir,_xppe_auto_set,_xppe_auto_get,_xppe_auto_parameters,_xppe_equilibrium,_xppe_rhs,_xppe_set_number,_xppe_count,_xppe_name,_xppe_get,_xppe_auto_run,_xppe_auto_termination,_xppe_auto_point_termination,_xppe_auto_point_stability,_xppe_auto_grab,_xppe_auto_count,_xppe_auto_point_data,_xppe_auto_orbit,_xppe_rows,_xppe_column,_xppe_error,_malloc,_free
    -sEXPORTED_RUNTIME_METHODS=ccall,FS,HEAPF64
    -sALLOW_MEMORY_GROWTH -sMAXIMUM_MEMORY=134217728 -sSTACK_SIZE=4194304
  )
  foreach(fixture IN ITEMS saddle_node hopf period_doubling torus lecar wilson_cowan vanderpol sheared)
    if(fixture STREQUAL "wilson_cowan" OR fixture STREQUAL "vanderpol")
      set(model "${CMAKE_CURRENT_SOURCE_DIR}/../../examples/classics/${fixture}.ode")
    elseif(fixture STREQUAL "sheared")
      set(model "${CMAKE_CURRENT_SOURCE_DIR}/../../examples/studies/sheared-floquet/sheared.ode")
    elseif(fixture STREQUAL "lecar")
      set(model "${CMAKE_CURRENT_SOURCE_DIR}/../../engine/xppaut/ode/lecar.ode")
    else()
      set(model "${CMAKE_CURRENT_SOURCE_DIR}/fixtures/${fixture}.ode")
    endif()
    set_property(TARGET lab_auto APPEND PROPERTY LINK_DEPENDS "${model}")
    target_link_options(lab_auto PRIVATE "SHELL:--embed-file \"${model}@/${fixture}.ode\"")
  endforeach()

  target_link_libraries(auto_probe PRIVATE "-Wl,--whole-archive" xppengine "-Wl,--no-whole-archive")
  set_target_properties(auto_probe PROPERTIES SUFFIX ".mjs")
  target_link_options(auto_probe PRIVATE
    -flto
    -sMODULARIZE
    -sEXPORT_ES6
    -sENVIRONMENT=node,worker
    -sEXPORTED_RUNTIME_METHODS=callMain,FS,HEAPU8
    -sALLOW_MEMORY_GROWTH
    -sMAXIMUM_MEMORY=134217728
    -sSTACK_SIZE=4194304
  )
else()
  target_link_libraries(engine_probe PRIVATE xppengine)
  target_link_libraries(auto_probe PRIVATE xppengine)
endif()
