"""Comandos privados, con ayuda estática y sin imprimir entradas del usuario."""

import argparse
import json
import os
import sys
from contextlib import ExitStack
from typing import Never, cast

from wapptune.ingestion.formats import DateOrder, ImportIssue, Platform
from wapptune.ingestion.importer import (
    DEFAULT_FILE_BYTES,
    MAX_FILE_BYTES,
    MAX_FILES,
    ImportOptions,
    ingest,
    inventory,
    load_participants,
    save_participants,
    scan_files,
)
from wapptune.security.consent import load_consent, register, require_consent, revoke
from wapptune.security.paths import UnsafePath, open_directory, open_private_root
from wapptune.security.private import initialize
from wapptune.security.sandbox import ROOT, require_isolation, run_private

HELP = """Comandos privados (Linux, cuenta separada, fuera de OpenCode):

  wapptune init-private
  wapptune consent register --confirm-p1 --confirm-p2 --accept-policy
                             [--allow-training] [--allow-simulation]
  wapptune consent status | revoke
  wapptune data participants                 Lee el mapa P1/P2 como JSON por stdin.
  wapptune data inspect ARCHIVO [ARCHIVO ...] [--date-order dmy|mdy]
                        [--platform android|ios] [--max-bytes N]
  wapptune data ingest ARCHIVO [ARCHIVO ...]  Admite las mismas opciones que inspect.
  wapptune data status

El espacio se selecciona con WAPPTUNE_PRIVATE_DIR. Usa nombres opacos de archivo
en data/01_raw y no introduzcas nombres de personas en argumentos.
"""

MOUNTS = {
    ("consent", "register"): {"consent": True},
    ("consent", "status"): {"consent": False},
    ("consent", "revoke"): {"consent": True},
    ("data", "participants"): {"consent": False, "config": True},
    ("data", "inspect"): {
        "consent": False,
        "config": False,
        "data/01_raw": False,
        "tmp": True,
    },
    ("data", "ingest"): {
        "consent": False,
        "config": False,
        "data/01_raw": False,
        "tmp": True,
        "data/02_intermediate": True,
        "reports": True,
    },
    ("data", "status"): {"data/02_intermediate": False},
}


class PrivateParser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        raise UnsafePath("Argumentos inválidos. Consulta wapptune data --help.") from None


def arguments(command: tuple[str, str], options: list[str]) -> argparse.Namespace:
    parser = PrivateParser(add_help=False, allow_abbrev=False)
    if command == ("consent", "register"):
        parser.add_argument("--confirm-p1", action="store_true", required=True)
        parser.add_argument("--confirm-p2", action="store_true", required=True)
        parser.add_argument("--accept-policy", action="store_true", required=True)
        parser.add_argument("--allow-training", action="store_true")
        parser.add_argument("--allow-simulation", action="store_true")
    if command in {("data", "inspect"), ("data", "ingest")}:
        parser.add_argument("files", nargs="+")
        parser.add_argument("--date-order", choices=("dmy", "mdy"))
        parser.add_argument("--platform", choices=("android", "ios"))
        parser.add_argument("--max-bytes", type=int, default=DEFAULT_FILE_BYTES)
    args = parser.parse_args(options)
    if command in {("data", "inspect"), ("data", "ingest")} and (
        not 1 <= len(args.files) <= MAX_FILES or not 1 <= args.max_bytes <= MAX_FILE_BYTES
    ):
        raise UnsafePath("Máximo de 32 archivos y un límite de hasta 256 MiB por archivo.")
    return args


def private_command(argv: list[str], *, worker: bool = False) -> int:
    """Separa el lanzamiento de la ejecución dentro de Bubblewrap."""
    try:
        os.umask(0o077)
        if not worker and any(item in {"--help", "-h"} for item in argv):
            print(HELP, end="")
            return 0
        if argv == ["init-private"] and not worker:
            initialize()
            print("Espacio privado inicializado.")
            return 0
        if len(argv) < 2:
            raise UnsafePath("Consulta wapptune data --help.")
        command = (argv[0], argv[1])
        mounts = MOUNTS.get(command)
        if mounts is None:
            raise UnsafePath("Comando privado desconocido.")
        args = arguments(command, argv[2:])
        if not worker:
            return run_private(argv, mounts)
        require_isolation()
        with ExitStack() as stack:
            root = stack.enter_context(open_private_root(ROOT))
            directories = {}
            for path in mounts:
                directory = root
                for part in path.split("/"):
                    directory = stack.enter_context(open_directory(directory, part))
                if not mounts[path] and not os.fstatvfs(directory).f_flag & os.ST_RDONLY:
                    raise UnsafePath("Un montaje privado que debía ser de solo lectura no lo es.")
                directories[path] = directory
            result = operate(command, args, directories)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except ImportIssue as issue:
        detail = f" (línea {issue.line})" if issue.line else ""
        print(f"Operación bloqueada: {issue}{detail}", file=sys.stdout if worker else sys.stderr)
    except UnsafePath as error:
        print(f"Operación bloqueada: {error}", file=sys.stdout if worker else sys.stderr)
    except (ValueError, OSError, RecursionError):
        print(
            "Operación bloqueada: entrada, permisos o escritura no válidos.",
            file=sys.stdout if worker else sys.stderr,
        )
    return 3 if worker else 1


def operate(
    command: tuple[str, str], args: argparse.Namespace, directories: dict[str, int]
) -> dict[str, object]:
    if command == ("data", "status"):
        batches, digests, records = inventory(directories["data/02_intermediate"])
        return {"lotes": batches, "archivos": len(digests), "registros": records}
    consent = directories["consent"]
    match command:
        case ("consent", "register"):
            register(consent, training=args.allow_training, simulation=args.allow_simulation)
            return {"estado": "consentimiento registrado"}
        case ("consent", "revoke"):
            revoke(consent)
            return {"estado": "consentimiento revocado"}
        case ("consent", "status"):
            record = load_consent(consent)
            if record is None:
                return {"estado": "sin registro"}
            return {
                "estado": "revocado" if record["revoked_at"] else "vigente",
                "procesamiento": record["processing"],
                "entrenamiento": record["training"],
                "simulacion": record["simulation"],
                "politica": record["policy"],
            }
        case ("data", "participants"):
            require_consent(consent)
            if sys.stdin.isatty():
                raise UnsafePath("Redirige el JSON preparado con un editor privado; no lo pegues.")
            payload = sys.stdin.buffer.read(65537)
            if len(payload) > 65536:
                raise UnsafePath("El mapa de participantes supera el límite.")
            save_participants(directories["config"], json.loads(payload))
            return {"estado": "asignación guardada"}
    require_consent(consent)
    names = load_participants(directories["config"])
    options = ImportOptions(
        args.files,
        cast(DateOrder | None, args.date_order),
        cast(Platform | None, args.platform),
        args.max_bytes,
    )
    raw, scratch = directories["data/01_raw"], directories["tmp"]
    if command == ("data", "inspect"):
        report, _ = scan_files(raw, scratch, options, names, set(), None)
        if report["ambiguous"]:
            raise ImportIssue("registro_desconocido", "Hay registros de origen desconocido.")
        sources = cast(list[dict[str, object]], report["files"])
        return {
            "formatos": [source["format"] for source in sources],
            "registros": report["records"],
            "participantes": report["human_participants"],
            "asignacion_confirmada": names is not None,
        }
    if names is None:
        raise UnsafePath("Confirma la asignación de P1 y P2 antes de importar.")
    report = ingest(
        raw, scratch, directories["data/02_intermediate"], directories["reports"], options, names
    )
    return {"registros": report["records"], "archivos_repetidos": report["repeated"]}
