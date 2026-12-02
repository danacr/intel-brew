# Intel Brew

Build missing Homebrew bottles on GitHub Actions for Intel Macs running macOS 26 Tahoe. The Mac refreshes Homebrew metadata and installs or upgrades the listed formulae from official bottles or checksum-verified GitHub Release assets. A formula waits when its bottle or a required dependency is unavailable.

## Run on GitHub

Create a **public** GitHub repository and push this project to its default branch. In **Actions → Build Intel Homebrew bottles**, choose **Run workflow** for the initial release. Later checks run daily at 04:23 UTC. The repository, workflow logs, package list, bottles, and source archives are public.

The workflow is gated on public repository visibility and uses the standard `macos-26-intel` runner. It publishes GitHub Releases without provisioning any infrastructure or using GitHub Actions artifact storage. GitHub provides free standard runner minutes for public repositories and documents a 2 GiB limit per release asset. [Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) · [macOS runner labels](https://github.blog/changelog/2026-02-26-macos-26-is-now-generally-available-for-github-hosted-runners/) · [GitHub Releases limits](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)

## Run on the Mac

Install [Homebrew](https://brew.sh/) at its default Intel prefix, `/usr/local`, and make sure `brew` and Python 3.9 or later are on your path. From this checkout, run:

```sh
python3 scripts/bottles.py install OWNER/REPO
```

You can pass formula names from [formulae.txt](formulae.txt) to run a smaller migration first:

```sh
python3 scripts/bottles.py install OWNER/REPO gh colima
```

Use the same command for subsequent upgrades. Plain `brew update` refreshes Homebrew and its metadata. This project runs that command and then handles package upgrades with bottle-only installs. Keep MacPorts available during the migration, and put Homebrew's `/usr/local/bin` ahead of `/opt/local/bin` when ready to test the replacements. [Homebrew commands](https://docs.brew.sh/Manpage.html)

## Package choices

The initial list covers the requested MacPorts packages with Homebrew core counterparts. The Homebrew names for `docker-compose-plugin` and `pkgconfig` are `docker-compose` and `pkgconf`. The `lua` formula tracks current Lua, so keep the MacPorts copy for projects that require Lua 5.3. Homebrew marks `speedtest-cli` deprecated.

- **Azure CLI** uses a prebuilt Homebrew cask. After the bottle installer has installed `python@3.14`, run `brew install --cask --skip-cask-deps azure-cli` and use `brew upgrade --cask --skip-cask-deps azure-cli` for updates. [Azure CLI cask](https://formulae.brew.sh/cask/azure-cli)
- **Terraform** can use HashiCorp's own binary tap with `brew install hashicorp/tap/terraform`. That follows the current Terraform release. Keep the MacPorts copy if you need to stay on 1.16. [HashiCorp install instructions](https://developer.hashicorp.com/terraform/install)
- **Nmap** is outside the public bottle list. Keep the MacPorts copy or use Nmap's macOS installer. [Nmap downloads](https://nmap.org/download.html)

Edit `formulae.txt` to manage other Homebrew core formulae. The runner builds for Tahoe and accepts official bottles for Tahoe or the platform-independent tag. It can therefore build a Tahoe bottle even when Homebrew ships a bottle for an older Intel macOS release. Custom bottles include a source archive with the upstream inputs and formula recipe. A failed build leaves the affected formula and its dependents pending while independently available packages can still be installed. A newer Homebrew recipe or dependency version can make a custom bottle pending until the next run.
