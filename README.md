# Intel Brew

Mirror an Intel Mac’s installed Homebrew core formulae to GitHub and upgrade them from prebuilt bottles. The Mac uses compatible official Homebrew bottles and fetches custom bottles built by GitHub Actions when they match the current formula and dependencies.

## [Notice of macOS x86_64 (Intel) architecture deprecation](https://blog.github.com/changelog/2025-09-19-github-actions-macos-13-runner-image-is-closing-down/#notice-of-macos-x86_64-intel-architecture-deprecation)

Apple has discontinued support for the x86_64 (Intel) architecture. GitHub will no longer support this architecture on macOS after the macOS 15 runner image is retired in Fall 2027. You should begin migrating your workloads to arm64-based (Apple Silicon) runners as soon as possible to prepare for this eventual deprecation.

### Long-term build plan

When GitHub retires its hosted Intel runner, Intel Brew plans to move bottle builds to a dedicated Intel Mac running macOS Tahoe. The project will maintain an Intel-compatible Homebrew version and the formulae it builds, and will continue publishing bottles to GitHub Releases for `ibrew upgrade`.

## Quick start

Use Intel macOS 26 Tahoe with Homebrew installed at `/usr/local`. Sign in to GitHub with `gh auth login` or use your existing GitHub HTTPS credential helper. For the default checkout location, add this alias to `~/.zshrc` and open a new terminal.

```zsh
alias ibrew="$HOME/Dev/intel-brew/scripts/intel-brew"
```

```zsh
ibrew upgrade
```

`ibrew upgrade` refreshes Homebrew metadata and installs available bottles for outdated, unpinned formulae. Use `ibrew update` to check build status and refresh metadata without installing upgrades. Use `ibrew install colima` for a local first install and `ibrew remove colima` to uninstall it. A formula with a missing bottle waits for publication.

## Documentation

| Guide | Covers |
| --- | --- |
| [Using Intel Brew on your Mac](docs/mac.md) | Setup, commands, inventory sync, and MacPorts migration |
| [Operating GitHub Actions](docs/github.md) | Free-runner configuration, release assets, and troubleshooting |
| [Maintaining the code](docs/maintenance.md) | Repository layout, dependency planning, manifest format, and local checks |

Project instructions live in [AGENTS.md](AGENTS.md). [CODEX.md](CODEX.md) links Codex sessions to the relevant maintenance guidance.
