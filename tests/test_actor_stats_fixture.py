#!/usr/bin/env python3
"""Validate actor-stats headers and the probe in source-built SDK kits."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

HEADERS = ("include/sc_actor_stats.h", "include/sc_actor_stats_write.h")
PROBE = ("examples/actor_stats_probe/actor_stats_probe.c",
         "examples/actor_stats_probe/plugin.ini")


class FixtureError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise FixtureError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inspect_archive(path, top, role, coordinates):
    source, version, abi, overlay = coordinates
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)), f"{path}: duplicate archive entries")
        require(all(n.startswith(top + "/") for n in names), f"{path}: unexpected archive root")
        files = {n[len(top) + 1:]: archive.read(n) for n in names if not n.endswith("/")}
        require("SHA256SUMS" in files, f"{path}: missing SHA256SUMS")
        sums = {}
        for line in files["SHA256SUMS"].decode("utf-8").splitlines():
            match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
            require(match is not None, f"{path}: malformed SHA256SUMS line")
            expected, name = match.groups()
            require(name not in sums, f"{path}: duplicate checksum for {name}")
            sums[name] = expected
        require(set(sums) == set(files) - {"SHA256SUMS"}, f"{path}: incomplete checksum inventory")
        for name, expected in sums.items():
            require(digest(files[name]) == expected, f"{path}: checksum mismatch for {name}")
        compat = json.loads(files["COMPATIBILITY.json"])
        require(compat.get("profile") == role, f"{path}: profile mismatch")
        require(compat.get("schema_version") == 1 and compat.get("core_sdk_version") == version
                and compat.get("game_overlay_version") == overlay
                and compat.get("plugin_abi_version") == abi
                and compat.get("base_core_sha256") is None,
                f"{path}: compatibility coordinate mismatch")
        require(compat.get("source_commits") == {"core": source, "game-sc": source},
                f"{path}: source coordinate mismatch")
        return files


def validate(host_path, plugin_path, plugin_root, coordinates):
    _, version, _, _ = coordinates
    host = inspect_archive(host_path, f"sco-sdk-host-source-sc-{version}", "host-source-sc", coordinates)
    plugin = inspect_archive(plugin_path, f"sco-sdk-{version}", "legacy", coordinates)
    for name in HEADERS:
        require(name in host and name in plugin, f"missing public header: {name}")
        require(host[name] == plugin[name], f"public header differs between archives: {name}")
    for name in HEADERS + PROBE:
        require(name in plugin, f"plugin archive missing {name}")
        require((plugin_root / name).is_file(), f"extracted plugin fixture missing {name}")
        require((plugin_root / name).read_bytes() == plugin[name],
                f"extracted plugin fixture differs from archive: {name}")
    for name in PROBE:
        if "sdk/" + name in host:
            require(host["sdk/" + name] == plugin[name], f"probe differs between archives: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host-archive", type=Path, required=True)
    parser.add_argument("--plugin-archive", type=Path, required=True)
    parser.add_argument("--plugin-root", type=Path, required=True)
    parser.add_argument("--core", type=Path, required=True, help="sco-core checkout that built both kits")
    args = parser.parse_args()
    try:
        core = args.core
        source = subprocess.check_output(["git", "-C", str(core), "rev-parse", "HEAD"], text=True).strip()
        version = (core / "sdk/DEVELOPMENT_VERSION").read_text(encoding="utf-8").strip()
        api = (core / "include/sco_api.h").read_text(encoding="utf-8")
        abi = ".".join(re.search(rf"^#define SCO_API_{field} ([0-9]+)", api, re.M)[1]
                       for field in ("MAJOR", "MINOR"))
        overlay_header = (core / "include/sc_game_pack.h").read_text(encoding="utf-8")
        overlay = re.search(r'^#define SCO_GAME_PACK_VERSION "([^"]+)"', overlay_header, re.M)[1]
        coordinates = (source, version, abi, overlay)
        validate(args.host_archive, args.plugin_archive, args.plugin_root, coordinates)
        wrong_source = ("0" if source[0] != "0" else "1") + source[1:]
        try:
            inspect_archive(args.host_archive, f"sco-sdk-host-source-sc-{version}", "host-source-sc",
                            (wrong_source, version, abi, overlay))
        except FixtureError as error:
            require("source coordinate mismatch" in str(error), f"unexpected negative-control failure: {error}")
        else:
            raise FixtureError("negative control accepted an incorrect source coordinate")
    except (FixtureError, OSError, ValueError, KeyError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        print(f"actor-stats fixture: FAIL: {error}", file=sys.stderr)
        return 1
    print("actor-stats fixture: Core source coordinates, checksums, headers and packaged probe verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
