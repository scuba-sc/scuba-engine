if(NOT DEFINED PROJECT_SOURCE_DIR OR NOT DEFINED TEST_BINARY_DIR OR NOT DEFINED GENERATOR)
  message(FATAL_ERROR "PROJECT_SOURCE_DIR, TEST_BINARY_DIR, and GENERATOR are required")
endif()

get_filename_component(_test_binary_dir "${TEST_BINARY_DIR}" ABSOLUTE)
file(MAKE_DIRECTORY "${_test_binary_dir}")
file(REAL_PATH "${_test_binary_dir}" _test_binary_dir)
set(_work_root "${_test_binary_dir}/work")
if(IS_SYMLINK "${_work_root}")
  message(FATAL_ERROR "CTest scratch directory must not be a symlink: ${_work_root}")
endif()

file(REMOVE_RECURSE "${_work_root}")
set(_plugin_build "${_work_root}/plugin-build")
set(_configure_args
  -S "${PROJECT_SOURCE_DIR}/plugins"
  -B "${_plugin_build}"
  -G "${GENERATOR}"
  "-DSCO_CORE_DIR=${SCO_CORE_DIR}"
  -DSCUBA_BUILD_TESTS=OFF)
if(DEFINED PLATFORM)
  list(APPEND _configure_args -A "${PLATFORM}")
endif()
if(DEFINED TOOLSET)
  list(APPEND _configure_args -T "${TOOLSET}")
endif()
if(DEFINED C_COMPILER)
  list(APPEND _configure_args "-DCMAKE_C_COMPILER=${C_COMPILER}")
endif()
if(DEFINED CXX_COMPILER)
  list(APPEND _configure_args "-DCMAKE_CXX_COMPILER=${CXX_COMPILER}")
endif()
if(DEFINED BUILD_CONFIG AND NOT BUILD_CONFIG STREQUAL "")
  list(APPEND _configure_args "-DCMAKE_BUILD_TYPE=${BUILD_CONFIG}")
endif()

execute_process(
  COMMAND "${CMAKE_COMMAND}" ${_configure_args}
  RESULT_VARIABLE _configure_result
  OUTPUT_VARIABLE _configure_stdout
  ERROR_VARIABLE _configure_stderr)
if(NOT _configure_result EQUAL 0)
  message(FATAL_ERROR "Plugin-only SDK configure failed:\n${_configure_stdout}\n${_configure_stderr}")
endif()

set(_build_args --build "${_plugin_build}" --target scuba_plugins sco-plugin-check --parallel 4)
if(DEFINED BUILD_CONFIG AND NOT BUILD_CONFIG STREQUAL "")
  list(APPEND _build_args --config "${BUILD_CONFIG}")
endif()
execute_process(
  COMMAND "${CMAKE_COMMAND}" ${_build_args}
  RESULT_VARIABLE _build_result
  OUTPUT_VARIABLE _build_stdout
  ERROR_VARIABLE _build_stderr)
if(NOT _build_result EQUAL 0)
  message(FATAL_ERROR "Plugin-only SDK build failed:\n${_build_stdout}\n${_build_stderr}")
endif()

set(_checker_candidates
  "${_plugin_build}/sco-plugin-check"
  "${_plugin_build}/sco-plugin-check.exe")
if(DEFINED BUILD_CONFIG AND NOT BUILD_CONFIG STREQUAL "")
  list(PREPEND _checker_candidates
    "${_plugin_build}/${BUILD_CONFIG}/sco-plugin-check"
    "${_plugin_build}/${BUILD_CONFIG}/sco-plugin-check.exe")
endif()
file(GLOB _multi_config_checker_candidates
  "${_plugin_build}/*/sco-plugin-check"
  "${_plugin_build}/*/sco-plugin-check.exe")
list(PREPEND _checker_candidates ${_multi_config_checker_candidates})
foreach(_candidate IN LISTS _checker_candidates)
  if(EXISTS "${_candidate}")
    set(_checker "${_candidate}")
    break()
  endif()
endforeach()
if(NOT _checker)
  message(FATAL_ERROR "Built sco-plugin-check executable was not found under ${_plugin_build}")
endif()

foreach(_plugin IN ITEMS mp_chat org_social diegetic_asop diegetic_shop_inv)
  set(_plugin_root "${_plugin_build}/runtime/${_plugin}")
  foreach(_variant IN ITEMS full short-tables)
    set(_checker_args "${_plugin_root}")
    if(_variant STREQUAL "short-tables")
      list(APPEND _checker_args --short-tables)
    endif()
    execute_process(
      COMMAND "${_checker}" ${_checker_args}
      RESULT_VARIABLE _check_result
      OUTPUT_VARIABLE _check_stdout
      ERROR_VARIABLE _check_stderr)
    string(FIND "${_check_stdout}" "OK: 0 failure(s)" _check_ok)
    if(NOT _check_result EQUAL 0 OR _check_ok EQUAL -1)
      message(FATAL_ERROR
        "${_plugin} ${_variant} checker failed (exit ${_check_result}):\n${_check_stdout}\n${_check_stderr}")
    endif()
    message(STATUS "${_plugin} ${_variant}: OK: 0 failure(s)")
  endforeach()
endforeach()
