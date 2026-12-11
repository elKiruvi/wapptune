"""Diagnóstico técnico acotado, sin guardar resultados."""

import os
import platform
import shutil
import subprocess
from pathlib import Path


def tool_output(tool: str, *arguments: str) -> str | None:
    """Obtiene la salida de una consulta técnica sin imprimir errores del sistema."""
    executable = shutil.which(tool)
    if executable is None:
        return None
    try:
        result = subprocess.run(  # noqa: S603
            [executable, *arguments], capture_output=True, timeout=8, check=False, text=True
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def diagnosis() -> list[str]:
    """Resume la plataforma y la GPU sin identificar el equipo."""
    result = [
        f"Sistema: {platform.system()} {platform.release()} ({platform.machine()})",
        f"Python: {platform.python_version()}",
        f"CPU lógicas disponibles: {len(os.sched_getaffinity(0))}",
        f"Disco libre actual: {shutil.disk_usage(Path.cwd()).free / 2**30:.1f} GiB",
    ]
    if platform.system() == "Linux":
        memory = Path("/proc/meminfo").read_text(encoding="ascii").splitlines()
        for label, key in (
            ("RAM total", "MemTotal:"),
            ("RAM disponible", "MemAvailable:"),
            ("Swap libre", "SwapFree:"),
        ):
            if row := next((line for line in memory if line.startswith(key)), None):
                result.append(f"{label}: {int(row.split()[1]) / 2**20:.1f} GiB")
    gpu = tool_output(
        "nvidia-smi",
        "--query-gpu=name,memory.total,memory.free,driver_version,compute_cap",
        "--format=csv,noheader",
    )
    result.append("GPU NVIDIA, VRAM total/libre, controlador, capacidad de cómputo:")
    result.append(gpu or "Sin una GPU NVIDIA verificable mediante nvidia-smi.")
    return result
