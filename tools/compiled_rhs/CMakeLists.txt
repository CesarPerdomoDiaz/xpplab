cmake_minimum_required(VERSION 3.20)
project(XPPLabRhsProbe LANGUAGES C)

if(NOT (WIN32 OR CMAKE_SYSTEM_NAME STREQUAL "Linux") OR
   NOT CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
  message(FATAL_ERROR "The experimental RHS probe requires a GNU-compatible Windows or Linux linker")
endif()

set(XPPS_BUILD_APP OFF CACHE BOOL "" FORCE)
set(XPPS_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(XPPS_BUILD_CLI OFF CACHE BOOL "" FORCE)
add_subdirectory(../.. xpplab)

add_executable(rhs_probe probe.c)
target_include_directories(rhs_probe PRIVATE ../../engine/xppaut)
target_link_libraries(rhs_probe PRIVATE xppengine ${CMAKE_DL_LIBS})
target_link_options(rhs_probe PRIVATE "-Wl,--wrap=my_rhs")
if(WIN32)
  target_compile_definitions(rhs_probe PRIVATE NOMINMAX)
  target_compile_options(rhs_probe PRIVATE
    "SHELL:-include ${CMAKE_CURRENT_SOURCE_DIR}/../../engine/platform/compat/win/compat.h")
  target_link_libraries(rhs_probe PRIVATE psapi)
endif()
