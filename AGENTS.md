# Repository instructions

Intel Brew mirrors stable Homebrew core formulae from an Intel macOS 26 Tahoe Mac and uses GitHub Releases to supply missing bottles. Start with the [README](README.md) and open the [maintenance guide](docs/maintenance.md) for code ownership, interfaces, and checks.

## Project constraints

- Keep `scripts/intel-brew` as the shell alias entry point and `scripts/bottles.py` as the shared installer and builder.
- Expose `ibrew update`, `ibrew upgrade`, `ibrew install`, and `ibrew remove`. Handle metadata refresh, inventory sync, and build requests within these commands.
- Keep `ibrew upgrade` bottle-only. First installs use ordinary local Homebrew installation.
- Treat [`formulae.txt`](formulae.txt) as a generated inventory after migration. Preserve sync for additions, removals, and an empty inventory.
- Keep hosted builds on the standard `macos-26-intel` runner behind the public-repository and default-branch checks. Use GitHub Releases for publishing. A private repository can sync inventory and use official bottles without dispatching builds.
- Keep the runtime formula identity compatible between builders and installers, and retain checksum verification before installing a custom bottle.

## Documentation and verification

Update the relevant guide when a command, workflow trigger, supported platform, or release format changes. Keep README focused on entry points. Use the checks in the [maintenance guide](docs/maintenance.md#checks) and report which behaviors were verified locally or on GitHub.
