"""Prepara un modelo público fijado por revisión, licencia y sumas verificadas."""

import fcntl
import hashlib
import os
import shutil
import socket
import stat
import tempfile
import tomllib
from http.client import HTTPMessage
from importlib.resources import files
from pathlib import Path
from typing import IO, TypedDict, cast
from urllib.request import HTTPRedirectHandler, Request, build_opener

from wapptune.security.paths import UnsafePath, external_directory


class ModelBlocked(RuntimeError):
    """No se pudo preparar o verificar el modelo de forma segura."""


class PublicFile(TypedDict):
    """Metadatos revisados de un archivo público."""

    bytes: int
    sha256: str


class ModelSpec(TypedDict):
    """Identidad y archivos aprobados del modelo público."""

    repo: str
    revision: str
    license: str
    parameters: int
    files: dict[str, PublicFile]


def model_spec() -> ModelSpec:
    """Lee la configuración pública incluida en la distribución."""
    return cast(
        ModelSpec, tomllib.loads(files(__package__).joinpath("model.toml").read_text("utf-8"))
    )


def cache_root() -> Path:
    """Utiliza una caché sintética separada de cualquier ejecución privada."""
    if "WAPPTUNE_PRIVATE_DIR" in os.environ:
        raise ModelBlocked("Usa un entorno separado sin WAPPTUNE_PRIVATE_DIR.")
    default = Path.home() / ".cache" / "wapptune"
    path = Path(os.environ.get("WAPPTUNE_MODEL_CACHE", default))
    try:
        return external_directory(path, create=True)
    except UnsafePath as error:
        raise ModelBlocked(str(error)) from None


def file_verified(path: Path, expected: PublicFile) -> bool:
    """Verifica el tipo de archivo, su propietario, su tamaño y su SHA-256."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return False
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(source.fileno())
        return (
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.geteuid()
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_nlink == 1
            and info.st_size == expected["bytes"]
            and hashlib.file_digest(source, "sha256").hexdigest() == expected["sha256"]
        )


class HTTPSRedirect(HTTPRedirectHandler):
    """Conserva HTTPS incluso cuando el Hub delega el archivo a su CDN."""

    def redirect_request(
        self,
        req: Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> Request | None:
        if not newurl.startswith("https://"):
            raise ModelBlocked("La descarga intentó abandonar HTTPS.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_file(directory: Path, name: str, spec: ModelSpec) -> None:
    """Descarga el archivo publicado usando un temporal y un reemplazo atómico."""
    expected = spec["files"][name]
    url = f"https://huggingface.co/{spec['repo']}/resolve/{spec['revision']}/{name}?download=true"
    opener = build_opener(HTTPSRedirect())
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as output:
            temporary = Path(output.name)
            with opener.open(url, timeout=60) as response:  # noqa: S310
                remaining = expected["bytes"]
                while chunk := response.read(min(2**20, remaining + 1)):
                    if len(chunk) > remaining:
                        raise ModelBlocked("El servidor devolvió un archivo mayor de lo previsto.")
                    output.write(chunk)
                    remaining -= len(chunk)
        if not file_verified(temporary, expected):
            raise ModelBlocked("La descarga no coincide con el manifiesto público.")
        temporary.replace(directory / name)
    except OSError as error:
        description = getattr(error, "code", None)
        suffix = f" (HTTP {description})" if isinstance(description, int) else ""
        raise ModelBlocked(f"No se completó la descarga pública{suffix}.") from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def download() -> None:
    """Descarga únicamente los archivos aprobados y comprueba primero la licencia."""
    spec = model_spec()
    directory = external_directory(cache_root() / spec["revision"], create=True)
    fd = os.open(directory / ".download.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for name in ("LICENSE", *(key for key in spec["files"] if key != "LICENSE")):
            expected = spec["files"][name]
            if file_verified(directory / name, expected):
                continue
            if shutil.disk_usage(directory).free < expected["bytes"] + 128 * 2**20:
                raise ModelBlocked("Espacio insuficiente en la caché pública.")
            fetch_file(directory, name, spec)


def local_snapshot() -> Path:
    """Resuelve solo archivos locales íntegros; no intenta recuperarlos por red."""
    spec = model_spec()
    try:
        directory = external_directory(cache_root() / spec["revision"])
    except UnsafePath as error:
        raise ModelBlocked(str(error)) from None
    for name, expected in spec["files"].items():
        if not file_verified(directory / name, expected):
            raise ModelBlocked("Falta un archivo verificado; ejecuta la descarga pública.")
    return directory


def require_offline() -> None:
    """Verifica un entorno sin interfaces externas y desactiva las vías del Hub."""
    if any(name != "lo" for _, name in socket.if_nameindex()):
        raise ModelBlocked("Ejecuta el benchmark en un espacio de red aislado.")
    os.environ.update(
        HF_HUB_OFFLINE="1",
        HF_DATASETS_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        HF_HUB_DISABLE_IMPLICIT_TOKEN="1",  # noqa: S106  # Bandera, no credencial.
        USE_HUB_KERNELS="0",
        DO_NOT_TRACK="1",
        WANDB_MODE="disabled",
    )
