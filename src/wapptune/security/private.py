"""Operaciones acotadas por descriptor para el almacenamiento privado local."""

import json
import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from wapptune.security.paths import UnsafePath, open_directory, open_private_root

LAYOUT = {
    "data": ("01_raw", "02_intermediate", "03_primary", "04_features", "05_model_input"),
    **dict.fromkeys(
        (
            "config",
            "consent",
            "profiles",
            "metadata",
            "reports",
            "models",
            "evaluations",
            "sessions",
            "logs",
            "cache",
            "tmp",
        ),
        (),
    ),
}


def private_path() -> Path:
    """Obtiene la configuración de la cuenta privada, sin leer sus archivos."""
    if "OPENCODE_SESSION_ID" in os.environ:
        raise UnsafePath("Ejecuta los comandos privados fuera de OpenCode.")
    if os.geteuid() == 0:
        raise UnsafePath("Usa una cuenta privada sin privilegios de administrador.")
    value = os.environ.get("WAPPTUNE_PRIVATE_DIR")
    if value is not None:
        return Path(value)
    return Path.home() / ".local" / "share" / "wapptune"


def initialize() -> None:
    """Crea la estructura de forma idempotente y verifica la que ya existe."""
    with open_private_root(private_path(), create=True) as root:
        for name, children in LAYOUT.items():
            with open_directory(root, name, create=True) as parent:
                for child in children:
                    with open_directory(parent, child, create=True):
                        pass


def file_stat(fd: int) -> os.stat_result:
    """Comprueba el archivo abierto, no la ruta usada para llegar a él."""
    info = os.fstat(fd)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.geteuid()
        or info.st_nlink != 1
        or stat.S_IMODE(info.st_mode) != 0o600
    ):
        raise UnsafePath("Archivo no regular, enlazado o sin permisos privados.")
    return info


@contextmanager
def read_file(directory: int, name: str) -> Iterator[BinaryIO]:
    """Abre solo archivos propios y ordinarios con una única entrada de directorio."""
    if "/" in name or not name or name in {".", ".."}:
        raise UnsafePath("Nombre de archivo fuera del directorio autorizado.")
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        file_stat(stream.fileno())
        yield stream


def read_json(directory: int, name: str, *, limit: int = 1024 * 1024) -> object:
    """Lee metadatos privados con un límite explícito."""
    with read_file(directory, name) as stream:
        data = stream.read(limit + 1)
        if len(data) > limit:
            raise UnsafePath("El archivo de configuración o metadatos supera el límite.")
        return json.loads(data)


@contextmanager
def staged_file(directory: int) -> Iterator[tuple[str, BinaryIO]]:
    """Prepara un archivo nuevo de modo exclusivo y elimina el temporal al salir."""
    name = f".pendiente-{uuid4().hex}"
    fd = os.open(
        name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory
    )
    try:
        with os.fdopen(fd, "wb") as stream:
            file_stat(stream.fileno())
            yield name, stream
    finally:
        try:
            os.unlink(name, dir_fd=directory)
        except FileNotFoundError:
            pass


def flush_file(stream: BinaryIO) -> None:
    """Verifica modos y sincroniza contenido antes de hacerlo visible."""
    stream.flush()
    file_stat(stream.fileno())
    os.fsync(stream.fileno())


def write_json(directory: int, name: str, value: object, *, replace: bool = False) -> None:
    """Publica JSON mediante renombrado atómico, con reemplazo solo si se pide."""
    with staged_file(directory) as (temporary, stream):
        stream.write(json.dumps(value, ensure_ascii=False).encode("utf-8") + b"\n")
        flush_file(stream)
        if replace:
            os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
        else:
            publish_file(directory, temporary, name)
        os.fsync(directory)


def publish_file(directory: int, temporary: str, name: str) -> None:
    """Instala un temporal sin posibilidad de sobrescribir otro resultado."""
    os.link(temporary, name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
    os.unlink(temporary, dir_fd=directory)
