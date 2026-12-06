# Actor stats needs both service headers. Build the probe only when the host kit ships it.
include_guard(GLOBAL)
set(SCUBA_HAVE_ACTOR_STATS FALSE)
set(SCUBA_ACTOR_STATS_PROBE_DIR "")
if(EXISTS "${SCUBA_SDK_SOURCE_DIR}/include/sc_actor_stats.h" AND
   EXISTS "${SCUBA_SDK_SOURCE_DIR}/include/sc_actor_stats_write.h")
  set(SCUBA_HAVE_ACTOR_STATS TRUE)
  if(EXISTS "${SCUBA_SDK_SOURCE_DIR}/sdk/examples/actor_stats_probe/actor_stats_probe.c")
    set(SCUBA_ACTOR_STATS_PROBE_DIR "${SCUBA_SDK_SOURCE_DIR}/sdk/examples/actor_stats_probe")
  endif()
endif()
message(STATUS "game.actor_stats mock: ${SCUBA_HAVE_ACTOR_STATS}")
