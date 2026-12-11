"""Casos sintéticos de límites de almacenamiento en Linux."""

from pathlib import Path

import pytest

from wapptune.security.paths import UnsafePath, external_directory, validate_boundary


def test_rejects_relative_traversal_and_repository_overlap() -> None:
    repository = Path("/proyectos/codigo")
    for path in (Path("relativa"), Path("/proyectos/../otra"), repository / "datos"):
        with pytest.raises(UnsafePath):
            validate_boundary(path, repository)
    with pytest.raises(UnsafePath):
        validate_boundary(repository.parent, repository)
    assert validate_boundary(Path("/espacio/local"), repository) == Path("/espacio/local")


def test_rejects_unsafe_ancestors(tmp_path: Path) -> None:
    # El directorio temporal general es escribible por terceros y se rechaza.
    path = tmp_path / "externo"
    path.mkdir(mode=0o700)
    if tmp_path.is_relative_to("/tmp"):  # noqa: S108  # Solo se comprueba un ancestro.
        with pytest.raises(UnsafePath, match="permisos"):
            external_directory(path)
