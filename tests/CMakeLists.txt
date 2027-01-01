find_package(Python3 COMPONENTS Interpreter)

# Verify exact source partitions with the shipped .ode files. Keep paths
# relative so they fit on a Windows command line even in a long checkout.
add_executable(ode_source_check ode_source_check.c)
target_link_libraries(ode_source_check PRIVATE xpp_ode_source)
file(GLOB_RECURSE ODE_SOURCE_MODELS RELATIVE "${PROJECT_SOURCE_DIR}" CONFIGURE_DEPENDS
     "${PROJECT_SOURCE_DIR}/engine/xppaut/ode/*.ode"
     "${PROJECT_SOURCE_DIR}/engine/xppaut/canonical/*.ode"
     "${PROJECT_SOURCE_DIR}/engine/xppaut/tstauto/*.ode"
     "${PROJECT_SOURCE_DIR}/examples/classics/*.ode")
add_test(NAME ode_source COMMAND ode_source_check ${ODE_SOURCE_MODELS}
         WORKING_DIRECTORY "${PROJECT_SOURCE_DIR}")

if(Python3_FOUND)
  # Every XPPAUT example model must give bit-identical output to the
  # unmodified XPPAUT 8.0 engine.
  add_test(NAME golden_examples
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/golden.py check
            --exe $<TARGET_FILE:xppaut-headless>)
  set_tests_properties(golden_examples PROPERTIES TIMEOUT 1800)
  add_test(NAME symplectic_headless
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/symplectic_check.py
            $<TARGET_FILE:xppaut-headless>)
  add_test(NAME gillespie_headless
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/gillespie_check.py
            $<TARGET_FILE:xppaut-headless>)
endif()

add_executable(api_smoke api_smoke.c)
target_link_libraries(api_smoke PRIVATE xppengine)

add_executable(cvode_tolerance_forms cvode_tolerance_forms.c)
target_include_directories(cvode_tolerance_forms PRIVATE ${PROJECT_SOURCE_DIR}/engine/xppaut)
target_link_libraries(cvode_tolerance_forms PRIVATE xppengine)
add_test(NAME cvode_tolerance_forms COMMAND cvode_tolerance_forms)

add_executable(output_capacity output_capacity.c)
target_link_libraries(output_capacity PRIVATE xppengine)
add_test(NAME output_capacity COMMAND output_capacity
         ${CMAKE_CURRENT_SOURCE_DIR}/models/output_capacity.ode)

add_executable(delay_workspace delay_workspace.c)
target_link_libraries(delay_workspace PRIVATE xppengine)
add_test(NAME delay_workspace COMMAND delay_workspace)

add_executable(engine_compat engine_compat.c ${PROJECT_SOURCE_DIR}/engine/api/xpp_instance.c)
target_include_directories(engine_compat PRIVATE ${PROJECT_SOURCE_DIR}/engine/api)
target_link_libraries(engine_compat PRIVATE ${CMAKE_DL_LIBS})
add_test(NAME engine_compat COMMAND engine_compat $<TARGET_FILE:xppe> 38)

if(Python3_FOUND)
  foreach(model ode/lecar ode/lorenz ode/fhn tstauto/bob)
    string(REPLACE "/" "_" name ${model})
    add_test(NAME api_${name}
      COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/api_check.py
              $<TARGET_FILE:api_smoke> $<TARGET_FILE:xppaut-headless>
              ${PROJECT_SOURCE_DIR}/engine/xppaut/${model}.ode)
  endforeach()
  add_executable(unicode_engine_files unicode_engine_files.c)
  target_link_libraries(unicode_engine_files PRIVATE xppengine)
  add_test(NAME api_unicode_set_and_table
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/unicode_engine_files.py
            $<TARGET_FILE:unicode_engine_files> ${PROJECT_SOURCE_DIR}/engine/xppaut/ode)
endif()

add_executable(auto_smoke auto_smoke.c)
target_link_libraries(auto_smoke PRIVATE xppengine)

if(Python3_FOUND)
  add_executable(auto_scope_check auto_scope_check.c)
  target_include_directories(auto_scope_check PRIVATE ${PROJECT_SOURCE_DIR}/engine/platform/embed)
  target_link_libraries(auto_scope_check PRIVATE xppengine)
  if(NOT MSVC)
    target_link_libraries(auto_scope_check PRIVATE m)
  endif()
  add_test(NAME auto_planar_scope
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/auto_scope.py
            $<TARGET_FILE:auto_scope_check> ${PROJECT_SOURCE_DIR}/engine/xppaut/ode/lecar.ode)

  # Headless AUTO: steady states of Morris-Lecar in iapp, then periodic
  # orbits from the first Hopf point.
  add_test(NAME auto_lecar_hopf
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/auto_check.py
            $<TARGET_FILE:auto_smoke>
            ${PROJECT_SOURCE_DIR}/engine/xppaut/ode/lecar.ode iapp hopf
            ${CMAKE_CURRENT_SOURCE_DIR}/golden/auto/lecar_hopf_iapp.txt)
endif()

if(TARGET xpplab)
  add_test(NAME app_keyboard COMMAND keyboard_check)
  if(UNIX AND NOT APPLE)
    set_tests_properties(app_keyboard PROPERTIES ENVIRONMENT "SDL_VIDEODRIVER=dummy")
  endif()
  # The app's plots: when they follow their data and when the user's zoom
  # holds (the decision only, from the app's headers; no window).
  add_executable(plot_view_check plot_view_check.c)
  target_include_directories(plot_view_check PRIVATE
    ${PROJECT_SOURCE_DIR}/app/src ${PROJECT_SOURCE_DIR}/engine/api
    ${PROJECT_SOURCE_DIR}/app/third_party/cimgui
    ${PROJECT_SOURCE_DIR}/app/third_party/cimplot)
  add_test(NAME app_plot_view COMMAND plot_view_check)
  add_executable(plot_cursor_check plot_cursor_check.c)
  target_include_directories(plot_cursor_check PRIVATE
    ${PROJECT_SOURCE_DIR}/app/src ${PROJECT_SOURCE_DIR}/engine/api)
  if(NOT MSVC)
    target_link_libraries(plot_cursor_check PRIVATE m)
  endif()
  add_test(NAME app_plot_cursor COMMAND plot_cursor_check)
  add_executable(phase_overlay_check phase_overlay_check.c
    ${PROJECT_SOURCE_DIR}/app/src/phase_overlay.c)
  target_include_directories(phase_overlay_check PRIVATE
    ${PROJECT_SOURCE_DIR}/app/src ${PROJECT_SOURCE_DIR}/engine/api)
  if(NOT MSVC)
    target_link_libraries(phase_overlay_check PRIVATE m)
  endif()
  add_test(NAME app_phase_overlay COMMAND phase_overlay_check)
  # The manual's inline Markdown: images are not links, italics lose their
  # asterisks (a header of the app, no window).
  add_executable(help_markup_check help_markup_check.c)
  target_include_directories(help_markup_check PRIVATE
    ${PROJECT_SOURCE_DIR}/app/src)
  add_test(NAME app_help_markup COMMAND help_markup_check
           ${PROJECT_SOURCE_DIR}/docs/manual/codim2.md)
  # Figures for papers: layout, mathtext and the four file formats.
  add_executable(fig_check fig_check.c)
  target_link_libraries(fig_check PRIVATE xpps_fig)
  add_test(NAME app_figures COMMAND fig_check ${CMAKE_CURRENT_BINARY_DIR})
  # Every formula of the pages the Help window shows is one it can typeset.
  file(GLOB HELP_PAGES ${PROJECT_SOURCE_DIR}/docs/manual/*.md
       ${PROJECT_SOURCE_DIR}/docs/reference/*.md)
  add_executable(help_math_check help_math_check.c)
  target_include_directories(help_math_check PRIVATE ${PROJECT_SOURCE_DIR}/app/src)
  target_link_libraries(help_math_check PRIVATE xpps_fig)
  add_test(NAME app_help_math COMMAND help_math_check ${HELP_PAGES})
endif()

if(Python3_FOUND AND TARGET xpplab)
  # A scripted --screenshot or --record run exits non-zero and writes
  # <file>.err when it fails, and exits 0 when it works.
  add_test(NAME app_exit_status
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/app_check.py
            $<TARGET_FILE:xpplab> ${PROJECT_SOURCE_DIR}/engine/xppaut/ode/lecar.ode)
  set_tests_properties(app_exit_status PROPERTIES TIMEOUT 120
                        SKIP_RETURN_CODE 77)
endif()

if(Python3_FOUND AND TARGET xpplab-batch)
  # xpplab-batch: XPPAUT's -silent output, and the app's commands in a file.
  # On macOS it runs from the app bundle, where it finds the engine.
  if(APPLE)
    set(XPPS_BATCH $<TARGET_BUNDLE_CONTENT_DIR:xpplab>/MacOS/xpplab-batch)
  else()
    set(XPPS_BATCH $<TARGET_FILE:xpplab-batch>)
  endif()
  add_test(NAME batch_cli
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/batch_check.py
            ${XPPS_BATCH} $<TARGET_FILE:xppaut-headless>
            ${PROJECT_SOURCE_DIR}/engine/xppaut/ode)
  set_tests_properties(batch_cli PROPERTIES TIMEOUT 600)
  add_test(NAME study_archive
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/study_check.py ${XPPS_BATCH})
  set_tests_properties(study_archive PROPERTIES TIMEOUT 300)
  add_test(NAME run_projects
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/project_check.py ${XPPS_BATCH})
  set_tests_properties(run_projects PROPERTIES TIMEOUT 300)
  add_test(NAME gillespie_batch
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/gillespie_check.py ${XPPS_BATCH})
  # The command palette: its table covers the menus and the commands, and
  # running an entry does what the menu item or command does.
  add_test(NAME palette
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/palette_check.py
            ${XPPS_BATCH} ${PROJECT_SOURCE_DIR}/engine/xppaut/ode/lecar.ode)
  set_tests_properties(palette PROPERTIES TIMEOUT 300)
  # help: every manual page is in the Help menu and opens with `help NAME`,
  # and `help` has an entry for every command of the table.
  add_test(NAME help
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/help_check.py
            ${XPPS_BATCH} ${PROJECT_SOURCE_DIR}/engine/xppaut/ode/lecar.ode)
  set_tests_properties(help PROPERTIES TIMEOUT 600)
  # doc: the reference pages open with `doc NAME`, every command has a page
  # or is listed as pending, and every page has the standard sections.
  add_test(NAME doc
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/doc_check.py
            ${XPPS_BATCH} ${PROJECT_SOURCE_DIR}/engine/xppaut/ode/lecar.ode)
  set_tests_properties(doc PROPERTIES TIMEOUT 300)
endif()

if(Python3_FOUND AND TARGET xpplab)
  # Python drives the running app through its local channel.
  add_test(NAME app_toolbox_workflow
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/toolbox_workflow.py $<TARGET_FILE:xpplab>)
  set_tests_properties(app_toolbox_workflow PROPERTIES TIMEOUT 150 SKIP_RETURN_CODE 77)
  add_test(NAME app_channel
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/channel_check.py
            $<TARGET_FILE:xpplab> ${PROJECT_SOURCE_DIR}/engine/xppaut/ode/lecar.ode)
  set_tests_properties(app_channel PROPERTIES TIMEOUT 120 SKIP_RETURN_CODE 77)
endif()

if(Python3_FOUND AND TARGET xpplab)
  # Python typed in the command window runs in its own process and drives
  # the app.
  add_test(NAME app_console
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/console_check.py
            $<TARGET_FILE:xpplab> ${PROJECT_SOURCE_DIR}/engine/xppaut/ode/lecar.ode)
  set_tests_properties(app_console PROPERTIES TIMEOUT 180 SKIP_RETURN_CODE 77)
endif()

# The stage is a regular file. Exercise an actual short write independently
# of the editor's early refusal to replace devices.
add_executable(file_write_check file_write_check.c ${PROJECT_SOURCE_DIR}/app/src/file_utf8.c)
target_include_directories(file_write_check PRIVATE
  ${PROJECT_SOURCE_DIR}/app/src ${PROJECT_SOURCE_DIR}/engine/api)
add_test(NAME file_write COMMAND file_write_check)

# The SHA-256 that checks the console's downloaded Python.
add_executable(sha256_check sha256_check.c ${PROJECT_SOURCE_DIR}/app/src/sha256.c)
target_include_directories(sha256_check PRIVATE ${PROJECT_SOURCE_DIR}/app/src)
add_test(NAME app_sha256 COMMAND sha256_check)

if(Python3_FOUND AND TARGET xpplab)
  # python fetch without the internet: an archive made by the test, with a
  # stand-in for the downloaded Python.
  add_executable(fake_python WIN32 fake_python.c)
  if(WIN32)
    target_link_libraries(fake_python PRIVATE shell32)
  endif()
  add_test(NAME app_python_fetch
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/pyfetch_check.py
            $<TARGET_FILE:xpplab> $<TARGET_FILE:fake_python>
            ${PROJECT_SOURCE_DIR}/engine/xppaut/ode/lecar.ode)
  set_tests_properties(app_python_fetch PROPERTIES TIMEOUT 400 SKIP_RETURN_CODE 77)
endif()

if(Python3_FOUND AND TARGET xpplab AND WIN32)
  # The Windows installer, if `cpack` has built it (it needs NSIS): a
  # silent install, a model opened from the installed app, a silent
  # uninstall that leaves nothing behind.
  add_test(NAME windows_installer
    COMMAND Python3::Interpreter -I ${CMAKE_CURRENT_SOURCE_DIR}/installer_check.py
            ${CMAKE_BINARY_DIR}/XPPLab-Windows-x64.exe
            ${PROJECT_SOURCE_DIR}/engine/xppaut/ode/lecar.ode)
  set_tests_properties(windows_installer PROPERTIES TIMEOUT 600 SKIP_RETURN_CODE 77)
endif()
