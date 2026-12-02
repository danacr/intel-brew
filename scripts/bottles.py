#!/usr/bin/env python3
"""Build and install Homebrew bottles for Intel macOS Tahoe."""

import argparse
import hashlib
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
import urllib.error
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
TAG = "tahoe"
CELLAR = "/usr/local/Cellar"
SCHEMA = 1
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
    if not names:
        raise ValueError("Add at least one formula to formulae.txt")
    return list(dict.fromkeys(names))


def check_platform():
    if platform.system() != "Darwin" or platform.machine() != "x86_64":
        raise ValueError("This project requires Intel macOS Tahoe")
    if platform.mac_ver()[0].split(".")[0] != "26":
        raise ValueError("This project requires Intel macOS Tahoe")
    if brew("--cellar", capture=True).strip() != CELLAR:
        raise ValueError(f"This project requires the default Homebrew Cellar at {CELLAR}")


def make_plan(roots):
    direct = {}

    def visit(name):
        if name in direct:
            return
        lines = brew("deps", "--formula", "--direct", "--full-name", name, capture=True)
        direct[name] = [
            dep.removeprefix("homebrew/core/")
            for dep in lines.splitlines() if dep.strip()
        ]
        for dep in direct[name]:
            visit(dep)

    for name in roots:
        visit(name)
    info = json.loads(brew("info", "--formula", "--json=v2", *direct, capture=True))
    formulae = {f["name"]: f for f in info["formulae"] if f["tap"] == "homebrew/core"}
    entries = {}
    visiting = set()

    def entry(name):
        if name in entries:
            return entries[name]
        if name in visiting:
            raise ValueError(f"Dependency cycle involving {name}")
        if name not in formulae:
            raise ValueError(f"{name} must be a canonical Homebrew core formula")
        visiting.add(name)
        info = formulae[name]
        files = info.get("bottle", {}).get("stable", {}).get("files", {})
        official = None
        for tag in (TAG, "all"):
            candidate = files.get(tag)
            if candidate and candidate["cellar"] in (CELLAR, ":any", ":any_skip_relocation"):
                official = candidate["sha256"]
                break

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
            "official": official,
            "disabled": info["disabled"],
            "pinned": info["pinned"],
            "installed": [keg["version"] for keg in info["installed"]],
        }
        visiting.remove(name)
        return entries[name]

    for name in roots:
        entry(name)
    return entries


def release_base(repo):
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("Use OWNER/REPO for the public GitHub repository")
    return f"https://github.com/{repo}/releases"


def download(url, path=None):
    with urllib.request.urlopen(url, timeout=90) as response:
        if path is None:
            return json.load(response)
        with path.open("wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)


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


def make_bottle(name, item, assets):
    with tempfile.TemporaryDirectory(prefix="intel-brew-build-") as directory:
        work = Path(directory)
        cache = work / "source-cache"
        source_env = {**ENV, "HOMEBREW_CACHE": str(cache)}
        brew("fetch", "--formula", "--build-bottle", "--retry", name, env=source_env)

        if any((Path(CELLAR) / name).glob("*/INSTALL_RECEIPT.json")):
            brew("uninstall", "--formula", "--ignore-dependencies", name)
        brew("install", "--formula", "--build-bottle", "--no-ask", name)
        recipe = Path(CELLAR) / name / item["version"] / ".brew" / f"{name}.rb"
        brew("bottle", "--no-rebuild", name, cwd=work)
        bottles = list(work.glob("*.bottle.tar.gz"))
        if len(bottles) != 1:
            raise ValueError(f"Expected one bottle for {name}")
        bottle = bottles[0]
        expected = f"{name}--{item['version']}."
        if bottle.name not in (f"{expected}{TAG}.bottle.tar.gz", f"{expected}all.bottle.tar.gz"):
            raise ValueError(f"Unexpected bottle filename: {bottle.name}")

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
        shutil.move(bottle, assets / bottle.name)
        shutil.move(source, assets / source.name)
        return {"file": bottle.name, "sha256": digest, "source": source.name}


def build(plan, base, release, assets):
    previous = latest_manifest(base)
    if previous:
        previous_entries = previous["entries"]
        if set(previous_entries) == set(plan) and all(
            previous_entries[name].get("id") == item["id"]
            and previous_entries[name].get("kind") in ("official", "custom")
            for name, item in plan.items()
        ):
            print("The latest release already covers this dependency graph.")
            return

    if any(not item["official"] and not item["disabled"] for item in plan.values()):
        # brew bottle requires the core tap on disk, even when installs use the API.
        brew("tap", "--force", "homebrew/core")

    assets.mkdir()
    entries = {}
    for name, item in plan.items():
        result = {"id": item["id"], "kind": "unavailable"}
        entries[name] = result
        if item["disabled"]:
            print(f"{name}: disabled by Homebrew", file=sys.stderr)
            continue
        if any(entries[dep]["kind"] == "unavailable" for dep in item["deps"]):
            print(f"{name}: waiting for a dependency", file=sys.stderr)
            continue
        try:
            if item["official"]:
                brew("install", "--formula", "--force-bottle", "--ignore-dependencies", "--no-ask", name)
                result["kind"] = "official"
            else:
                result.update(make_bottle(name, item, assets), kind="custom")
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            print(f"{name}: {error}", file=sys.stderr)
    if not any(item["kind"] != "unavailable" for item in entries.values()):
        raise ValueError("No formula could be bottled or installed from Homebrew")

    manifest = {"schema": SCHEMA, "platform": TAG, "release": release, "entries": entries}
    (assets / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def install(roots, plan, base):
    published = None
    if any(not item["official"] for item in plan.values()):
        published = latest_manifest(base)
    targets = {}
    errors = {}
    for name, item in plan.items():
        reason = next((f"dependency {dep} is unavailable" for dep in item["deps"] if dep in errors), None)
        if item["disabled"]:
            reason = "disabled by Homebrew"
        if item["pinned"] and item["version"] not in item["installed"]:
            reason = "pinned at a different version"
        if not item["installed"] and not item["official"] and not published:
            reason = reason or "no bottle release yet"
        if reason:
            errors[name] = reason
        elif item["version"] in item["installed"] or item["official"]:
            targets[name] = None
        else:
            bottle = published["entries"].get(name, {}) if published else {}
            stem = f"{name}--{item['version']}"
            expected_files = {f"{stem}.{tag}.bottle.tar.gz" for tag in (TAG, "all")}
            if (bottle.get("kind") != "custom" or bottle.get("id") != item["id"]
                    or bottle.get("file") not in expected_files
                    or not re.fullmatch(r"[0-9a-f]{64}", bottle.get("sha256", ""))):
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
            download(f"{base}/download/{published['release']}/{path.name}", path)
            if sha256(path) != bottle["sha256"]:
                raise ValueError(f"Checksum mismatch for {path.name}")
            paths[name] = path

        for name, item in plan.items():
            if name not in needed or item["version"] in item["installed"]:
                continue
            flags = [] if name in roots or item["installed"] else ["--as-dependency"]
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
        base = release_base(args.repository)
        check_platform()
        brew("update")
        plan = make_plan(roots)
        if args.mode == "install":
            return install(roots, plan, base)
        if (os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
                or not re.fullmatch(r"bottles-[0-9]+-[0-9]+", args.release)):
            raise ValueError("Build mode requires the standard GitHub-hosted macOS workflow")
        build(plan, base, args.release, args.assets.resolve())
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"intel-brew: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
