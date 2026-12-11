#!/bin/sh
set -eu
umask 077

version=8.30.1
digest=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb
if [ "$(uname -s)/$(uname -m)" != "Linux/x86_64" ]; then
    echo 'Instalación automática de Gitleaks disponible solo en Linux x86-64.' >&2
    exit 1
fi
test -d .venv/bin
scratch=$(mktemp -d)
trap 'rm -f "$scratch/release.tar.gz" "$scratch/gitleaks"; rmdir "$scratch"' EXIT
url="https://github.com/gitleaks/gitleaks/releases/download/v$version"
curl --disable --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
    "$url/gitleaks_${version}_linux_x64.tar.gz" -o "$scratch/release.tar.gz"
printf '%s  %s\n' "$digest" "$scratch/release.tar.gz" | sha256sum --check --status
tar -xOzf "$scratch/release.tar.gz" gitleaks > "$scratch/gitleaks"
install -m 700 "$scratch/gitleaks" .venv/bin/gitleaks
