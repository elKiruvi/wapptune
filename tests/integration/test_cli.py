"""Prueba los comandos básicos sin instalar ni utilizar un modelo."""

import os
import subprocess
import sys


def invoke(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, "-I", "-m", "wapptune.cli", *args],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "HF_HUB_OFFLINE": "1", "DO_NOT_TRACK": "1"},
    )


def test_help_version_and_doctor() -> None:
    assert "Conversaciones privadas" in invoke("--help").stdout
    assert invoke("--version").stdout.strip() == "WappTune 0.1.0"
    result = invoke("doctor")
    assert result.returncode == 0
    assert "RAM disponible" in result.stdout


def test_rejects_unknown_command() -> None:
    result = invoke("train")
    assert result.returncode == 2
    assert "Comando no reconocido" in result.stderr
