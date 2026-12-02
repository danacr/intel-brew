# Using Intel Brew on your Mac

[Repository home](../README.md)

## Setup

1. Install Homebrew on Intel macOS 26 Tahoe at the default prefix, `/usr/local`. Make sure `brew` is on your path and `brew --cellar` prints `/usr/local/Cellar`. [Homebrew installation](https://docs.brew.sh/Installation.html)
2. Use `gh auth login` or a GitHub token returned by Git’s HTTPS credential helper. The account needs permission to update the repository’s inventory and dispatch the workflow. If you need GitHub CLI, install it once with `brew install gh`.
3. Add the alias below to `~/.zshrc`, using the actual checkout path. Open a new terminal or run `source ~/.zshrc`. You can also invoke `scripts/intel-brew` directly from the checkout.

```zsh
alias ibrew="$HOME/Dev/intel-brew/scripts/intel-brew"
```

The command defaults to `danacr/intel-brew`. Set `INTEL_BREW_REPO=OWNER/REPO` to use another compatible project repository.

## Commands

| Command | What happens |
| --- | --- |
| `ibrew upgrade` | Refreshes metadata, syncs inventory, upgrades from bottles, and requests a build for pending upgrades. Run `ibrew upgrade colima` to target one installed formula. |
| `ibrew install colima` | Runs a local first install and automatically syncs after it succeeds. A first install can build from source. |
| `ibrew remove colima` | Uninstalls locally and automatically syncs after it succeeds. Dependencies still present on the Mac stay in the inventory. |

The first sync replaces the original migration seed on GitHub with installed stable `homebrew/core` formula names, including dependencies. Inventory changes update [`formulae.txt`](../formulae.txt) on the default branch and trigger a build in a public repository. The next `ibrew` command also picks up changes from plain `brew` commands. Casks, third-party taps, and HEAD-only installations are outside the mirror. [Homebrew inventory documentation](https://docs.brew.sh/Homebrew-Inventory-and-SBOM)

If some upgrades are pending, `ibrew upgrade` installs available independent upgrades and returns a nonzero status. Run it again after the [GitHub workflow](github.md) publishes matching bottles. A private repository can still mirror the inventory and use official bottles while hosted builds are paused.

## Migrating from MacPorts

Keep MacPorts available until you have tested its replacements. Put `/usr/local/bin` ahead of `/opt/local/bin` when you want to test Homebrew’s copies.

- Use `docker-compose` for the MacPorts `docker-compose-plugin` package and `pkgconf` for `pkgconfig`.
- Homebrew’s `lua` tracks current Lua. Keep the MacPorts copy for projects pinned to Lua 5.3.
- Homebrew marks the seeded `speedtest-cli` formula deprecated.
- For Azure CLI, install the cask’s Python dependency first. The original seed includes `python@3.14`. With that dependency installed, use `brew install --cask --skip-cask-deps azure-cli` and `brew upgrade --cask --skip-cask-deps azure-cli`. [Azure CLI cask](https://formulae.brew.sh/cask/azure-cli)
- For Terraform, use `brew install hashicorp/tap/terraform` for HashiCorp’s current packaged release. Keep the MacPorts copy if your projects require Terraform 1.16. [HashiCorp installation](https://developer.hashicorp.com/terraform/install)
- For Nmap, the original migration seed left it with MacPorts or the upstream macOS installer. [Nmap downloads](https://nmap.org/download.html)
