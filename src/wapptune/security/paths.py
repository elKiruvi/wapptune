"""Validación de rutas antes de utilizar un espacio externo al código."""

import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class UnsafePath(ValueError):
    """La ruta no cumple el límite de almacenamiento."""


def validate_boundary(path: Path, repository: Path | None = None) -> Path:
    """Rechaza rutas relativas, ambiguas o que se solapen con el repositorio."""
    if not path.is_absolute() or path.anchor != "/" or ".." in path.parts or path == Path("/"):
        raise UnsafePath("Se requiere una ruta absoluta sin componentes de retroceso.")
    if repository and (path.is_relative_to(repository) or repository.is_relative_to(path)):
        raise UnsafePath("El almacenamiento externo no puede solaparse con el repositorio.")
    return path


def external_directory(path: Path, *, create: bool = False) -> Path:
    """Valida propietario, permisos y ancestros sin recorrer su contenido."""
    path = validate_boundary(path)
    chain = [*reversed(path.parents), path]
    for component in chain:
        try:
            info = component.lstat()
        except FileNotFoundError:
            if component != path or not create:
                raise UnsafePath("Falta un directorio externo requerido.") from None
            path.mkdir(mode=0o700)
            info = path.lstat()
        permissions = stat.S_IMODE(info.st_mode)
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid not in {0, os.geteuid()}
            or permissions & 0o022
        ):
            raise UnsafePath("Un directorio tiene un enlace, propietario o permisos inseguros.")
        try:
            (component / ".git").lstat()
        except FileNotFoundError:
            continue
        raise UnsafePath("El almacenamiento externo no puede estar dentro de Git.")
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise UnsafePath("El directorio externo debe ser propio y tener permisos 700.")
    return path


DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def _marker(directory: int, name: str) -> bool:
    try:
        os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def _reject_git(directory: int) -> None:
    if _marker(directory, ".git") or all(
        _marker(directory, name) for name in ("HEAD", "objects", "refs")
    ):
        raise UnsafePath("El espacio privado no puede estar dentro de Git.")


@contextmanager
def open_directory(
    parent: int, name: str, *, create: bool = False, private: bool = True
) -> Iterator[int]:
    """Abre y valida un componente relativo sin seguir enlaces."""
    if not name or "/" in name or name in {".", ".."}:
        raise UnsafePath("Componente de ruta no permitido.")
    if create:
        try:
            os.mkdir(name, mode=0o700, dir_fd=parent)
        except FileExistsError:
            pass
    try:
        fd = os.open(name, DIRECTORY_FLAGS, dir_fd=parent)
    except OSError:
        raise UnsafePath("Falta un directorio seguro o hay un enlace no permitido.") from None
    try:
        info = os.fstat(fd)
        mode = stat.S_IMODE(info.st_mode)
        if private:
            allowed = info.st_uid == os.geteuid() and mode == 0o700
        else:
            # Un directorio sticky de root protege las entradas de otros propietarios.
            sticky = info.st_uid == 0 and bool(mode & stat.S_ISVTX)
            allowed = info.st_uid in {0, os.geteuid()} and (not mode & 0o022 or sticky)
        if not allowed:
            raise UnsafePath("Propietario o permisos de directorio inseguros.")
        _reject_git(fd)
        yield fd
    finally:
        os.close(fd)


@contextmanager
def open_private_root(path: Path, *, create: bool = False) -> Iterator[int]:
    """Desciende por descriptores y conserva la identidad de la raíz autorizada."""
    from contextlib import ExitStack

    validate_boundary(path)
    for base in (Path.cwd(), Path(__file__).resolve().parent):
        repository = next((p for p in (base, *base.parents) if (p / ".git").exists()), None)
        if repository:
            validate_boundary(path, repository)
    with ExitStack() as stack:
        fd = os.open("/", DIRECTORY_FLAGS)
        stack.callback(os.close, fd)
        relative = path.parts[1:]
        for index, name in enumerate(relative):
            fd = stack.enter_context(
                open_directory(fd, name, create=create, private=index == len(relative) - 1)
            )
        yield fd
