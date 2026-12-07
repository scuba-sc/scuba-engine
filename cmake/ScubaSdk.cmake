# The source kit stays private to this build tree.
include("${CMAKE_CURRENT_LIST_DIR}/ScubaCoreSource.cmake")
scuba_core_kit(host-source-sc sco-sdk-host-source-sc SCUBA_SDK_SOURCE_DIR)
set(SCUBA_HOST_SDK_ARCHIVE "${SCUBA_SDK_SOURCE_DIR}.zip" CACHE INTERNAL "Host SDK used by this build")

# Consumer settings for the kit: no kit unit tests, and its own -Werror/-WX is left to the kit's
# CI (a newer compiler warning in kit code must not break this project's build).
set(SCO_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(SCO_WERROR OFF CACHE BOOL "" FORCE)
set(SCO_GAME_SC ON CACHE BOOL "" FORCE)
add_subdirectory("${SCUBA_SDK_SOURCE_DIR}" "${CMAKE_BINARY_DIR}/_sdk/build" EXCLUDE_FROM_ALL)
