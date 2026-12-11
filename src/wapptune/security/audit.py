"""Audita el working tree, el índice y las revisiones sin mostrar hallazgos."""

import os
import re
import shutil
import stat
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

from wapptune.security.paths import UnsafePath, validate_boundary
from wapptune.security.policy import (
    GENERATED_PATHS,
    MAX_BYTES,
    PUBLIC_FILES,
    content_issue,
    size_limit,
)

OID = re.compile(rb"(?:[a-f0-9]{40}|[a-f0-9]{64})")
MODES = {b"100644", b"100755"}
DEPENDABOT_SIGNOFF = b"Signed-off-by: dependabot[bot] <support" + b"@" + b"github.com>"


class AuditBlocked(RuntimeError):
    """La inspección encontró un riesgo o no pudo terminar."""


def git(root: Path, *args: str) -> bytes:
    """Obtiene únicamente la salida esperada de Git y nunca expone stderr."""
    executable = shutil.which("git")
    if executable is None:
        raise AuditBlocked("Git no está disponible.")
    result = subprocess.run(  # noqa: S603
        [executable, "--no-replace-objects", *args],
        cwd=root,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"},
        capture_output=True,
        timeout=60,
        check=False,
    )
    if result.returncode:
        raise AuditBlocked("Git no pudo completar la inspección.")
    return result.stdout


def records(output: bytes) -> list[bytes]:
    """Lee registros de Git delimitados por NUL sin interpretar nombres."""
    if output and not output.endswith(b"\0"):
        raise AuditBlocked("Respuesta de Git incompleta.")
    return output.split(b"\0")[:-1]


def allowed_path(raw: bytes) -> str:
    """Acepta exclusivamente rutas exactas del manifiesto."""
    try:
        path = raw.decode("ascii")
    except UnicodeDecodeError:
        raise AuditBlocked("Ruta fuera de la lista de publicación.") from None
    if path not in PUBLIC_FILES:
        raise AuditBlocked("Ruta fuera de la lista de publicación.")
    return path


def read_worktree(root: Path, path: str) -> bytes:
    """Abre cada componente con O_NOFOLLOW, y limita la lectura del archivo."""
    parts = PurePosixPath(path).parts
    parent = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for name in parts[:-1]:
            child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            os.close(parent)
            parent = child
        descriptor = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or info.st_mode & 0o022
                or info.st_uid != os.geteuid()
            ):
                raise AuditBlocked("Tipo de archivo, propietario o permisos inseguros.")
            limit = size_limit(path)
            if info.st_size > limit:
                raise AuditBlocked("El archivo supera el tamaño autorizado.")
            data = stream.read(limit + 1)
            if len(data) > limit:
                raise AuditBlocked("El archivo supera el tamaño autorizado.")
            return data
    finally:
        os.close(parent)


class RepositoryAudit:
    """Aplica la misma política a los bytes del índice, Git y el working tree."""

    def __init__(self, start: Path) -> None:
        try:
            self.root = Path(os.fsdecode(git(start, "rev-parse", "--show-toplevel").strip()))
            if not self.root.is_absolute() or not self.root.is_dir():
                raise AuditBlocked("No se pudo identificar el repositorio.")
            scanner = Path(sys.executable).parent / "gitleaks"
            executable = str(scanner) if scanner.is_file() else shutil.which("gitleaks")
            if executable is None:
                raise AuditBlocked("Gitleaks no está disponible.")
            self.scanner = Path(executable).resolve(strict=True)
            # Trabaja desde un directorio sin reglas ni excepciones del repositorio.
            self.scanner_base = self.scanner.parent
            self.checked_blobs: set[bytes] = set()
        except (OSError, subprocess.SubprocessError) as error:
            raise AuditBlocked("No se pudo inicializar la auditoría.") from error

    def inspect_bytes(self, data: bytes) -> None:
        """Corre ambas capas; descarta los detalles incluso si el escáner falla."""
        if issue := content_issue(data):
            raise AuditBlocked(f"Contenido bloqueado: {issue}.")
        result = subprocess.run(  # noqa: S603
            [
                str(self.scanner),
                "stdin",
                "--redact=100",
                "--no-banner",
                "--ignore-gitleaks-allow",
                "--gitleaks-ignore-path=/dev/null",
                "--exit-code=42",
            ],
            cwd=self.scanner_base,
            env={"GITLEAKS_CONFIG_TOML": "[extend]\nuseDefault = true\n"},
            input=data,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=20,
            check=False,
        )
        if result.returncode == 42:
            raise AuditBlocked("Gitleaks detectó un posible secreto.")
        if result.returncode:
            raise AuditBlocked("Gitleaks no pudo completar el escaneo.")

    def inspect_blob(self, mode: bytes, oid: bytes, raw_path: bytes) -> None:
        """Valida rutas y modos inclusive cuando Git comparte un blob."""
        path = allowed_path(raw_path)
        if mode not in MODES or not OID.fullmatch(oid):
            raise AuditBlocked("Objeto Git no autorizado (enlace, submódulo o conflicto).")
        object_id = oid.decode("ascii")
        if int(git(self.root, "cat-file", "-s", object_id)) > size_limit(path):
            raise AuditBlocked("El archivo supera el tamaño autorizado.")
        if oid not in self.checked_blobs:
            self.inspect_bytes(git(self.root, "cat-file", "blob", object_id))
            self.checked_blobs.add(oid)

    def index(self) -> None:
        """Valida todo el índice, incluso los archivos agregados en commits previos."""
        for entry in records(git(self.root, "ls-files", "--stage", "-z")):
            details, raw_path = entry.split(b"\t", 1)
            mode, oid, stage = details.split()
            if stage != b"0":
                raise AuditBlocked("Hay un conflicto sin resolver en el índice.")
            self.inspect_blob(mode, oid, raw_path)

    def worktree(self) -> None:
        """No abre archivos no autorizados ni recorre directorios privados ignorados."""
        if configured := os.environ.get("WAPPTUNE_PRIVATE_DIR"):
            validate_boundary(Path(configured), self.root)
        ignored = records(
            git(
                self.root,
                "ls-files",
                "--others",
                "--ignored",
                "--exclude-standard",
                "--directory",
                "-z",
            )
        )
        for raw in ignored:
            ignored_path = PurePosixPath(os.fsdecode(raw.rstrip(b"/")))
            generated = (
                ignored_path.parts[0] in GENERATED_PATHS or "__pycache__" in ignored_path.parts
            )
            if not generated or (self.root / ignored_path).is_symlink():
                raise AuditBlocked("Hay una ruta ignorada fuera de las salidas permitidas.")
        paths = set(
            records(git(self.root, "ls-files", "--cached", "--others", "--exclude-standard", "-z"))
        )
        for raw in sorted(paths):
            path = allowed_path(raw)
            try:
                data = read_worktree(self.root, path)
            except FileNotFoundError:
                # El índice y el historial se verifican por separado aunque se borre una copia.
                continue
            self.inspect_bytes(data)

    def history(self, tips: Iterable[str] = ()) -> None:
        """Comprueba árboles completos, mensajes y ancestros de todas las puntas."""
        if git(self.root, "rev-parse", "--is-shallow-repository").strip() != b"false":
            raise AuditBlocked("Se requiere un historial Git completo.")
        selected = list(tips) or ["--all"]
        for commit in git(self.root, "rev-list", *selected).splitlines():
            if not OID.fullmatch(commit):
                raise AuditBlocked("Revisión de Git no válida.")
            revision = commit.decode("ascii")
            message = git(self.root, "show", "-s", "--format=%B", revision)
            if len(message) > MAX_BYTES:
                raise AuditBlocked("Mensaje de commit demasiado grande.")
            # Solo se excluye el trailer exacto de la cuenta pública de automatización.
            self.inspect_bytes(
                b"".join(
                    line
                    for line in message.splitlines(keepends=True)
                    if line.rstrip(b"\r\n") != DEPENDABOT_SIGNOFF
                )
            )
            for entry in records(git(self.root, "ls-tree", "-r", "-z", revision)):
                details, raw_path = entry.split(b"\t", 1)
                mode, kind, oid = details.split()
                if kind != b"blob":
                    raise AuditBlocked("El historial contiene un objeto no autorizado.")
                self.inspect_blob(mode, oid, raw_path)


def push_tips(lines: Iterable[bytes]) -> list[str]:
    """Analiza las referencias reales de pre-push; la fase 0 admite solo ramas."""
    tips = []
    for line in lines:
        fields = line.split()
        if len(fields) != 4:
            raise AuditBlocked("Git no entregó las referencias del push.")
        _, local, destination, previous = fields
        if (
            not OID.fullmatch(local)
            or not OID.fullmatch(previous)
            or len(local) != len(previous)
            or not destination.startswith(b"refs/heads/")
        ):
            raise AuditBlocked("La operación de push está fuera de la política.")
        if local != b"0" * len(local):
            tips.append(local.decode("ascii"))
    return tips


def run_audit(scope: str, start: Path, lines: Iterable[bytes] = ()) -> None:
    """Ejecuta el alcance solicitado y falla en cerrado ante errores operativos."""
    try:
        audit = RepositoryAudit(start)
        if scope in {"audit", "check", "push"}:
            audit.worktree()
        audit.index()
        if scope == "audit":
            audit.history()
        elif scope == "push" and (tips := push_tips(lines)):
            audit.history(tips)
    except UnsafePath as error:
        raise AuditBlocked(str(error)) from None
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise AuditBlocked("No se pudo completar la validación local.") from error
