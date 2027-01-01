# XPP Lab desktop application: C on top of Dear ImGui (through cimgui),
# ImPlot (through cimplot) and SDL3.

enable_language(CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# SDL3 from the system, or built from source when XPPS_FETCH_SDL3 is on
# (for systems that do not package SDL3 yet).
find_package(SDL3 CONFIG QUIET)
if(NOT SDL3_FOUND)
  include(FetchContent)
  set(SDL_SHARED ON CACHE BOOL "" FORCE)
  set(SDL_STATIC OFF CACHE BOOL "" FORCE)
  set(SDL_TEST_LIBRARY OFF CACHE BOOL "" FORCE)
  FetchContent_Declare(SDL3
    GIT_REPOSITORY https://github.com/libsdl-org/SDL.git
    GIT_TAG release-3.4.22 # ImGui 1.93's SDL3 backends need SDL 3.4
    GIT_SHALLOW TRUE)
  FetchContent_MakeAvailable(SDL3)
endif()

set(TP ${CMAKE_CURRENT_SOURCE_DIR}/third_party)

# Dear ImGui, ImPlot and their C bindings, as one static library.
add_library(xpps_gui STATIC
  ${TP}/imgui/imgui.cpp
  ${TP}/imgui/imgui_draw.cpp
  ${TP}/imgui/imgui_tables.cpp
  ${TP}/imgui/imgui_widgets.cpp
  ${TP}/imgui/imgui_demo.cpp
  ${TP}/imgui/backends/imgui_impl_sdl3.cpp
  ${TP}/imgui/backends/imgui_impl_sdlrenderer3.cpp
  ${TP}/implot/implot.cpp
  ${TP}/implot/implot_items.cpp
  ${TP}/implot/implot_demo.cpp
  ${TP}/cimgui/cimgui.cpp
  ${TP}/cimplot/cimplot.cpp
  src/gui_backend.cpp
)
target_include_directories(xpps_gui PUBLIC
  ${TP} ${TP}/imgui ${TP}/imgui/backends ${TP}/implot ${TP}/cimgui ${TP}/cimplot)
target_link_libraries(xpps_gui PUBLIC SDL3::SDL3)
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(xpps_gui PRIVATE -w)
endif()

# Fonts and documentation are embedded in the executable.
set(GEN ${CMAKE_CURRENT_BINARY_DIR}/generated)
file(MAKE_DIRECTORY ${GEN})
function(embed_file input symbol output)
  # Re-run CMake when the file changes, so an edited page reaches the app.
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${input})
  file(READ ${input} hex HEX)
  string(LENGTH "${hex}" hexlen)
  math(EXPR len "${hexlen} / 2")
  string(REGEX REPLACE "([0-9a-f][0-9a-f])" "0x\\1," bytes "${hex}")
  # Preserve the timestamp of every unchanged page, font and icon. A
  # configure triggered by editing one page must not rebuild them all.
  file(CONFIGURE OUTPUT "${output}" CONTENT [=[/* Generated from @input@. */
const unsigned char @symbol@[] = {@bytes@ 0};
const unsigned int @symbol@_size = @len@;
]=] @ONLY)
endfunction()
embed_file(${TP}/imgui/fonts/Roboto-Medium.ttf font_roboto ${GEN}/font_roboto.c)
embed_file(${TP}/imgui/fonts/Cousine-Regular.ttf font_cousine ${GEN}/font_cousine.c)
# The figures' fonts, matplotlib's (third_party/fonts, with their licences).
embed_file(${TP}/fonts/DejaVuSans.ttf font_dejavu ${GEN}/font_dejavu.c)
embed_file(${TP}/fonts/DejaVuSans-Oblique.ttf font_dejavu_it ${GEN}/font_dejavu_it.c)
embed_file(${TP}/fonts/STIXGeneral.ttf font_stix ${GEN}/font_stix.c)
embed_file(${TP}/fonts/STIXGeneralItalic.ttf font_stix_it ${GEN}/font_stix_it.c)

# Figures for papers (fig.h): layout, text, PNG, PDF, SVG, EPS. No SDL, so
# tests/fig_check.c can use it alone.
add_library(xpps_fig STATIC
  src/fig_font.c src/fig_draw.c src/fig_out.c src/fig_stb.c src/file_utf8.c
  ${GEN}/font_dejavu.c ${GEN}/font_dejavu_it.c ${GEN}/font_stix.c ${GEN}/font_stix_it.c)
target_include_directories(xpps_fig PUBLIC src ${TP} ${TP}/imgui PRIVATE ${PROJECT_SOURCE_DIR}/engine/api)
if(NOT WIN32)
  target_link_libraries(xpps_fig PUBLIC m)
endif()

# The desktop Help pages, opened by `doc NAME`. A page is found by its
# file name, so the folders must not share one.
set(DOC_SOURCES "")
set(DOC_TABLE "")
set(DOC_DECLS "")
set(DOC_STEMS "")
foreach(dir manual reference learn/es)
  if(dir STREQUAL "learn/es")
    # This lesson also works offline in the native Markdown viewer.
    set(DOC_PAGES ${PROJECT_SOURCE_DIR}/docs/learn/es/neurociencia.md)
  else()
    file(GLOB DOC_PAGES CONFIGURE_DEPENDS ${PROJECT_SOURCE_DIR}/docs/${dir}/*.md)
  endif()
  foreach(page ${DOC_PAGES})
    get_filename_component(stem ${page} NAME_WE)
    if(stem IN_LIST DOC_STEMS)
      message(FATAL_ERROR "Two desktop Help pages have the name ${stem}.md")
    endif()
    list(APPEND DOC_STEMS ${stem})
    string(MAKE_C_IDENTIFIER "doc_${stem}" sym)
    embed_file(${page} ${sym} ${GEN}/${sym}.c)
    list(APPEND DOC_SOURCES ${GEN}/${sym}.c)
    string(APPEND DOC_DECLS "extern const unsigned char ${sym}[];\n")
    string(APPEND DOC_TABLE "  {\"${stem}\", \"${dir}\", (const char *)${sym}},\n")
  endforeach()
endforeach()
# The website and the Help menu share this release history.
embed_file(${PROJECT_SOURCE_DIR}/docs/whats-new.md doc_whats_new ${GEN}/doc_whats_new.c)
list(APPEND DOC_SOURCES ${GEN}/doc_whats_new.c)
string(APPEND DOC_DECLS "extern const unsigned char doc_whats_new[];\n")
string(APPEND DOC_TABLE "  {\"whats-new\", \"\", (const char *)doc_whats_new},\n")
file(CONFIGURE OUTPUT "${GEN}/docs_index.c" CONTENT [=[/* Generated: the embedded manual pages. */
#include "docs.h"
@DOC_DECLS@const doc_page doc_pages[] = {
@DOC_TABLE@  {0, 0, 0}};
]=] @ONLY)
# Both executables present the same manual. Compile each embedded page once.
add_library(xpps_help STATIC ${GEN}/docs_index.c ${DOC_SOURCES})
target_include_directories(xpps_help PRIVATE src)

embed_file(${CMAKE_CURRENT_SOURCE_DIR}/resources/icon_rgba.bin icon_rgba ${GEN}/icon_rgba.c)

set(APP_SOURCES
  src/main.c
  src/app.c src/auto_view.c
  src/run_report.c
  src/phase_overlay.c
  src/app_analysis.c
  src/app_builder.c
  src/app_kinescope.c
  src/app_notes.c
  src/echo.c
  src/commands.c
  src/actions.c
  src/ui_palette.c
  src/docs.c
  src/ui_common.c
  src/ui_keyboard.c
  src/ui_menu.c
  src/ui_workspace.c
  src/ui_range.c
  src/ui_editor.c
  src/ui_plots.c
  src/ui_notes.c
  src/ui_auto.c
  src/ui_console.c
  src/ui_help.c
  src/ui_browser.c
  src/ui_data.c
  src/ui_analysis.c
  src/ui_toolboxes.c
    src/ui_rust_experiment.c src/rust_native.c
  src/ui_view3d.c
  src/ui_animator.c
  src/ui_kinescope.c
  src/export.c
  src/app_figure.c
  src/ui_figure.c
  src/channel.c
  src/pyconsole.c src/python_env.c src/study.c src/ui_study.c src/project.c
  src/pyfetch.c
  src/sbml_import.c
  src/update_check.c
  src/sha256.c
  ${GEN}/font_roboto.c
  ${GEN}/font_cousine.c
  ${GEN}/icon_rgba.c
  ${PROJECT_SOURCE_DIR}/engine/api/xpp_instance.c
)
if(WIN32)
  enable_language(RC)
  list(APPEND APP_SOURCES src/update_handoff.c)
  file(CONFIGURE OUTPUT "${GEN}/xpplab_version.h" CONTENT [=[
#define XPPS_RC_VERSION @PROJECT_VERSION_MAJOR@,@PROJECT_VERSION_MINOR@,@PROJECT_VERSION_PATCH@,0
#define XPPS_RC_VERSION_STRING "@PROJECT_VERSION@"
]=] @ONLY)
  list(APPEND APP_SOURCES resources/xpplab.rc)
  set_source_files_properties(resources/xpplab.rc PROPERTIES OBJECT_DEPENDS
    "${CMAKE_CURRENT_SOURCE_DIR}/resources/xpplab.manifest;${CMAKE_CURRENT_SOURCE_DIR}/resources/icon.ico;${GEN}/xpplab_version.h")
endif()
if(APPLE)
  set(MACOSX_BUNDLE_ICON_FILE icon.icns)
  set_source_files_properties(resources/icon.icns PROPERTIES
    MACOSX_PACKAGE_LOCATION Resources)
  list(APPEND APP_SOURCES resources/icon.icns)
endif()

add_executable(xpplab WIN32 MACOSX_BUNDLE ${APP_SOURCES})
set_target_properties(xpplab PROPERTIES
  OUTPUT_NAME "xpplab"
  MACOSX_BUNDLE_BUNDLE_NAME "XPP Lab"
  MACOSX_BUNDLE_GUI_IDENTIFIER "org.xpplab.app"
  MACOSX_BUNDLE_SHORT_VERSION_STRING "${PROJECT_VERSION}"
  MACOSX_BUNDLE_BUNDLE_VERSION "${PROJECT_VERSION}"
  MACOSX_BUNDLE_INFO_PLIST "${CMAKE_CURRENT_SOURCE_DIR}/resources/Info.plist.in"
  INSTALL_RPATH "$ORIGIN"
  BUILD_RPATH "$ORIGIN")
target_include_directories(xpplab PRIVATE src ${PROJECT_SOURCE_DIR}/engine/api ${PROJECT_SOURCE_DIR}/engine/source ${TP})
target_link_libraries(xpplab PRIVATE xpps_gui xpps_fig xpps_help SDL3::SDL3)

if(XPPS_BUILD_TESTS)
  add_executable(keyboard_check ${PROJECT_SOURCE_DIR}/tests/keyboard_check.c src/ui_keyboard.c)
  target_include_directories(keyboard_check PRIVATE src ${PROJECT_SOURCE_DIR}/engine/api)
  target_link_libraries(keyboard_check PRIVATE xpps_gui)
endif()
if(WIN32)
  target_link_libraries(xpplab PRIVATE ws2_32) # the local channel's socket
  target_include_directories(xpplab PRIVATE "$<$<COMPILE_LANGUAGE:RC>:${GEN}>")
  # GNU windres runs its adjacent gcc through cmd.exe without quoting the
  # tool path. Use the same compiler by name when MinGW lives under a path
  # with spaces and that toolchain is on PATH. An explicit preprocessor also
  # requires spelling out windres' usual preprocessor switches.
  if(MINGW AND CMAKE_RC_COMPILER MATCHES " .*windres(\\.exe)?$")
    get_filename_component(rc_driver "${CMAKE_C_COMPILER}" NAME)
    unset(rc_driver_path CACHE)
    find_program(rc_driver_path NAMES "${rc_driver}" PATHS ENV PATH NO_DEFAULT_PATH)
    if(rc_driver_path)
      file(REAL_PATH "${CMAKE_C_COMPILER}" compiler_path)
      file(REAL_PATH "${rc_driver_path}" driver_path)
      if(compiler_path STREQUAL driver_path)
        # CMake normally forwards only -D and -I options to the RC compiler.
        set(CMAKE_RC_FLAG_REGEX "^[-/](D|I|-preprocessor(-arg)?=)")
        target_compile_options(xpplab PRIVATE
          "$<$<COMPILE_LANGUAGE:RC>:--preprocessor=${rc_driver};--preprocessor-arg=-E;--preprocessor-arg=-xc;--preprocessor-arg=-DRC_INVOKED>")
      endif()
    endif()
  endif()
endif()
if(NOT WIN32)
  target_link_libraries(xpplab PRIVATE ${CMAKE_DL_LIBS} m)
endif()
if(MINGW)
  # No MinGW runtime DLLs (libgcc, libstdc++, winpthread) at run time.
  target_link_options(xpplab PRIVATE -static)
endif()
add_dependencies(xpplab xppe)
target_compile_definitions(xpplab PRIVATE
  XPPS_VERSION="${PROJECT_VERSION}")

# xpplab-batch: the app's commands without a window (XPPAUT's -silent). It
# is a console program, so that shells wait for it and show its output, and
# it shares the app's core: the commands, the echo, the exports.
add_executable(xpplab-batch
  src/batch.c src/python_env.c src/study.c src/project.c src/sha256.c
  src/rust_native.c src/app.c src/auto_view.c src/run_report.c
  src/app_analysis.c src/app_builder.c src/app_kinescope.c src/app_notes.c src/echo.c
  src/commands.c src/actions.c src/export.c src/app_figure.c src/docs.c
  ${PROJECT_SOURCE_DIR}/engine/api/xpp_instance.c)
target_include_directories(xpplab-batch PRIVATE src ${PROJECT_SOURCE_DIR}/engine/api ${TP})
target_link_libraries(xpplab-batch PRIVATE xpps_fig xpps_help SDL3::SDL3)
if(NOT WIN32)
  target_link_libraries(xpplab-batch PRIVATE ${CMAKE_DL_LIBS} m)
endif()
if(MINGW)
  target_link_options(xpplab-batch PRIVATE -static)
endif()
set_target_properties(xpplab-batch PROPERTIES INSTALL_RPATH "$ORIGIN" BUILD_RPATH "$ORIGIN")
target_compile_definitions(xpplab-batch PRIVATE XPPS_VERSION="${PROJECT_VERSION}")
# It finds the engine and the examples where the app does: built after it,
# and on macOS copied into the bundle beside the app's executable.
add_dependencies(xpplab-batch xpplab)
if(APPLE)
  add_custom_command(TARGET xpplab-batch POST_BUILD
    COMMAND ${CMAKE_COMMAND} -E copy_if_different $<TARGET_FILE:xpplab-batch>
            $<TARGET_BUNDLE_CONTENT_DIR:xpplab>/MacOS/)
endif()

# The engine library and the example models go where SDL_GetBasePath()
# points: next to the executable, or Contents/Resources in a macOS bundle.
if(APPLE)
  set(APP_DATA_DIR $<TARGET_BUNDLE_CONTENT_DIR:xpplab>/Resources)
else()
  set(APP_DATA_DIR $<TARGET_FILE_DIR:xpplab>)
endif()
# A target of its own, run on every build: as the app's POST_BUILD step it
# ran only when the app was linked again, so a change to the engine alone
# left the app, and xpplab-batch, running the old copy of the engine.
add_custom_target(xpplab-data ALL
  COMMAND ${CMAKE_COMMAND} -E make_directory ${APP_DATA_DIR}
  COMMAND ${CMAKE_COMMAND} -E copy_if_different $<TARGET_FILE:xppe> ${APP_DATA_DIR}
  COMMAND ${CMAKE_COMMAND} -E copy_if_different $<TARGET_FILE:SDL3::SDL3>
          $<TARGET_FILE_DIR:xpplab>
  COMMAND ${CMAKE_COMMAND} -E copy_directory
          ${PROJECT_SOURCE_DIR}/engine/xppaut/ode ${APP_DATA_DIR}/examples
  # The classic models (Lorenz, van der Pol, ...), shown first in Models
  COMMAND ${CMAKE_COMMAND} -E copy_directory
          ${PROJECT_SOURCE_DIR}/examples/classics ${APP_DATA_DIR}/examples/classics
  # The xpplab package, for the console's Python (pyconsole.c)
  COMMAND ${CMAKE_COMMAND} -E copy_directory
          ${PROJECT_SOURCE_DIR}/python/src/xpplab ${APP_DATA_DIR}/python/xpplab
  VERBATIM)
add_dependencies(xpplab-data xpplab xppe)
add_dependencies(xpplab-batch xpplab-data)
if(MINGW)
  # SDL3 from MSYS2 needs its libiconv-2.dll. Found on the PATH instead, it
  # can be another build (Git for Windows has one, made for another C
  # runtime), and then SDL cuts the command lines of the processes the app
  # starts short. The packages bundle it too (below).
  get_filename_component(XPPS_ICONV_DIR ${CMAKE_C_COMPILER} DIRECTORY)
  if(EXISTS ${XPPS_ICONV_DIR}/libiconv-2.dll)
    add_custom_command(TARGET xpplab POST_BUILD
      COMMAND ${CMAKE_COMMAND} -E copy_if_different ${XPPS_ICONV_DIR}/libiconv-2.dll
              $<TARGET_FILE_DIR:xpplab>)
  endif()
endif()

# Install a self-contained folder (or bundle) and package it with CPack.
# Every package carries the licences: XPP Lab's, and the notices and
# texts for the parts by others (THIRD-PARTY-NOTICES.md).
set(XPPS_LICENCE_FILES ${PROJECT_SOURCE_DIR}/LICENSE
    ${PROJECT_SOURCE_DIR}/THIRD-PARTY-NOTICES.md)
if(APPLE)
  install(TARGETS xpplab BUNDLE DESTINATION . COMPONENT app)
  # In the disk image beside the app, and inside the app itself.
  install(FILES ${XPPS_LICENCE_FILES} DESTINATION . COMPONENT app)
  install(DIRECTORY ${PROJECT_SOURCE_DIR}/licenses DESTINATION . COMPONENT app)
  install(FILES ${XPPS_LICENCE_FILES}
          DESTINATION xpplab.app/Contents/Resources COMPONENT app)
  install(DIRECTORY ${PROJECT_SOURCE_DIR}/licenses
          DESTINATION xpplab.app/Contents/Resources COMPONENT app)
  # Copy SDL3 into the bundle and point the executable at it, then sign the
  # result ad hoc (Apple Silicon refuses to run modified unsigned code).
  # First drop the build leftovers among XPPAUT's examples (see below).
  install(CODE [[
    include(BundleUtilities)
    set(app "${CMAKE_INSTALL_PREFIX}/xpplab.app")
    file(GLOB junk "${app}/Contents/Resources/examples/*~"
         "${app}/Contents/Resources/examples/*.o" "${app}/Contents/Resources/examples/*.so"
         "${app}/Contents/Resources/examples/*.bak" "${app}/Contents/Resources/examples/a.out")
    if(junk)
      file(REMOVE ${junk})
    endif()
    fixup_bundle("${app}" "" "")
    execute_process(COMMAND codesign --force --deep --sign - "${app}")
  ]] COMPONENT app)
else()
  install(TARGETS xpplab xpplab-batch RUNTIME DESTINATION . COMPONENT app)
  if(WIN32 AND XPPS_BUILD_WINDOWS_UPDATER)
    find_program(XPPS_GO go REQUIRED)
    set(updater_source ${PROJECT_SOURCE_DIR}/updater)
    set(updater_exe ${CMAKE_CURRENT_BINARY_DIR}/xpplab-update.exe)
    file(GLOB updater_go CONFIGURE_DEPENDS "${updater_source}/*.go")
    add_custom_command(OUTPUT "${updater_exe}"
      COMMAND "${CMAKE_COMMAND}" -E env GOOS=windows GOARCH=amd64 CGO_ENABLED=0
              "${XPPS_GO}" build -trimpath -o "${updater_exe}" .
      WORKING_DIRECTORY "${updater_source}"
      DEPENDS ${updater_go} "${updater_source}/go.mod" "${updater_source}/go.sum"
              "${updater_source}/trust/production-root.json"
      VERBATIM)
    add_custom_target(xpplab-update-helper DEPENDS "${updater_exe}")
    add_dependencies(xpplab xpplab-update-helper)
    install(PROGRAMS "${updater_exe}" DESTINATION . COMPONENT app)
  endif()
  install(FILES $<TARGET_FILE:xppe> DESTINATION . COMPONENT app)
  if(WIN32)
    install(FILES $<TARGET_FILE:SDL3::SDL3> DESTINATION . COMPONENT app)
  elseif(TARGET SDL3-shared)
    # SDL3 built here (XPPS_FETCH_SDL3): install it with its soname links.
    install(TARGETS SDL3-shared LIBRARY DESTINATION . NAMELINK_SKIP COMPONENT app)
  else()
    install(IMPORTED_RUNTIME_ARTIFACTS SDL3::SDL3 LIBRARY DESTINATION .
            COMPONENT app)
  endif()
  # XPPAUT's examples, without the compiled files that upstream's tree has
  # among them (shared objects of its C examples).
  install(DIRECTORY ${PROJECT_SOURCE_DIR}/engine/xppaut/ode/ DESTINATION examples
          COMPONENT app
          PATTERN "*~" EXCLUDE PATTERN "*.o" EXCLUDE PATTERN "*.so" EXCLUDE
          PATTERN "*.bak" EXCLUDE PATTERN "a.out" EXCLUDE)
  install(DIRECTORY ${PROJECT_SOURCE_DIR}/examples/classics/
          DESTINATION examples/classics COMPONENT app)
  # The xpplab package beside the app, for the console's Python.
  install(DIRECTORY ${PROJECT_SOURCE_DIR}/python/src/xpplab DESTINATION python
          COMPONENT app PATTERN "__pycache__" EXCLUDE)
  install(FILES ${XPPS_LICENCE_FILES} ${PROJECT_SOURCE_DIR}/README.md
          DESTINATION . COMPONENT app)
  install(DIRECTORY ${PROJECT_SOURCE_DIR}/licenses DESTINATION . COMPONENT app)
endif()
if(MINGW)
  # Copy the DLLs the packaged binaries need (e.g. SDL3's own dependencies
  # from MSYS2), but none of Windows' own.
  get_filename_component(XPPS_MINGW_BIN ${CMAKE_C_COMPILER} DIRECTORY)
  install(CODE "set(XPPS_MINGW_BIN \"${XPPS_MINGW_BIN}\")" COMPONENT app)
  install(CODE [[
    file(GET_RUNTIME_DEPENDENCIES
      EXECUTABLES "${CMAKE_INSTALL_PREFIX}/xpplab.exe" "${CMAKE_INSTALL_PREFIX}/xpplab-batch.exe"
      LIBRARIES "${CMAKE_INSTALL_PREFIX}/SDL3.dll" "${CMAKE_INSTALL_PREFIX}/libxppe.dll"
      DIRECTORIES "${XPPS_MINGW_BIN}"
      PRE_EXCLUDE_REGEXES "^api-ms-" "^ext-ms-"
      POST_EXCLUDE_REGEXES "[Ss][Yy][Ss][Tt][Ee][Mm]32" "[Ww][Ii][Nn][Dd][Oo][Ww][Ss]"
      RESOLVED_DEPENDENCIES_VAR deps
      UNRESOLVED_DEPENDENCIES_VAR missing)
    foreach(d IN LISTS deps)
      get_filename_component(name "${d}" NAME)
      if(NOT EXISTS "${CMAKE_INSTALL_PREFIX}/${name}")
        message(STATUS "Bundling ${name}")
        file(INSTALL "${d}" DESTINATION "${CMAKE_INSTALL_PREFIX}")
      endif()
    endforeach()
  ]] COMPONENT app)
endif()
