# Checked host-kernel lifecycle integration

The engine's `Kernel` and editor host adapter use checked startup and shutdown by default.
CMake compiles a probe for `sco::app::StartDetailed` and result-returning `sco::app::Stop`;
a Core checkout that lacks either API cannot configure this profile. The checked lifecycle
workflow builds the pinned Core checkout on Linux and Windows and requires the cooperative
shutdown cases to be enabled.

Choose another Core checkout with `SCO_CORE_DIR`. For an explicit compatibility comparison,
configure a separate build tree with `-DSCUBA_CORE_LIFECYCLE_CANDIDATE=OFF`. That tree does
not qualify result handling and is not the default product profile.

The candidate Kernel calls `sco::app::StartDetailed` and classifies its return before the caller
can treat startup as successful. Validation or staging failure before the core call cleans up and
releases the local startup reservation. A core refusal describes only that invocation; because
the API does not prove that another direct core owner has no shared mock state, the consumer keeps
its provider configuration, staged snapshot and process reservation until exit. A startup result
of `RetainDependencies` has the same process-lifetime behavior. Neither state permits restart.
Current consumers pass process-lifetime log functions; a caller must not pass code from an
unloadable module or a callback whose code lifetime ends before the process.
After `StartDetailed` succeeds, the checked `StopDetailed` path propagates core `Stop()` results.
Only `Ok`, with no module pins and successful stage removal, clears the mock provider and local
reservation. Wrong-thread or unavailable stop is a refusal that the app shutdown path treats as
fail-stop; a failed stop retains the process root.

The hostd entrypoint and engine editor keep their owning callback and UI stacks alive while
attempting checked stop. On a retained or uncertain result, they terminate the process before
those stacks are destroyed. Hostd explicitly stops and reaps the NetSandbox broker before core
shutdown; the editor stops and joins its independent NetSandbox worker before destroying UI
owners. Each peer closes its input stream, runs core Stop on its game thread, and exits; the parent
records the actual child exit status and waits for process termination before removing peer data.
Forced termination or a nonzero child exit is reported as an unclean stop, but the parent has
confirmed the child is gone before returning. A failed temporary-directory removal gets one
cleanup retry before core stop; if it still fails, the path can remain on disk after process exit.
A failed staged plugin-snapshot removal is retained by the process root and is not retried before
process exit.
An unchecked profile can prove process exit but cannot establish a successful checked core stop.

The lifecycle tests use separate processes for clean start/stop/restart, wrong-thread stop,
preflight refusal, core startup refusal, retained startup after provider publication, and failed
dependent stop. They assert staged files and provider state remain live for retained outcomes.
The existing native NetSandbox test covers loopback peers and orderly child retirement. These are
synthetic consumer tests; they do not test an installed game, Windows game ABI, or native provider
activation. Core's native-reader exclusion remains unavailable, and this profile does not enable
it. The checked lifecycle profile does not enable native providers or claim game execution.
