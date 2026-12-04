# Maintaining the code

[Repository home](../README.md)

## Repository layout

| Path | Responsibility |
| --- | --- |
| [`scripts/intel-brew`](../scripts/intel-brew) | Mac CLI, inventory discovery, GitHub credential lookup, inventory writes, and build dispatch |
| [`scripts/bottles.py`](../scripts/bottles.py) | Platform checks, dependency planning, bottle creation, manifest validation, and bottle-only installation |
| [`scripts/prepare-runner.sh`](../scripts/prepare-runner.sh) | Fresh Intel Homebrew prefix and isolated build settings on the hosted runner |
| [`formulae.txt`](../formulae.txt) | Build inventory seeded during migration and replaced by the Mac’s inventory sync |
| [`.github/workflows/bottles.yml`](../.github/workflows/bottles.yml) | Runner selection, triggers, and GitHub Release publication |

## Inventory and bottle lifecycle

1. The Mac reads `brew info --formula --json=v2 --installed` and writes sorted formula names to the default branch when the inventory changes. The Contents API update uses the previous file SHA.
2. The workflow reads that inventory and expands runtime dependencies. Source builds also include build dependencies, which the runner installs before building each dependent formula.
3. For each formula, the planner hashes its version and revision, version scheme, recipe checksum, official bottle checksum, disabled status, and runtime dependency identities. Build and install mode use the same runtime identity.
4. The workflow publishes a manifest with schema `1`, platform `tahoe`, a release tag, the build environment identifier, and per-formula entries. An entry is `official`, `custom`, or `unavailable`. Custom entries carry filenames and SHA-256 checksums for the bottle and source archive. Release asset names may be sanitized while the local filename retains Homebrew’s expected spelling.
5. The Mac checks the manifest entry against its current plan and verifies the downloaded bottle’s checksum. It installs available dependencies in order using Homebrew’s bottle flags. Missing or stale bottles leave the affected upgrades pending.

## Checks

The CLI help and syntax checks can run without Homebrew or GitHub credentials.

```sh
scripts/intel-brew --help
python3 scripts/bottles.py --help
python3 -c 'import ast, pathlib; paths = ("scripts/intel-brew", "scripts/bottles.py"); [ast.parse(pathlib.Path(path).read_text(), filename=path) for path in paths]'
git diff --check
```

For sync changes, exercise additions, removals, an empty inventory, and an unchanged inventory with test data. For bottle changes, exercise dependency order, private-repository behavior, absent or stale manifests, and checksum rejection. A full install check needs Intel macOS Tahoe, Homebrew at the default Intel prefix, and matching published assets. Use the [GitHub guide](github.md) for workflow and release verification.
