# scuba-engine

The browser studio is an OS-independent tool for building and testing [sco-core](https://github.com/scuba-sc/sco-core) plugins and UI without the game. It provides widget design, 3D in-world panel projection, DataCore and asset inspection, and multi-peer networking tests. `scuba-hostd` is the native sandbox host; its supported runtime targets are Windows x64 and Linux x64. The native `scuba-engine.exe` editor currently targets Windows x64.

Status: integrated out-of-game sandbox. Licence: GPL-3.0-only ([LICENSE](LICENSE)). This project ships no game files, and **nothing here has been verified inside Star Citizen**.

**SDK status:** This development branch follows sco-core SDK **2.5.0** (`2.5.0-dev.1`).
`sdk-v2.5.0-rc.1` is the candidate target recorded in Core, not a published tag.
The latest published SDK is `sdk-v2.4.0`; `sdk-v2.4.1-rc.1` is a pre-release.
The engine consumes plugin API 1.x. Core's Platform 3.0 (ABI 2) is a separate track,
not the SDK interface used by this engine.

## Feature tour

- **Widgets** renders loaded plugins through the SDK's retained widgets service. The studio bridge exposes widgets 1.2 features and advertises 1.3 numeric presentation when both the SDK declaration and host snapshot support it; input travels back through hostd.
- **Designer** edits nested widget trees, previews through the same widget renderer, round-trips generated C/C++/C#/Lua source, and exports native plugin folders.
- **Viewport** projects plugin panels onto six synthetic terminal environments as billboards or perspective quads. Select a plugin surface and optionally follow the mock camera; projection and ray-plane input use the same camera.
- **Asset Lab** browses DataCore records and TOML overrides, converts a documented clean-room subset of Cry/DDS/OBJ/glTF, and previews GLB. See [format limits](docs/assets.md).
- **NetSandbox** runs two to eight separate kernel processes with real loopback UDP, private IPC namespaces, widget panels and traffic counters.
- **APP examples** load by default: `mp_chat`, `org_social`, `diegetic_asop`, and `diegetic_shop_inv`. Their panels appear in Widgets and the Viewport surface picker. The mock game supplies the shop's fictional item/prefab catalog and hangar services.

There is **no live game link**: ENG-8 could not implement spatial streaming through the SDK's metadata-only diagnostics contract. The `game.*` values described here come from synthetic mock services, not real game-native adapters. Mock camera events are synthetic, not evidence of a live connection.

## Native engine (phase 1, Windows)

`scuba-engine.exe` is the native editor that will replace the browser studio: C++20, D3D12, a
docking ImGui shell, the sco-core kernel in process (plugins and their `sco.widgets` panels), an
asynchronous OBJ/glTF/CGF model loader on a job pool, and a virtual file system that mounts
directories, zip archives and `.scpak` packs with sco-core's overrides on top. Design:
[docs/engine/architecture.md](docs/engine/architecture.md); VFS: [docs/engine/vfs.md](docs/engine/vfs.md).

```sh
git -c core.autocrlf=false submodule update --init
cmake -S . -B build -A x64 && cmake --build build --config Release
build/engine/Release/scuba-engine.exe --open models/cube.obj --mount D:/assets.zip=packs@20
```

Right drag orbits, middle drag pans, the wheel zooms, left click selects, Ctrl + left drag moves
the selection, F frames it. `--warp --hidden --frames N` renders N frames on the software adapter
and exits (the `engine_smoke` test). Phase 1 limits: Windows only, constant PBR materials (no
textures yet), CPU picking.

## Requirements

- CMake 3.21+, a C++20 compiler (clang, GCC or MSVC), 64-bit
- Supported native host runtime builds: Linux x64 with GCC/Clang and Windows x64 with MSVC
- Node.js 22.12+ (24 is what CI uses) for the studio
- Git and Python 3 to package the SDK from Core source; Bun and Lua 5.4 for the generated-plugin CTest
- Network access for the Core submodule and any uncached third-party dependencies

## Build scuba-hostd

```sh
git -c core.autocrlf=false submodule update --init
cmake -S . -B build
cmake --build build
ctest --test-dir build --output-on-failure
```

Build and CTest before running studio tests: Asset Lab's loader tests consume synthetic files generated at `build/tests/assets-fixtures`. If using another build directory, generate its fixtures and copy them to that location before `npm test`.

Configure builds the `host-source-sc` development kit for the native host and editor from the
clean `external/sco-core` checkout and stages it under `build/_sdk/`. A default `cmake -S plugins`
configure also uses the host-source kit. Pass `-DSCUBA_BUILD_TESTS=OFF` with `-S plugins` to
use the `legacy` development profile from the same Core source for the standalone plugin build.
The submodule commit is the only Core pin; CMake reads `sdk/VERSION` and
`sdk/DEVELOPMENT_VERSION` from that checkout rather than downloading an SDK release asset.

Use `-DSCO_CORE_DIR=/path/to/sco-core` or set the `SCO_CORE_DIR` environment variable to build
against another clean checkout. The CMake option takes precedence. To update the submodule:

```sh
python tools/update_core.py                       # Core origin/main
python tools/update_core.py --rev <commit-or-branch>
```

Review and commit the new gitlink. CMake regenerates the SDK and derived build files on configure.
Checked startup/shutdown is the default; use a separate build directory with
`-DSCUBA_CORE_LIFECYCLE_CANDIDATE=OFF` only to exercise the unchecked path.
CI exercises the pinned checkout. The scheduled or manually dispatched `core-main` job is
an early warning for the tip of Core main, not a release gate.

On Windows add `-A x64` to configure and `--config Release` / `-C Release` to build and CTest.
For a build without the host, see [Build the plugins with the plugin SDK only](docs/engine/plugin-integration.md#build-the-plugins-with-the-plugin-sdk-only).

## Build the studio

The web studio is in maintenance mode; see [studio/MAINTENANCE.md](studio/MAINTENANCE.md) for what is accepted.

```sh
cd studio
npm ci
npm test
npm run build      # writes studio/dist, which scuba-hostd serves
```

## Run

```sh
./build/scuba-hostd --data build/data      # studio + four built APP plugins; storage stays in build/
./build/scuba-hostd --port 9000 --plugins /path/to/plugins
```

Flags: `--port N` (0 picks a free port), `--bind ADDR` (default `127.0.0.1`), `--studio DIR` (default: this checkout's `studio/dist`), `--plugins DIR` (override the default `build/plugins/runtime` plugin root), `--data DIR` (sco.storage), `--allow-origin ORIGIN`, `--no-lua`, `--no-mock-game`. Stop with Ctrl+C. Pass an empty plugin directory to run without APP plugins.

The build stages each plugin as `<build>/plugins/runtime/<id>/{plugin.ini,<id>.dll}` on every platform. Hostd depends on that staging target, including when built directly. Run installed/moved binaries with explicit `--plugins` and `--studio` paths.

For studio development with hot reload, run hostd with `--allow-origin http://localhost:5173` and `npm run dev` in `studio/`; the dev server proxies `/ws` to `127.0.0.1:7878`.

The bridge is unauthenticated and loopback-only by default; it refuses foreign `Host` and `Origin` headers. See [docs/protocol.md](docs/protocol.md) for the message format and [docs/architecture.md](docs/architecture.md) for the layout.

## Limits

The `game.*` services are deterministic mock models, not the game's native adapters: they provide no real physics, entitlement, authenticated game networking, or proprietary catalogs. A shop purchase only debits synthetic balance; it grants no inventory. `game.asop` and `game.contracts` return fixed synthetic values. Mock tests do not establish real native service support or gameplay. C# and Lua generation support a subset of PanelBuilder; native folder export supports C/C++ only. C# requires a separate dotnet environment. Linux/GCC and Windows/MSVC are the supported native runtime build paths and are validated separately in CI. macOS is not a supported native runtime target. Browser Studio and portable developer tools are separate from that runtime support statement.
