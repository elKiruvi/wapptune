"""Política explícita de archivos publicables y detección por contenido."""

import re
import unicodedata

PUBLIC_FILES = frozenset(
    """
    .dockerignore
    .editorconfig
    .env.example
    .github/dependabot.yml
    .github/pull_request_template.md
    .github/workflows/ci.yml
    .github/workflows/security.yml
    .gitignore
    .pre-commit-config.yaml
    .python-version
    AGENTS.md
    CHANGELOG.md
    CONTRIBUTING.md
    LICENSE
    Makefile
    PRIVACY.md
    README.md
    SECURITY.md
    docs/arquitectura.md
    docs/index.md
    docs/ingestion.md
    docs/instalacion.md
    docs/modelo.md
    docs/modelo_amenazas.md
    docs/roadmap.md
    docs/seguridad.md
    mkdocs.yml
    pyproject.toml
    scripts/bootstrap.sh
    scripts/git-privacy-hook.sh
    scripts/install-gitleaks.sh
    scripts/model-sandbox.sh
    src/wapptune/__init__.py
    src/wapptune/cli.py
    src/wapptune/hardware.py
    src/wapptune/ingestion/__init__.py
    src/wapptune/ingestion/commands.py
    src/wapptune/ingestion/formats.py
    src/wapptune/ingestion/importer.py
    src/wapptune/ingestion/parser.py
    src/wapptune/security/__init__.py
    src/wapptune/security/audit.py
    src/wapptune/security/consent.py
    src/wapptune/security/paths.py
    src/wapptune/security/policy.py
    src/wapptune/security/private.py
    src/wapptune/security/sandbox.py
    src/wapptune/training/__init__.py
    src/wapptune/training/base_model.py
    src/wapptune/training/benchmark.py
    src/wapptune/training/model.toml
    tests/integration/test_cli.py
    tests/integration/test_private_ingestion.py
    tests/security/test_audit.py
    tests/security/test_paths.py
    tests/unit/test_ingestion.py
    tests/unit/test_model.py
    uv.lock
    """.split()
)

GENERATED_PATHS = frozenset(
    {
        ".coverage",
        ".venv",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "htmlcov",
        "site",
        "build",
        "dist",
    }
)

MAX_BYTES = 96 * 1024
MAX_LOCK_BYTES = 2 * 1024 * 1024

# Prefijos de conversación: admite Android, iOS, marcas bidi y espacios Unicode.
CHAT_HEADER = re.compile(
    r"(?m)^\s*[\u200e\u200f]?\[?\d{1,4}[/.\-]\d{1,2}[/.\-]\d{1,4}"
    r",?\s+\d{1,2}:\d{2}(?::\d{2})?"
    r"(?:\s*[ap]\.?\s*m\.?)?\s*(?:\]\s*|\s+[-–]\s+)[^\n]+",
    re.IGNORECASE,
)
PERSONAL_DATA = (
    re.compile(r"[\w.+-]+@(?:[\w-]+\.)+[a-z]{2,}", re.IGNORECASE),
    re.compile(r"(?<![\w.-])\+\d{1,3}(?:[ .-]?\d){7,14}(?![\w.-])"),
    re.compile(r"\b(?:DNI|NIE|IBAN|pasaporte)\s*[:=]\s*[A-Z0-9 -]{7,30}\b", re.IGNORECASE),
    re.compile(r"(?<![\w.-])(?:\d[ -]?){13,19}(?![\w.-])"),
    re.compile(r"\bhttps?://(?:chat\.whatsapp\.com|wa\.me)/\S+", re.IGNORECASE),
)
PRIVATE_MARKERS = re.compile(
    r"(?mi)^\s*(?:WAPPTUNE_PRIVATE_DIR|participant_names|real_name|consent_record)"
    r"\s*[:=]\s*\S|"
    r"(?<![\w/])(?:/home/|/Users/|[A-Z]:\\Users\\)[\w .-]+[/\\]"
)
ACTIVATION_POINTER = "version https://git-lfs.github.com/spec/v1"


def size_limit(path: str) -> int:
    """Permite el lockfile reproducible mediante una excepción de tamaño exacta."""
    return MAX_LOCK_BYTES if path == "uv.lock" else MAX_BYTES


def content_issue(data: bytes) -> str | None:
    """Devuelve únicamente una categoría fija; nunca una coincidencia ni una ruta."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return "binario o codificación no autorizada"
    if any(unicodedata.category(char) == "Cc" and char not in "\n\r\t" for char in text):
        return "binario o caracteres de control"
    if text.startswith(ACTIVATION_POINTER) or data[257:262] == b"ustar":
        return "artefacto o archivo comprimido"
    if CHAT_HEADER.search(text):
        return "formato de exportación de conversación"
    if any(pattern.search(text) for pattern in PERSONAL_DATA):
        return "posible identificador personal"
    if PRIVATE_MARKERS.search(text):
        return "posible configuración privada"
    return None
