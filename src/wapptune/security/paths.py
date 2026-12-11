"""Validación de rutas antes de utilizar un espacio externo al código."""

import os
import stat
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
