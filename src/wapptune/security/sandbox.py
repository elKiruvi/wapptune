"""Lanza un proceso privado con namespaces de Linux y montajes mínimos."""

import fcntl
import os
import shutil
import socket
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

from wapptune.security.paths import UnsafePath, open_directory, open_private_root, validate_boundary
from wapptune.security.private import private_path

ROOT = Path("/private")
SANDBOX_TMP = "/tmp"  # noqa: S108  # Montaje tmpfs independiente del anfitrión.


def require_isolation() -> None:
    """Verifica un namespace de red, PID y montaje distinto al del lanzador."""
    for name in ("net", "mnt", "pid"):
        before = os.environ.get(f"WAPPTUNE_NS_{name}")
        if not before or before == str(Path(f"/proc/self/ns/{name}").stat().st_ino):
            raise UnsafePath("No se pudo verificar el aislamiento del proceso privado.")
    if any(name != "lo" for _, name in socket.if_nameindex()):
        raise UnsafePath("El proceso privado tiene una interfaz de red externa.")
    # El aislamiento tampoco debe permitir una conexión al loopback del host.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.3)
        if probe.connect_ex(("192.0.2.1", 443)) == 0:
            raise UnsafePath("El proceso privado no está aislado de la red.")


def run_private(command: list[str], mounts: dict[str, bool]) -> int:
    """Monta las carpetas de la operación por descriptor, con bloqueo por espacio."""
    root_path = private_path()
    executable = shutil.which("bwrap", path="/usr/bin:/bin")
    if executable is None:
        raise UnsafePath("Bubblewrap no está disponible en el sistema.")
    prefix = Path(sys.prefix)
    if prefix == Path(sys.base_prefix):
        raise UnsafePath("Instala WappTune en un entorno virtual dedicado a ejecución privada.")
    command_line = [
        executable,
        "--die-with-parent",
        "--new-session",
        "--clearenv",
        "--cap-drop",
        "ALL",
        "--unshare-pid",
        "--unshare-net",
        "--unshare-ipc",
        "--unshare-uts",
        "--ro-bind",
        "/usr/lib",
        "/usr/lib",
        "--ro-bind-try",
        "/usr/lib64",
        "/usr/lib64",
        "--symlink",
        "usr/bin",
        "/bin",
        "--symlink",
        "usr/lib",
        "/lib",
        "--symlink",
        "usr/lib64",
        "/lib64",
        "--ro-bind-try",
        "/etc/ld.so.cache",
        "/etc/ld.so.cache",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--tmpfs",
        SANDBOX_TMP,
        "--setenv",
        "HOME",
        SANDBOX_TMP,
        "--setenv",
        "TMPDIR",
        SANDBOX_TMP,
        "--setenv",
        "DO_NOT_TRACK",
        "1",
        "--chdir",
        SANDBOX_TMP,
        "--perms",
        "0700",
        "--dir",
        str(ROOT),
        "--perms",
        "0700",
        "--dir",
        str(ROOT / "data"),
    ]
    # CPython conserva aquí el alias usado por la venv de UV.
    base_executable = Path(sys._base_executable)  # type: ignore[attr-defined]
    runtime = base_executable.parents[1]
    package = Path(__file__).resolve().parents[1]
    paths = [prefix, base_executable if runtime == Path("/usr") else runtime]
    if not package.is_relative_to(prefix):
        paths.append(package)
    for code_path in paths:
        validate_boundary(root_path, code_path.resolve())
        command_line.extend(("--ro-bind", str(code_path), str(code_path)))
    validate_boundary(root_path, Path("/usr"))
    for name in ("net", "mnt", "pid"):
        inode = Path(f"/proc/self/ns/{name}").stat().st_ino
        command_line.extend(("--setenv", f"WAPPTUNE_NS_{name}", str(inode)))

    with ExitStack() as stack:
        root = stack.enter_context(open_private_root(root_path))
        fcntl.flock(root, fcntl.LOCK_EX if any(mounts.values()) else fcntl.LOCK_SH)
        fds = []
        for path, writable in mounts.items():
            directory = root
            for component in path.split("/"):
                directory = stack.enter_context(open_directory(directory, component))
            fds.append(directory)
            command_line.extend(
                ("--bind-fd" if writable else "--ro-bind-fd", str(directory), str(ROOT / path))
            )
        command_line.extend(("--", sys.executable, "-I", "-B", "-m", "wapptune.cli", "_private"))
        result = subprocess.run(  # noqa: S603
            [*command_line, *command],
            pass_fds=tuple(fds),
            stderr=subprocess.DEVNULL,
            check=False,
        )
    if result.returncode not in {0, 3}:
        raise UnsafePath("Bubblewrap no pudo iniciar o completar el entorno privado.")
    return 1 if result.returncode == 3 else 0
