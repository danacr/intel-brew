# Intel Brew

Build missing Homebrew bottles on GitHub Actions for Intel Macs running macOS 26 Tahoe. The Mac refreshes Homebrew metadata and installs or upgrades the listed formulae from official bottles or checksum-verified GitHub Release assets. A formula waits when its bottle or a required dependency is unavailable.

## Run on GitHub

The project uses [danacr/intel-brew](https://github.com/danacr/intel-brew). While the repository is public, changes to `formulae.txt` queue a build automatically. The workflow also runs daily at 04:23 UTC and can be launched from the Actions tab. Public visibility exposes the package list, workflow logs, bottles, and source archives.

The workflow is gated on public repository visibility and uses the standard `macos-26-intel` runner. It publishes GitHub Releases without provisioning any infrastructure or using GitHub Actions artifact storage. GitHub provides free standard runner minutes for public repositories and documents a 2 GiB limit per release asset. [Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) · [macOS runner labels](https://github.blog/changelog/2026-02-26-macos-26-is-now-generally-available-for-github-hosted-runners/) · [GitHub Releases limits](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)

## Run on the Mac

Install [Homebrew](https://brew.sh/) at its default Intel prefix, `/usr/local`, and sign in with `gh auth login`. The command also accepts a GitHub token provided by Git's existing HTTPS credential helper. If you need to bootstrap GitHub CLI, use `brew install gh` once.

Add this alias to `~/.zshrc`, adjusting the checkout path if needed:

```zsh
alias ib="$HOME/Dev/intel-brew/scripts/intel-brew"
```

Open a new terminal and use these commands:

| Command | What it does |
| --- | --- |
| `ib update` | Refreshes Homebrew metadata, syncs the installed formula list, and queues a build if needed. |
| `ib upgrade` | Refreshes metadata, syncs the list, and upgrades outdated, unpinned core formulae using bottles only. Use `ib upgrade colima` to target one installed formula. |
| `ib install colima` | Runs a normal local first install, then syncs the resulting inventory. A first install can build from source. |
| `ib uninstall colima` | Uninstalls locally, then syncs the resulting inventory. |
| `ib autoremove` | Removes unused dependencies locally, then syncs the resulting inventory. |
| `ib sync` | Mirrors the current inventory after changes made with regular `brew` commands. |

The first sync replaces the original migration list with your installed stable Homebrew core formulae, including dependencies. Subsequent syncs add or remove entries to match what Homebrew has installed. Plain `brew` still works as usual, and the next `ib update`, `ib upgrade`, or `ib sync` picks up those changes. Casks, third-party taps, and HEAD-only installs are outside the bottle workflow. [Homebrew inventory documentation](https://docs.brew.sh/Homebrew-Inventory-and-SBOM)

Run `ib upgrade` again after GitHub publishes any pending bottles. Upgrades use official bottles where available and checksum-verified GitHub bottles where needed. The legacy `python3 scripts/bottles.py install danacr/intel-brew FORMULA` command can still bootstrap a formula from the migration list once its bottle is ready.

With a private repository, inventory sync and official-bottle upgrades continue. Packages that require a custom bottle stay pending while hosted builds are paused.

## Package choices

The initial list covers the requested MacPorts packages with Homebrew core counterparts. The Homebrew names for `docker-compose-plugin` and `pkgconfig` are `docker-compose` and `pkgconf`. The `lua` formula tracks current Lua, so keep the MacPorts copy for projects that require Lua 5.3. Homebrew marks `speedtest-cli` deprecated.

- **Azure CLI** uses a prebuilt Homebrew cask. After the bottle installer has installed `python@3.14`, run `brew install --cask --skip-cask-deps azure-cli` and use `brew upgrade --cask --skip-cask-deps azure-cli` for updates. [Azure CLI cask](https://formulae.brew.sh/cask/azure-cli)
- **Terraform** can use HashiCorp's own binary tap with `brew install hashicorp/tap/terraform`. That follows the current Terraform release. Keep the MacPorts copy if you need to stay on 1.16. [HashiCorp install instructions](https://developer.hashicorp.com/terraform/install)
- **Nmap** is outside the public bottle list. Keep the MacPorts copy or use Nmap's macOS installer. [Nmap downloads](https://nmap.org/download.html)

The runner builds for Tahoe and accepts official bottles for Tahoe or the platform-independent tag. It can therefore build a Tahoe bottle even when Homebrew ships a bottle for an older Intel macOS release. Custom bottles include a source archive with the upstream inputs and formula recipe. A failed build leaves the affected formula and its dependents pending while independently available packages can still be installed. A newer Homebrew recipe or dependency version can make a custom bottle pending until the next run.
