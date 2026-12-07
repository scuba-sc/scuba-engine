# Core SDK rehearsal

The pinned SDK rehearsal builds both profiles from `external/sco-core`. The scheduled and
dispatchable `core-main` job sets `SCO_CORE_DIR` to a checkout of Core's `main` and builds
the host and the plugin-only consumer. It is an early warning, not release evidence.

To rehearse an update locally (add `-A x64` to configure on Windows with Visual Studio):

```sh
cmake -S . -B build-core-main -DSCO_CORE_DIR=/path/to/sco-core -DSCUBA_TEST_PLUGIN_SDK_CONSUMER=ON
cmake --build build-core-main --config Release
ctest --test-dir build-core-main -C Release --output-on-failure
```

The historical evidence below refers to the original issue-37 rehearsal. Commands explicitly
marked as current use the source-built kits, not those older archives.

## Exact selected inputs

At the time of this rehearsal, core remote main was verified as
`bf56d2879393b2b5a603256347fc1d3cf9a1a751`.
It contains upstream #289's receive-buffer fix. Relative to `1b6782b`, the
changes are nine requirements-checker, packaging, documentation and CI files;
`include/`, `src/` and contract files are unchanged. Thus bf56 was the reviewed
development baseline for this rehearsal; older archive bytes are not reused
under its identity. Held core #305 is not part of this rehearsal.

| Profile generated from clean bf56 source | SHA-256 | Members |
| --- | --- | ---: |
| `sco-sdk-host-source-sc-2.4.0.zip` | `d41724ce46e34fa05a3ebfebc89ec3c16e6a2996061a183281dd17bcaa7fe0a8` | 926 |
| Combined plugin SDK `sco-sdk-2.4.0.zip` (`legacy` profile name) | `f7347ad09104ba64a697870c6245ff598949d3fb37cb84df43fe7e7138cba0e5` | 354 |

Both descriptors identify bf56 source. All archive member checksums were
verified before use. The catalogue SHA-256 is
`66362fa7d207d586e43136d61418d18d80daea4ae7a187d8eead06800528ed49`.
The host-source archive has 925 checksummed payload entries plus SHA256SUMS;
the combined archive has 353 plus SHA256SUMS. These are unpublished artifacts,
even though their SDK version strings remain 2.4.0.

The historical archive-only test built the four engine plugins using the SDK's public
headers, helper and checker and each plugin's own sources. Current builds use the same
boundary with a source-built plugin kit:

```sh
git -c core.autocrlf=false submodule update --init
cmake -S tests/sdk_archive_plugins -B build-archive-plugins -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build-archive-plugins
ctest --test-dir build-archive-plugins --output-on-failure
```

The 24-item consumer requirements declaration tests a selected C ABI subset, not an
exhaustive host-source C++ API census. `tests/sdk_archive_plugins/check_requirements.py`
binds it to the selected kit's catalogue and Core source before running the SDK checker.

## Observed Linux results

- Clean Clang 19 Release engine build, warnings as errors: passed.
- Full applicable CTest: **85/85 passed**, including hostd/mock registry,
  profiles/products, plugin surface, portable native tools, assets, SDK plugin
  checkers/simulators, network and MCP integrations.
- Studio: **62 passed, 8 skipped**, production TypeScript/Vite build passed.
  The dependency lockfile matched the existing cloud installation; a temporary
  node_modules symlink was removed after validation.
- Four plugins built from the combined plugin archive; **8/8** full/short-table
  checker runs passed. All 24 declared requirements are supported/direct;
  runtime/game remain `not_run`, provider/release remain `unestablished`.
- Six paired eight-peer runs: current main **6/6 passed**, all peers 224/224
  reliable and unreliable, kernel receive-buffer errors zero. RC2 **6/6 failed**,
  first receiver unreliable 111–219/224 and reliable 224/224; namespace aggregate
  receive-buffer error deltas ranged 11–200. Failures were retained.
- Six paired socket-only bursts: RC2 received 256/384 every time; current main
  received 384/384 every time and reported 4,194,304-byte receive capacity.
  The existing zero-loss assertions and send behavior were not relaxed.

Raw receipts/logs are under `/workspace/engine-sdk-rehearsal-evidence` and
`/workspace/engine-sdk-main-bf56-udp-pairs`. Namespace UDP counters are aggregate,
not individual-socket attribution. These runs do not prove universal stability.
Unlike the earlier 1b rehearsal, this candidate was freshly built in another
source/build directory and its test executable hash differs from the archived
RC2 executable. The test source/assertions were unchanged in those earlier runs; these paired results
qualify the complete current-main consumer profile rather than isolate one
binary delta. The separate socket burst and source comparison support the
receive-buffer diagnosis.
The stricter comparison runner now refuses different regression executables by
default. An explicit shared `--test-binary` can be used for a new controlled
comparison of those hostd builds. The earlier raw profile observations remain
preserved; they are not relabelled as identical-binary evidence.
Subsequent review added CheckExit to the network test so recorded CHECK failures
also produce a failing exit status in new builds. The assertion predicates were
not relaxed, and the older receipts remain evidence for their original sources.

## Package gate, compatibility gaps and remaining evidence

The full SDK `sdk/test-zip.sh` check **failed** in installed-header dependency
proof: the OS header `/usr/include/x86_64-linux-gnu/asm/bitsperlong.h` resolves
through a system symlink to `/usr/lib/linux/uapi/x86/asm/bitsperlong.h`, outside
CMake's declared implicit include roots. A command-local `-isystem` attempt
also failed because the proof deliberately strips ambient CFLAGS/CXXFLAGS.
Both failures are preserved; no checker policy, symlink or system setting was
changed. This requires a supported toolchain/container or core-owner review of
OS symlink handling. The 8/8 engine plugin checks do not repair that SDK gate.

The original consumer inventory found no frozen C ABI/table-coordinate change (48 catalogue
tables, 231 method mappings match RC2). Its original coverage gaps and subsequent work are:

- The original 85/85 run did not exercise ASOP selection busy rows and commit conflicts,
  or the actor-stats probe omitted from the host-source archive. The later
  [mock coverage follow-up](mock-coverage-followup.md) adds those synthetic tests using
  the matching combined archive. The main product ASOP plugin uses game.asop rather
  than game.asop.selection.
- Host-source app/mock/ImGui adapters are separate from plugin ABI checks. The
  plugin archive check does not establish the legacy host's ownership closure.
- The original local batch had no Windows/MSVC or macOS execution. The later published
  #51 hosted checks ran the bf56 development profile on Linux and Windows; that does not
  make the original Linux receipt a Windows result or establish game acceptance.
- Core main also has a failed release-candidate readiness workflow
  `41195084699`; no release eligibility or release approval is inferred here.

## Returning to the pinned checkout

Remove the `SCO_CORE_DIR` override and use a separate build directory. Do not mix headers
or objects across kits or hot-swap live SDK instances. This changes no release or tag.
