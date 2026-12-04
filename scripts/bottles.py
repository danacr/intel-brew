#!/usr/bin/env python3
"""Build and install Homebrew bottles for Intel macOS Tahoe."""

import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
TAG = "tahoe"
CELLAR = "/usr/local/Cellar"
SCHEMA = 1
BUILD_ENVIRONMENT = "clean-intel-homebrew"
ENV = {
    **os.environ,
    "HOMEBREW_NO_AUTO_UPDATE": "1",
    "HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK": "1",
    "HOMEBREW_NO_INSTALL_CLEANUP": "1",
    "HOMEBREW_NO_ANALYTICS": "1",
}
for key in ("HOMEBREW_BUILD_FROM_SOURCE", "HOMEBREW_NO_INSTALL_UPGRADE"):
    ENV.pop(key, None)


def brew(*args, capture=False, cwd=None, env=ENV):
    return subprocess.run(
        ["brew", *args], check=True, text=True, cwd=cwd, env=env,
        stdout=subprocess.PIPE if capture else None,
    ).stdout


def read_formulae():
    names = []
    for line in (ROOT / "formulae.txt").read_text().splitlines():
        name = line.partition("#")[0].strip()
        if not name:
            continue
        if not re.fullmatch(r"[a-z0-9][a-z0-9+@._-]*", name):
            raise ValueError(f"Expected a canonical Homebrew core formula name: {name}")
        names.append(name)
    return list(dict.fromkeys(names))


def check_platform():
    if platform.system() != "Darwin" or platform.machine() != "x86_64":
        raise ValueError("This project requires Intel macOS Tahoe")
    if platform.mac_ver()[0].split(".")[0] != "26":
        raise ValueError("This project requires Intel macOS Tahoe")
    if brew("--cellar", capture=True).strip() != CELLAR:
        raise ValueError(f"This project requires the default Homebrew Cellar at {CELLAR}")


def official_bottle(info):
    files = info.get("bottle", {}).get("stable", {}).get("files", {})
    for tag in (TAG, "all"):
        candidate = files.get(tag)
        if candidate and candidate["cellar"] in (CELLAR, ":any", ":any_skip_relocation"):
            return candidate["sha256"]
    return None


def make_plan(roots, *, for_build=False):
    direct = {}
    build_deps = {}
    formulae = {}

    def dependencies(name, *flags):
        lines = brew("deps", "--formula", "--direct", "--full-name", *flags, name, capture=True)
        return [dep.removeprefix("homebrew/core/") for dep in lines.splitlines() if dep.strip()]

    pending = dict.fromkeys(roots)
    while pending:
        names = list(pending)
        pending.clear()
        info = json.loads(brew("info", "--formula", "--json=v2", *names, capture=True))
        formulae.update((f["name"], f) for f in info["formulae"] if f["tap"] == "homebrew/core")
        for name in names:
            if name not in formulae:
                raise ValueError(f"{name} must be a canonical Homebrew core formula")
            direct[name] = dependencies(name)
            if for_build and not official_bottle(formulae[name]) and not formulae[name]["disabled"]:
                build_deps[name] = dependencies(name, "--include-build", "--include-implicit")
                for dep in build_deps[name]:
                    if dep not in names and dep not in direct:
                        pending[dep] = None
            for dep in direct[name]:
                if dep not in names and dep not in direct:
                    pending[dep] = None
    entries = {}
    visiting = set()

    def entry(name):
        if name in entries:
            return entries[name]
        if name in visiting:
            raise ValueError(f"Dependency cycle involving {name}")
        visiting.add(name)
        info = formulae[name]
        official = official_bottle(info)

        dependencies = {dep: entry(dep)["id"] for dep in direct[name]}
        # Include recipe and runtime dependency identities so an old custom
        # bottle cannot be paired with a newer dependency graph by accident.
        stable = info["versions"]["stable"]
        revision = info["revision"]
        version = f"{stable}_{revision}" if revision else stable
        fingerprint = {
            "name": name,
            "version": version,
            "version_scheme": info["version_scheme"],
            "recipe": info["ruby_source_checksum"]["sha256"],
            "dependencies": dependencies,
            "official": official,
            "disabled": info["disabled"],
        }
        encoded = json.dumps(fingerprint, sort_keys=True).encode()
        entries[name] = {
            "id": hashlib.sha256(encoded).hexdigest(),
            "version": version,
            "deps": direct[name],
            "build_deps": build_deps.get(name, direct[name]),
            "official": official,
            "disabled": info["disabled"],
            "post_install": info.get("post_install_defined", False),
            "pinned": info["pinned"],
            "installed": [keg["version"] for keg in info["installed"]],
            "requested": any(keg.get("installed_on_request", False) for keg in info["installed"]),
        }
        visiting.remove(name)
        return entries[name]

    for name in direct:
        entry(name)
    return entries


def release_base(repo):
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("Use OWNER/REPO for the public GitHub repository")
    return f"https://github.com/{repo}/releases"


def download_once(url, path):
    with urllib.request.urlopen(url, timeout=90) as response:
        if path is None:
            return json.load(response)
        with path.open("wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)


def download(url, path=None):
    for delay in (3, 10):
        try:
            return download_once(url, path)
        except urllib.error.HTTPError as exc:
            if exc.code not in (408, 429, 500, 502, 503, 504):
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead):
            pass
        print(f"GitHub download interrupted. Retrying in {delay} seconds.", file=sys.stderr)
        time.sleep(delay)
    return download_once(url, path)


def latest_manifest(base):
    try:
        manifest = download(f"{base}/latest/download/manifest.json")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    if (manifest.get("schema") != SCHEMA or manifest.get("platform") != TAG
            or not re.fullmatch(r"bottles-[0-9]+-[0-9]+", manifest.get("release", ""))
            or not isinstance(manifest.get("entries"), dict)):
        raise ValueError("GitHub returned an incompatible bottle manifest")
    return manifest


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def asset_name(filename):
    # GitHub can rewrite @ and other characters in formula versions.
    safe = re.sub(r"[^A-Za-z0-9._-]", ".", filename)
    if safe == filename:
        return filename
    token = hashlib.sha256(filename.encode()).hexdigest()[:12]
    return f"{token}-{safe}"


def matching_bottle(name, item, manifest):
    if manifest is None:
        return None
    entry = manifest["entries"].get(name, {})
    stem = f"{name}--{item['version']}"
    filenames = (f"{stem}.{TAG}.bottle.tar.gz", f"{stem}.all.bottle.tar.gz")
    if (entry.get("kind") == "custom" and entry.get("id") == item["id"]
            and entry.get("file") in filenames
            and re.fullmatch(r"[0-9a-f]{64}", entry.get("sha256", ""))):
        return entry
    return None


def reuse_bottle(name, item, entry, base, release, assets):
    source_name = asset_name(f"{name}--{item['version']}.sources.tar.gz")
    if entry.get("source") != source_name:
        raise ValueError("Matching source archive is missing from the previous release")
    with tempfile.TemporaryDirectory(prefix="intel-brew-reuse-") as directory:
        bottle = Path(directory) / entry["file"]
        source = Path(directory) / source_name
        download(f"{base}/download/{release}/{asset_name(bottle.name)}", bottle)
        if sha256(bottle) != entry["sha256"]:
            raise ValueError(f"Checksum mismatch for {bottle.name}")
        download(f"{base}/download/{release}/{source_name}", source)
        source_digest = sha256(source)
        if entry.get("source_sha256", source_digest) != source_digest:
            raise ValueError(f"Checksum mismatch for {source.name}")
        brew("install", "--formula", "--force-bottle", "--ignore-dependencies", "--no-ask", str(bottle))
        shutil.move(bottle, assets / asset_name(bottle.name))
        shutil.move(source, assets / source_name)
    print(f"{name}: reused the verified bottle from {release}", flush=True)
    return {**entry, "source_sha256": source_digest}


def prepare_bottling():
    command = ("install-bundler-gems", "--add-groups=bottle")
    for delay in (5, 15):
        try:
            brew(*command)
            return
        except subprocess.CalledProcessError:
            print(f"Homebrew bottle tooling setup failed. Retrying in {delay} seconds.", file=sys.stderr)
            time.sleep(delay)
    brew(*command)


def make_bottle(name, item, assets):
    with tempfile.TemporaryDirectory(prefix="intel-brew-build-") as directory:
        work = Path(directory)
        cache = work / "source-cache"
        source_env = {**ENV, "HOMEBREW_CACHE": str(cache)}
        brew("fetch", "--formula", "--build-bottle", "--retry", name, env=source_env)

        if any((Path(CELLAR) / name).glob("*/INSTALL_RECEIPT.json")):
            brew("uninstall", "--formula", "--ignore-dependencies", name)
        # Homebrew needs the dependency list to populate the build environment,
        # even when this workflow already installed every prerequisite.
        brew("install", "--formula", "--build-bottle", "--no-ask", name)
        recipe = Path(CELLAR) / name / item["version"] / ".brew" / f"{name}.rb"
        if not recipe.is_file():
            raise ValueError(f"{name}: build did not install the planned version {item['version']}")
        brew("bottle", "--no-rebuild", name, cwd=work)
        bottles = list(work.glob("*.bottle.tar.gz"))
        if len(bottles) != 1:
            raise ValueError(f"Expected one bottle for {name}")
        bottle = bottles[0]
        expected = f"{name}--{item['version']}."
        if bottle.name not in (f"{expected}{TAG}.bottle.tar.gz", f"{expected}all.bottle.tar.gz"):
            raise ValueError(f"Unexpected bottle filename: {bottle.name}")
        if item["post_install"]:
            brew("postinstall", name)

        source = work / f"{name}--{item['version']}.sources.tar.gz"
        with tarfile.open(source, "w:gz") as archive:
            archive.add(recipe, arcname=f"Formula/{name}.rb")
            for path in sorted(cache.iterdir()):
                if path.name != "api" and not path.is_symlink():
                    archive.add(path, arcname=f"cache/{path.name}")

        for path in (bottle, source):
            if path.stat().st_size >= 2 * 1024**3:
                raise ValueError(f"{path.name} exceeds the GitHub Release asset size limit")
        digest = sha256(bottle)
        source_digest = sha256(source)
        shutil.move(bottle, assets / asset_name(bottle.name))
        shutil.move(source, assets / asset_name(source.name))
        return {
            "file": bottle.name, "sha256": digest,
            "source": asset_name(source.name), "source_sha256": source_digest,
        }


def build(roots, plan, base, release, assets):
    try:
        previous = latest_manifest(base)
    except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as error:
        print(f"Could not read the previous release. Building from scratch: {error}", file=sys.stderr)
        previous = None
    if previous and previous.get("build_environment") != BUILD_ENVIRONMENT:
        previous = None
    if previous:
        previous_entries = previous["entries"]
        if set(previous_entries) == set(plan) and all(
            previous_entries[name].get("id") == item["id"]
            and previous_entries[name].get("kind") in ("official", "custom")
            for name, item in plan.items()
        ):
            print("The latest release already covers this dependency graph.")
            return 0

    assets.mkdir()
    entries = {}
    visiting = set()
    tooling_checked = False
    tooling_error = None

    def custom_bottle(name, item):
        nonlocal tooling_checked, tooling_error
        existing = matching_bottle(name, item, previous)
        if existing:
            try:
                return reuse_bottle(name, item, existing, base, previous["release"], assets)
            except (OSError, ValueError, subprocess.CalledProcessError, http.client.HTTPException) as error:
                print(f"{name}: could not reuse previous bottle, rebuilding: {error}", file=sys.stderr)
        missing = next((dep for dep in item["build_deps"] if not build_entry(dep)), None)
        if missing:
            raise ValueError(f"waiting for build dependency {missing}")
        if not tooling_checked:
            tooling_checked = True
            try:
                prepare_bottling()
            except subprocess.CalledProcessError as error:
                tooling_error = error
        if tooling_error:
            raise ValueError("Homebrew bottle tooling setup failed") from tooling_error
        return make_bottle(name, item, assets)

    def build_entry(name):
        if name in entries:
            return entries[name]["kind"] != "unavailable"
        if name in visiting:
            print(f"{name}: cycle in build dependencies", file=sys.stderr)
            return False
        visiting.add(name)
        item = plan[name]
        result = {"id": item["id"], "kind": "unavailable"}
        if item["disabled"]:
            print(f"{name}: disabled by Homebrew", file=sys.stderr)
        else:
            try:
                missing = next((dep for dep in item["deps"] if not build_entry(dep)), None)
                if missing:
                    raise ValueError(f"waiting for runtime dependency {missing}")
                if item["official"]:
                    brew("install", "--formula", "--force-bottle", "--ignore-dependencies", "--no-ask", name)
                    result["kind"] = "official"
                else:
                    result.update(custom_bottle(name, item), kind="custom")
            except (OSError, ValueError, subprocess.CalledProcessError) as error:
                print(f"{name}: {error}", file=sys.stderr)
        visiting.remove(name)
        entries[name] = result
        return result["kind"] != "unavailable"

    for name in plan:
        build_entry(name)
    if not any(item["kind"] != "unavailable" for item in entries.values()):
        raise ValueError("No formula could be bottled or installed from Homebrew")

    manifest = {
        "schema": SCHEMA,
        "platform": TAG,
        "release": release,
        "build_environment": BUILD_ENVIRONMENT,
        "entries": entries,
    }
    (assets / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    missing = [name for name in roots if entries[name]["kind"] == "unavailable"]
    if missing:
        print("Missing bottles for requested formulae: " + ", ".join(missing), file=sys.stderr)
        return 1
    return 0


def install(roots, plan, base, *, allow_custom=True):
    if not roots:
        return 0
    published = None
    if allow_custom and any(not item["official"] for item in plan.values()):
        published = latest_manifest(base)
    targets = {}
    errors = {}
    for name, item in plan.items():
        reason = next((f"dependency {dep} is unavailable" for dep in item["deps"] if dep in errors), None)
        if item["disabled"]:
            reason = "disabled by Homebrew"
        if item["pinned"] and item["version"] not in item["installed"]:
            reason = "pinned at a different version"
        if reason:
            errors[name] = reason
        elif item["version"] in item["installed"] or item["official"]:
            targets[name] = None
        elif not allow_custom:
            errors[name] = "no official bottle and GitHub builds are paused"
        elif not published:
            errors[name] = "no bottle release yet"
        else:
            bottle = matching_bottle(name, item, published)
            if bottle is None:
                errors[name] = "waiting for a GitHub bottle matching current Homebrew metadata"
            else:
                targets[name] = bottle

    needed = set()

    def include(name):
        if name not in needed:
            needed.add(name)
            for dep in plan[name]["deps"]:
                include(dep)

    for name in roots:
        if name in errors:
            print(f"{name}: {errors[name]}", file=sys.stderr)
        else:
            include(name)

    with tempfile.TemporaryDirectory(prefix="intel-brew-install-") as directory:
        paths = {}
        for name in plan:
            if name not in needed or not targets[name]:
                continue
            bottle = targets[name]
            path = Path(directory) / bottle["file"]
            download(f"{base}/download/{published['release']}/{asset_name(path.name)}", path)
            if sha256(path) != bottle["sha256"]:
                raise ValueError(f"Checksum mismatch for {path.name}")
            paths[name] = path

        for name, item in plan.items():
            if name not in needed or item["version"] in item["installed"]:
                continue
            requested = item["requested"] if item["installed"] else name in roots
            flags = [] if requested else ["--as-dependency"]
            brew("install", "--formula", "--force-bottle", "--ignore-dependencies", "--no-ask",
                 *flags, str(paths.get(name, name)))
    return int(any(name in errors for name in roots))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    installer = modes.add_parser("install", help="refresh and install or upgrade formulae")
    installer.add_argument("repository", help="public GitHub repository in OWNER/REPO form")
    installer.add_argument("formulae", nargs="*", help="optional subset of formulae.txt")
    builder = modes.add_parser("build", help="build bottles on GitHub Actions")
    builder.add_argument("repository")
    builder.add_argument("release")
    builder.add_argument("assets", type=Path)
    args = parser.parse_args()

    try:
        configured = read_formulae()
        roots = (args.formulae or configured) if args.mode == "install" else configured
        if not set(roots) <= set(configured):
            raise ValueError("Each requested formula must appear in formulae.txt")
        if not roots:
            print("No formulae to process.")
            return 0
        base = release_base(args.repository)
        check_platform()
        if args.mode == "build":
            if (os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
                    or not re.fullmatch(r"bottles-[0-9]+-[0-9]+", args.release)):
                raise ValueError("Build mode requires the standard GitHub-hosted macOS workflow")
            # Fetches use a per-formula download cache. Read recipes from one
            # Git checkout so those caches cannot load newer API metadata.
            ENV["HOMEBREW_NO_INSTALL_FROM_API"] = "1"
            brew("tap", "--force", "homebrew/core")
        brew("update")
        plan = make_plan(roots, for_build=args.mode == "build")
        if args.mode == "install":
            return install(roots, plan, base)
        return build(roots, plan, base, args.release, args.assets.resolve())
    except (OSError, ValueError, subprocess.CalledProcessError, http.client.HTTPException) as error:
        print(f"intel-brew: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
