cmake_minimum_required(VERSION 3.20)
project(XPPLab VERSION 0.3.0 LANGUAGES C)

set(CMAKE_C_STANDARD 99)
set(CMAKE_C_EXTENSIONS ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

option(XPPS_BUILD_CLI "Build the command-line tools" ON)
option(XPPS_BUILD_TESTS "Build the regression tests" ON)
option(XPPS_BUILD_APP "Build the desktop application (needs SDL3)" ON)
option(XPPS_FETCH_SDL3 "Build SDL3 from source if it is not installed" OFF)
option(XPPS_INSTALLER_TEST_FAULTS "Build Windows installer fault hooks for acceptance tests" OFF)
option(XPPS_BUILD_WINDOWS_UPDATER "Build the Windows authenticated discovery helper (requires Go)" OFF)

add_subdirectory(engine)
if(XPPS_BUILD_CLI)
  add_subdirectory(cli)
endif()
if(XPPS_BUILD_APP)
  find_package(SDL3 CONFIG QUIET)
  if(SDL3_FOUND OR XPPS_FETCH_SDL3)
    add_subdirectory(app)
  else()
    message(STATUS "SDL3 not found: the desktop application is not built "
                   "(set XPPS_FETCH_SDL3=ON to build SDL3 from source)")
  endif()
endif()
if(XPPS_BUILD_TESTS)
  enable_testing()
  add_subdirectory(tests)
endif()

# Packages: a portable zip on Windows, a disk image on macOS, a tarball on
# Linux, each with the desktop app, the engine and the example models.
set(CPACK_PACKAGE_NAME "XPPLab")
set(CPACK_PACKAGE_VENDOR "XPP Lab contributors")
set(CPACK_PACKAGE_DESCRIPTION_SUMMARY "XPPAUT's engine with a modern interface")
set(CPACK_PACKAGE_VERSION ${PROJECT_VERSION})
set(CPACK_RESOURCE_FILE_LICENSE ${PROJECT_SOURCE_DIR}/LICENSE)
set(CPACK_COMPONENTS_ALL app)
set(CPACK_ARCHIVE_COMPONENT_INSTALL OFF)
if(WIN32)
  set(CPACK_GENERATOR ZIP)
  # The installer (per user, no administrator rights) beside the zip, when
  # NSIS is installed. Its script is packaging/nsis/NSIS.template.in.
  find_program(XPPS_MAKENSIS makensis
    PATHS "[HKEY_LOCAL_MACHINE\\SOFTWARE\\NSIS]" "$ENV{ProgramFiles}/NSIS"
          "$ENV{ProgramFiles\(x86\)}/NSIS")
  if(XPPS_MAKENSIS)
    list(APPEND CPACK_GENERATOR NSIS)
    set(CPACK_MODULE_PATH ${PROJECT_SOURCE_DIR}/packaging/nsis)
    set(CPACK_PRE_BUILD_SCRIPTS "${CPACK_MODULE_PATH}/payload-checks.cmake")
    set(CPACK_XPPS_TEST_FAULTS "${XPPS_INSTALLER_TEST_FAULTS}")
    # Stage only the desktop component at the root of both packages.
    unset(CPACK_COMPONENTS_ALL)
    set(CPACK_MONOLITHIC_INSTALL ON)
    set(CPACK_INSTALL_CMAKE_PROJECTS "${PROJECT_BINARY_DIR};${PROJECT_NAME};app;/")
    set(CPACK_XPPS_ICON ${PROJECT_SOURCE_DIR}/app/resources/icon.ico)
    set(CPACK_NSIS_PACKAGE_NAME "XPP Lab")
    set(CPACK_NSIS_DISPLAY_NAME "XPP Lab")
    set(CPACK_PACKAGE_INSTALL_DIRECTORY "XPP Lab")
    set(CPACK_PACKAGE_INSTALL_REGISTRY_KEY "XPPLab")
    set(CPACK_NSIS_UNINSTALL_NAME "Uninstall")
  else()
    message(STATUS "makensis not found: no Windows installer, only the zip")
  endif()
elseif(APPLE)
  set(CPACK_GENERATOR DragNDrop)
  set(CPACK_DMG_VOLUME_NAME "XPP Lab")
  # The GPL needs no click-through agreement; without this, opening the
  # .dmg shows the licence and asks the user to accept it.
  set(CPACK_DMG_SLA_USE_RESOURCE_FILE_LICENSE OFF)
else()
  set(CPACK_GENERATOR TGZ)
endif()
# The same names in every release, so that the README can link to
# releases/latest/download/<name> and the links never break.
if(WIN32)
  set(XPPS_PACKAGE_OS "Windows-x64")
elseif(APPLE)
  set(XPPS_PACKAGE_OS "macOS")           # universal in release builds
else()
  set(XPPS_PACKAGE_OS "Linux-${CMAKE_SYSTEM_PROCESSOR}")
endif()
set(CPACK_PACKAGE_FILE_NAME "XPPLab-${XPPS_PACKAGE_OS}")
include(CPack)
