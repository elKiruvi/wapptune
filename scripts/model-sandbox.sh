#!/bin/sh
set -eu
umask 077

if [ -n "${WAPPTUNE_PRIVATE_DIR+x}" ]; then
    echo 'Abre un entorno público sin WAPPTUNE_PRIVATE_DIR.' >&2
    exit 1
fi
root=$(git rev-parse --show-toplevel)
cd "$root"
python="$root/.venv/bin/python"
# Conserva la ruta usada por el enlace de la venv, incluido el alias de versión de UV.
runtime=$("$python" -I -c 'import sys; from pathlib import Path; print(Path(sys._base_executable).parents[1])')
cache="$HOME/.cache/wapptune"
WAPPTUNE_MODEL_CACHE="$cache" "$python" -I -c \
    'from wapptune.training.base_model import cache_root; cache_root()'

case "${1:-}" in
    download)
        shift
        test "$#" -eq 0
        set -- --bind "$cache" "$cache" --ro-bind /etc/resolv.conf /etc/resolv.conf \
            --ro-bind /etc/ssl /etc/ssl -- "$python" -I -m wapptune.cli model download
        ;;
    benchmark)
        shift
        set -- --unshare-net --ro-bind "$cache" "$cache" \
            --ro-bind-try /sys/bus/pci /sys/bus/pci \
            --ro-bind-try /sys/devices /sys/devices \
            --dev-bind /dev/nvidia0 /dev/nvidia0 \
            --dev-bind /dev/nvidiactl /dev/nvidiactl \
            --dev-bind /dev/nvidia-uvm /dev/nvidia-uvm \
            --dev-bind-try /dev/nvidia-uvm-tools /dev/nvidia-uvm-tools \
            -- "$python" -I -m wapptune.cli model benchmark "$@"
        ;;
    *)
        echo 'Uso: sh scripts/model-sandbox.sh download|benchmark [lora|qlora]' >&2
        exit 2
        ;;
esac

exec bwrap --die-with-parent --unshare-pid --new-session --clearenv \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib \
    --symlink usr/lib64 /lib64 --ro-bind-try /etc/ld.so.cache /etc/ld.so.cache \
    --proc /proc --dev /dev --tmpfs /tmp --ro-bind "$root" "$root" \
    --ro-bind "$runtime" "$runtime" --chdir "$root" \
    --setenv HOME /tmp --setenv TMPDIR /tmp --setenv PATH /usr/bin \
    --setenv WAPPTUNE_MODEL_CACHE "$cache" --setenv HF_HUB_DISABLE_TELEMETRY 1 \
    --setenv HF_HUB_DISABLE_IMPLICIT_TOKEN 1 --setenv DO_NOT_TRACK 1 "$@"
