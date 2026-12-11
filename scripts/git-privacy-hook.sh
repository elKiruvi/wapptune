#!/bin/sh
set -eu
umask 077

# El mismo guard se instala por separado para cada entrada nativa de Git.
case "${0##*/}" in
    pre-commit.legacy|pre-merge-commit) scope=check ;;
    pre-push) scope=push ;;
    *) exit 1 ;;
esac
if [ ! -x .venv/bin/python ] || [ -n "${SKIP:-}" ]; then
    echo 'Hook bloqueado: comprueba el entorno de desarrollo y la configuración.' >&2
    exit 1
fi
exec .venv/bin/python -I -m wapptune.cli security "$scope"
