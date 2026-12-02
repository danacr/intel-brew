#!/bin/bash
set -euo pipefail

if [[ "${GITHUB_ACTIONS:-}" != true || "${RUNNER_ENVIRONMENT:-}" != github-hosted ||
      "$(/usr/bin/uname -m)" != x86_64 ||
      "$(/usr/bin/sw_vers -productVersion)" != 26.* ]]; then
  echo "This setup requires a GitHub-hosted Intel macOS Tahoe runner." >&2
  exit 1
fi

prefix=/usr/local
state="$(/usr/bin/mktemp -d "${RUNNER_TEMP:?}/intel-brew.XXXXXX")"
backup="$state/image-prefix"
/bin/mkdir "$backup" "$state/cache" "$state/logs" "$state/config" "$state/tmp"
if [[ "$(/usr/bin/stat -f %d "$prefix")" != "$(/usr/bin/stat -f %d "$backup")" ]]; then
  echo "The runner backup must be on the same filesystem as /usr/local." >&2
  exit 1
fi

# Keep the runner image's files aside and start with an empty Intel prefix.
shopt -s dotglob nullglob
for entry in "$prefix"/*; do
  /usr/bin/sudo -n /bin/mv "$entry" "$backup/"
done
if [[ -e /etc/homebrew/brew.env || -L /etc/homebrew/brew.env ]]; then
  /usr/bin/sudo -n /bin/mv /etc/homebrew/brew.env "$state/system-brew.env"
fi

/usr/bin/sudo -n /usr/bin/install -d -m 0755 -o "$(/usr/bin/id -un)" -g "$(/usr/bin/id -gn)" \
  "$prefix/Homebrew" "$prefix/bin" "$prefix/Cellar" "$prefix/Caskroom" "$prefix/etc" "$prefix/include" \
  "$prefix/lib" "$prefix/opt" "$prefix/sbin" "$prefix/share" "$prefix/var" "$prefix/Frameworks"

export PATH="$prefix/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export HOMEBREW_CACHE="$state/cache"
export HOMEBREW_LOGS="$state/logs"
export HOMEBREW_TEMP="$state/tmp"
export XDG_CONFIG_HOME="$state/config"
export HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_ANALYTICS=1

/usr/bin/git -c core.autocrlf=false -c core.symlinks=true clone --quiet \
  --branch 7.0.18 https://github.com/Homebrew/brew.git "$prefix/Homebrew"
/usr/bin/git -C "$prefix/Homebrew" switch --quiet -c stable
/bin/ln -s ../Homebrew/bin/brew "$prefix/bin/brew"

# Bootstrap Homebrew's runtime before capturing its inventory.
brew tap >/dev/null
formulae="$(brew list --formula)"
casks="$(brew list --cask)"
taps="$(brew tap)"
if [[ "$(brew --cellar)" != "$prefix/Cellar" || -n "$formulae$casks$taps" ]]; then
  echo "Expected a clean Homebrew installation at /usr/local." >&2
  exit 1
fi

printf '%s\n' \
  "HOMEBREW_CACHE=$HOMEBREW_CACHE" "HOMEBREW_LOGS=$HOMEBREW_LOGS" \
  "HOMEBREW_TEMP=$HOMEBREW_TEMP" "XDG_CONFIG_HOME=$XDG_CONFIG_HOME" >> "${GITHUB_ENV:?}"
echo "Verified an empty Intel Homebrew prefix, with no formulae, casks, or taps."
