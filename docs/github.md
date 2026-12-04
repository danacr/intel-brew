# Operating GitHub Actions

[Repository home](../README.md)

## Runner and billing

The [bottle workflow](../.github/workflows/bottles.yml) uses the standard `macos-26-intel` GitHub-hosted runner. The job runs only for public repositories and their default branch. GitHub provides free standard runner compute for public repositories. The workflow stores output in GitHub Releases, where each asset must be smaller than 2 GiB. Public visibility exposes the inventory, workflow logs, bottles, and source archives. [Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) · [Standard runners](https://docs.github.com/en/actions/how-tos/write-workflows/choose-where-workflows-run/choose-the-runner-for-a-job) · [Release limits](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)

## Running and checking the workflow

- A push that changes [`formulae.txt`](../formulae.txt) triggers the workflow. The schedule also runs daily at 04:23 UTC.
- For a manual run, open [Actions](https://github.com/danacr/intel-brew/actions/workflows/bottles.yml), choose **Run workflow**, and select the default branch. The workflow serializes bottle builds.
- Check the **Build missing bottles** step for the first failing recipe or dependency. The workflow fails if any requested formula is unavailable. It still publishes completed bottles from a partial build.
- Check the **Publish completed assets** step and the [latest release](https://github.com/danacr/intel-brew/releases/latest) to confirm publication. The workflow uploads to a draft before promoting the completed release. A covered dependency graph can produce a successful run without a new release.

The job sets the runner image’s `/usr/local` contents aside and starts with a fresh Homebrew checkout at the same Intel prefix. It verifies that the starting inventory and tap list are empty, and uses a job-specific cache and configuration. The job uses macOS and the runner’s Xcode tools to build the requested formulae and their dependencies. [GitHub-hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)

The runner accepts official `tahoe` and `all` bottles that fit the Intel Cellar. It builds missing formulae with their build dependencies and publishes custom bottles, matching source archives, and `manifest.json`. A release tag has the form `bottles-<run-id>-<attempt>`.

The runner updates a Homebrew Core Git checkout before planning. Planning, source fetching, and bottling then use that same checkout, including when a source download uses a separate cache. Before compiling, the runner installs Homebrew’s bottle tooling and retries transient setup failures. It installs declared build and download dependencies first, then lets Homebrew put those tools on the build path.

The runner reuses bottles and their matching source archives from the previous release when the formula recipe and runtime dependency identities match. It checks each reused bottle’s SHA-256 and rebuilds from source if reuse fails. Temporary GitHub download failures are retried.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The job is skipped | Check repository visibility and the branch. A private repository pauses the hosted build. |
| A formula is waiting for a dependency | Search the build log for the first error in the dependency chain. Other formulae can still publish. |
| An upgrade reports no matching GitHub bottle | Check the latest release manifest for the formula. A new Homebrew revision, recipe, or runtime dependency can make a previous bottle stale. |
| The build appears to use a runner package or tap | Check **Prepare clean Intel Homebrew** for the empty-inventory verification. |
| Publication fails with `gh: command not found` | Check **Preserve the runner’s GitHub CLI**. The workflow copies the preinstalled executable to `RUNNER_TEMP` for the publishing step. |
| A download fails checksum verification | Check the run and matching release assets before retrying. The installer aborts before invoking Homebrew for the pending install plan. |
