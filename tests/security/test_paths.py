"""Casos sintéticos de límites de almacenamiento en Linux."""

from pathlib import Path

import pytest

from wapptune.security.consent import load_consent, register, require_consent, revoke
from wapptune.security.paths import (
    UnsafePath,
    external_directory,
    open_private_root,
    validate_boundary,
)
from wapptune.security.private import initialize, write_json
from wapptune.security.sandbox import require_isolation


def test_rejects_relative_traversal_and_repository_overlap() -> None:
    repository = Path("/proyectos/codigo")
    for path in (Path("relativa"), Path("/proyectos/../otra"), repository / "datos"):
        with pytest.raises(UnsafePath):
            validate_boundary(path, repository)
    with pytest.raises(UnsafePath):
        validate_boundary(repository.parent, repository)
    assert validate_boundary(Path("/espacio/local"), repository) == Path("/espacio/local")


def test_rejects_unsafe_ancestors(tmp_path: Path) -> None:
    ancestor = tmp_path / "compartido"
    ancestor.mkdir()
    ancestor.chmod(0o770)
    path = ancestor / "externo"
    path.mkdir(mode=0o700)
    with pytest.raises(UnsafePath, match="permisos"):
        external_directory(path)


def test_private_root_refuses_git_symlink_and_unsafe_modes(tmp_path: Path) -> None:
    public = tmp_path / "publico"
    public.mkdir(mode=0o700)
    (public / ".git").mkdir()
    with pytest.raises(UnsafePath, match="Git"), open_private_root(public / "privado", create=True):
        pass
    assert not (public / "privado").exists()
    linked = tmp_path / "enlace"
    linked.symlink_to(public, target_is_directory=True)
    with (
        pytest.raises(UnsafePath, match="enlace"),
        open_private_root(linked / "nuevo", create=True),
    ):
        pass
    wrong_mode = tmp_path / "compartido"
    wrong_mode.mkdir()
    wrong_mode.chmod(0o750)
    with pytest.raises(UnsafePath, match="permisos"), open_private_root(wrong_mode):
        pass


def test_incomplete_consent_and_missing_sandbox(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    consent = tmp_path / "consent"
    consent.mkdir(mode=0o700)
    with open_private_root(consent) as directory:
        assert load_consent(directory) is None
        write_json(directory, "autorizacion.json", {"processing": True, "participants": ["P1"]})
        with pytest.raises(UnsafePath, match="incompleto"):
            load_consent(directory)
    monkeypatch.delenv("WAPPTUNE_NS_net", raising=False)
    with pytest.raises(UnsafePath, match="aislamiento"):
        require_isolation()


def test_consent_controls_future_use_separately_and_revoke_is_idempotent(tmp_path: Path) -> None:
    directory = tmp_path / "consent"
    directory.mkdir(mode=0o700)
    with open_private_root(directory) as fd:
        with pytest.raises(UnsafePath, match="autorización"):
            require_consent(fd)
        register(fd, training=False, simulation=True)
        require_consent(fd)
        record = load_consent(fd)
        assert record is not None
        assert record["processing"] and record["simulation"] and not record["training"]
        revoke(fd)
        revoked = load_consent(fd)
        revoke(fd)
        assert load_consent(fd) == revoked
        with pytest.raises(UnsafePath, match="vigente"):
            require_consent(fd)


def test_synthetic_initialization_does_not_replace_existing_layout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "privado"
    monkeypatch.setenv("WAPPTUNE_PRIVATE_DIR", str(root))
    monkeypatch.delenv("OPENCODE_SESSION_ID", raising=False)
    initialize()
    path = root / "data/01_raw"
    inode = path.stat().st_ino
    initialize()
    assert path.stat().st_ino == inode
    (root / "config").chmod(0o755)
    with pytest.raises(UnsafePath, match="permisos"):
        initialize()
