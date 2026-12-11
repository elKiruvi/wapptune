"""Comandos en español para el diagnóstico, la auditoría y las pruebas sintéticas."""

import json
import sys
from importlib.metadata import version
from pathlib import Path

from wapptune.hardware import diagnosis
from wapptune.security.audit import AuditBlocked, run_audit
from wapptune.security.paths import UnsafePath

HELP = """WappTune — Código abierto. Conversaciones privadas.

Uso: wapptune COMANDO

  doctor                          Consulta características técnicas locales.
  security audit                  Audita el árbol, el índice y el historial.
  security check                  Valida el árbol y el índice.
  model inspect                   Muestra el modelo público y su revisión.
  model download                  Descarga el modelo público a la caché externa.
  model benchmark [lora|qlora]     Mide inferencia y prueba un adaptador sintético.
  init-private                    Inicializa el espacio externo de la cuenta privada.
  consent --help                  Consulta el registro y revocación del consentimiento.
  data --help                     Consulta la inspección e importación privada.
  --version                       Muestra la versión.
  --help                          Muestra esta ayuda.
"""


def main() -> int:
    """Ejecuta únicamente las operaciones implementadas en la fase inicial."""
    try:
        match sys.argv[1:]:
            case [] | ["--help"] | ["-h"]:
                print(HELP, end="")
            case ["--version"]:
                print(f"WappTune {version('wapptune')}")
            case ["doctor"]:
                print("\n".join(diagnosis()))
            case ["security", "audit" | "check" | "staged" | "push" as scope]:
                lines = sys.stdin.buffer if scope == "push" else ()
                run_audit(scope, Path.cwd(), lines)
                print("Validación de privacidad aprobada.")
            case ["model", "inspect" | "download" | "benchmark" as operation, *options]:
                return model_command(operation, options)
            case ["init-private" | "consent" | "data", *_]:
                from wapptune.ingestion.commands import private_command

                return private_command(sys.argv[1:])
            case ["_private", *command]:
                from wapptune.ingestion.commands import private_command

                return private_command(command, worker=True)
            case _:
                print("Comando no reconocido. Consulta wapptune --help.", file=sys.stderr)
                return 2
    except AuditBlocked as error:
        print(f"Operación bloqueada: {error}", file=sys.stderr)
        return 1
    except OSError:
        print("Operación bloqueada: no se pudo acceder a un recurso local.", file=sys.stderr)
        return 1
    return 0


def model_command(operation: str, options: list[str]) -> int:
    """Mantiene el núcleo independiente de las dependencias de entrenamiento."""
    from wapptune.training.base_model import ModelBlocked, download, model_spec

    if (operation != "benchmark" and options) or (
        operation == "benchmark" and options not in ([], ["lora"], ["qlora"])
    ):
        print("Argumentos inválidos. Consulta wapptune --help.", file=sys.stderr)
        return 2
    try:
        if operation == "inspect":
            print(json.dumps(model_spec(), ensure_ascii=False, indent=2))
        elif operation == "download":
            download()
            print("Modelo público verificado en la caché externa.")
        else:
            from wapptune.training.benchmark import benchmark

            print(json.dumps(benchmark(options == ["qlora"]), ensure_ascii=False, indent=2))
    except (ModelBlocked, UnsafePath) as error:
        print(f"Operación bloqueada: {error}", file=sys.stderr)
        return 1
    except ImportError:
        print("Instala las dependencias con uv sync --locked --group training.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
