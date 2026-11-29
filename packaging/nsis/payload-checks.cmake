if(NOT CPACK_GENERATOR STREQUAL "NSIS")
  return()
endif()

# Check only executables and DLLs this installer will write. CPack stages the
# runtime dependencies alongside the executables before running this script.
if(NOT EXISTS "${CPACK_TEMPORARY_DIRECTORY}/xpplab.exe")
  message(FATAL_ERROR "Cannot find the staged Windows payload for the installer checks")
endif()
file(GLOB payload LIST_DIRECTORIES false RELATIVE "${CPACK_TEMPORARY_DIRECTORY}"
  "${CPACK_TEMPORARY_DIRECTORY}/*.exe" "${CPACK_TEMPORARY_DIRECTORY}/*.dll")
set(checks "${CPACK_TOPLEVEL_DIRECTORY}/xpplab-payload-checks.nsh")
file(WRITE "${checks}" "")
foreach(name IN LISTS payload)
  string(REPLACE "$" "$$" name "${name}")
  file(APPEND "${checks}" "  Push \"$INSTDIR\\${name}\"\n  Call CheckPayloadWritable\n")
endforeach()

# Generate the exact deployment manifest, including the generated uninstaller.
# The same entries drive installation and recovery for this package.
file(GLOB_RECURSE payload LIST_DIRECTORIES false RELATIVE "${CPACK_TEMPORARY_DIRECTORY}"
  "${CPACK_TEMPORARY_DIRECTORY}/*")
list(APPEND payload "${CPACK_NSIS_UNINSTALL_NAME}.exe")
list(REMOVE_DUPLICATES payload)
list(SORT payload)
set(manifest "${CPACK_TOPLEVEL_DIRECTORY}/xpplab-payload-manifest.nsh")
file(WRITE "${manifest}" "!macro ForEachPayload ACTION\n")
foreach(name IN LISTS payload)
  string(REPLACE "/" "\\" name "${name}")
  string(REPLACE "$" "$$" name "${name}")
  file(APPEND "${manifest}" "  !insertmacro \${ACTION} \"${name}\"\n")
endforeach()
file(APPEND "${manifest}" "!macroend\n")

file(GLOB_RECURSE paths LIST_DIRECTORIES true RELATIVE "${CPACK_TEMPORARY_DIRECTORY}"
  "${CPACK_TEMPORARY_DIRECTORY}/*")
list(SORT paths ORDER DESCENDING)
file(APPEND "${manifest}" "!macro ForEachPayloadDirectory ACTION\n")
foreach(name IN LISTS paths)
  if(IS_DIRECTORY "${CPACK_TEMPORARY_DIRECTORY}/${name}")
    string(REPLACE "/" "\\" name "${name}")
    string(REPLACE "$" "$$" name "${name}")
    file(APPEND "${manifest}" "  !insertmacro \${ACTION} \"${name}\"\n")
  endif()
endforeach()
file(APPEND "${manifest}" "!macroend\n")
