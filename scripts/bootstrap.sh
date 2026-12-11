#!/bin/sh
set -eu
umask 077

test -x .venv/bin/pre-commit
test -x .venv/bin/gitleaks
if git config --get core.hooksPath >/dev/null 2>&1; then
    echo 'Configuración externa de hooks detectada; la instalación se detuvo.' >&2
    exit 1
fi
hooks=$(git rev-parse --git-path hooks)
for hook in pre-commit.legacy pre-merge-commit pre-push; do
    destination="$hooks/$hook"
    if [ -L "$destination" ] || {
        [ -e "$destination" ] && ! cmp -s scripts/git-privacy-hook.sh "$destination"
    }; then
        echo 'Ya existe un hook nativo desconocido; la instalación se detuvo.' >&2
        exit 1
    fi
done
if [ -L "$hooks/pre-commit" ] || {
    [ -e "$hooks/pre-commit" ] && ! cmp -s "$hooks/pre-commit" "$hooks/wapptune-pre-commit.copy"
}; then
    echo 'Ya existe un pre-commit desconocido; la instalación se detuvo.' >&2
    exit 1
fi

# El hook de migración se ejecuta antes de que pre-commit gestione cambios locales.
.venv/bin/pre-commit install --hook-type pre-commit
install -m 700 "$hooks/pre-commit" "$hooks/wapptune-pre-commit.copy"
for hook in pre-commit.legacy pre-merge-commit pre-push; do
    install -m 700 scripts/git-privacy-hook.sh "$hooks/$hook"
done
