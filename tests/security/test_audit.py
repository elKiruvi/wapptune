"""Regresiones del índice, del historial y de los patrones, con datos ficticios."""

import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from wapptune.security.audit import AuditBlocked, push_tips, run_audit


def git_at(path: Path, *args: str) -> bytes:
    """Ejecuta Git exclusivamente sobre el repositorio temporal de la prueba."""
    executable = shutil.which("git")
    assert executable
    return subprocess.run(  # noqa: S603
        [executable, *args], cwd=path, capture_output=True, check=True
    ).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Iterator[Path]:
    git_at(tmp_path, "init", "-b", "main")
    git_at(tmp_path, "config", "user.name", "WappTune Tests")
    git_at(tmp_path, "config", "user.email", "test" + "@" + "example.invalid")
    previous = os.umask(0o077)
    try:
        yield tmp_path
    finally:
        os.umask(previous)


@pytest.mark.parametrize(
    ("name", "payload", "message"),
    [
        ("conversacion.txt", b"ficticio", "Ruta fuera"),
        ("conf.local.toml", b"ficticio", "Ruta fuera"),
        ("modelo.safetensors", b"ficticio", "Ruta fuera"),
        ("README.md", b"\x00zip", "binario"),
        ("README.md", b"PK\x03\x04", "binario"),
        ("README.md", b"x" * (96 * 1024 + 1), "tamaño"),
        ("README.md", b"9/3/99, 18:35 - P1: Hola\n", "conversación"),
        ("README.md", b"[9/3/99, 6:35:11 p. m.] P1: Hola\n", "conversación"),
        ("README.md", b"persona" + b"@" + b"example.invalid", "identificador"),
        ("README.md", b"version https://git-lfs.github.com/spec/v1", "artefacto"),
        ("README.md", b"WAPPTUNE_PRIVATE_DIR" + b"=/salida", "configuración privada"),
    ],
)
def test_stage_blocks(repo: Path, name: str, payload: bytes, message: str) -> None:
    (repo / name).write_bytes(payload)
    git_at(repo, "add", "--", name)
    with pytest.raises(AuditBlocked, match=message):
        run_audit("staged", repo)


def test_validates_index_even_after_clean_worktree(repo: Path) -> None:
    payload = b"AKIA" + b"J6FD3DF2WD2V5N4Q\n"
    path = repo / "README.md"
    path.write_bytes(payload)
    git_at(repo, "add", "--", path.name)
    path.write_text("Documento de prueba 🛰️", encoding="utf-8")
    with pytest.raises(AuditBlocked, match="Gitleaks") as failure:
        run_audit("check", repo)
    assert payload.decode().strip() not in str(failure.value)
    assert path.name not in str(failure.value)


def test_blocks_symlink_and_hardlink(repo: Path) -> None:
    source = repo / "LICENSE"
    source.write_text("sintético", encoding="utf-8")
    target = repo / "README.md"
    target.symlink_to(source)
    git_at(repo, "add", "--", target.name)
    with pytest.raises(AuditBlocked, match="Objeto Git"):
        run_audit("staged", repo)
    target.unlink()
    os.link(source, target)
    with pytest.raises(AuditBlocked, match="Tipo de archivo"):
        run_audit("check", repo)


def test_ignored_data_blocked_without_contents(repo: Path) -> None:
    (repo / ".gitignore").write_text("private/\n", encoding="utf-8")
    hidden = repo / "private"
    hidden.mkdir(mode=0o000)
    try:
        with pytest.raises(AuditBlocked, match="ruta ignorada"):
            run_audit("audit", repo)
    finally:
        hidden.chmod(0o700)


def test_push_checks_deleted_content_in_ancestors(repo: Path) -> None:
    path = repo / "README.md"
    path.write_text("1/1/99, 00:10 - P1: Sintético\n", encoding="utf-8")
    git_at(repo, "add", "--", path.name)
    git_at(repo, "commit", "-m", "chore: prueba temporal")
    path.write_text("Solo texto sintético público\n", encoding="utf-8")
    git_at(repo, "add", "--", path.name)
    git_at(repo, "commit", "-m", "chore: actualizar prueba temporal")
    tip = git_at(repo, "rev-parse", "HEAD").strip()
    update = b"refs/heads/main " + tip + b" refs/heads/main " + b"0" * len(tip)
    with pytest.raises(AuditBlocked, match="conversación"):
        run_audit("push", repo, [update])
    with pytest.raises(AuditBlocked, match="conversación"):
        run_audit("audit", repo)


def test_push_rejects_tags_and_malformed_updates() -> None:
    with pytest.raises(AuditBlocked, match="referencias"):
        push_tips([b"linea incompleta"])
    with pytest.raises(AuditBlocked, match="política"):
        push_tips([b"refs/tags/v1 " + b"a" * 40 + b" refs/tags/v1 " + b"0" * 40])


def test_only_public_dependabot_trailer_is_excluded_from_history(repo: Path) -> None:
    subject = "chore: prueba de la firma automática"
    address = "support" + "@" + "github.com"
    signoff = f"Signed-off-by: dependabot[bot] <{address}>"
    git_at(repo, "commit", "--allow-empty", "-m", subject, "-m", signoff)
    run_audit("audit", repo)

    git_at(repo, "commit", "--allow-empty", "-m", subject, "-m", f"Otro contenido: {address}")
    with pytest.raises(AuditBlocked, match="identificador"):
        run_audit("audit", repo)
