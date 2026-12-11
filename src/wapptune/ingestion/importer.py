"""Importación streaming a JSONL con reportes y confirmación atómica de cada lote."""

import hashlib
import io
import json
import os
import re
import tempfile
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from typing import BinaryIO, TextIO
from uuid import uuid4

from wapptune.ingestion.formats import DateOrder, ImportIssue, Platform, detect
from wapptune.ingestion.parser import Kind, Participants, Speaker, parse
from wapptune.security.paths import UnsafePath
from wapptune.security.private import (
    file_stat,
    flush_file,
    publish_file,
    read_file,
    read_json,
    staged_file,
    write_json,
)

PARTICIPANT_FILE = "participantes.json"
MAX_FILE_BYTES = 256 * 1024**2
DEFAULT_FILE_BYTES = 64 * 1024**2
MAX_BATCH_INPUT = 512 * 1024**2
MAX_BATCH_OUTPUT = 1024**3
MAX_FILES = 32
FILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}\.txt", re.I)
BATCH_NAME = re.compile(r"lote-[a-f0-9]{32}\.json")
FINGERPRINT = re.compile(r"[a-f0-9]{64}")


def participants_from(data: object) -> Participants:
    """Valida un mapa exacto P1/P2; ningún alias puede pertenecer a ambos."""
    if not isinstance(data, dict) or set(data) != {"P1", "P2"}:
        raise UnsafePath("Se necesitan listas de alias para exactamente P1 y P2.")
    result: Participants = {}
    for speaker in ("P1", "P2"):
        label: Speaker = "P1" if speaker == "P1" else "P2"
        aliases = data[speaker]
        if not isinstance(aliases, list) or not 1 <= len(aliases) <= 32:
            raise UnsafePath("Cada participante debe tener entre uno y 32 alias.")
        for alias in aliases:
            if (
                not isinstance(alias, str)
                or not 1 <= len(alias) <= 256
                or not alias.strip()
                or any(c < " " or c == "\x7f" for c in alias)
                or alias in result
            ):
                raise UnsafePath("Alias no válido o asignado más de una vez.")
            result[alias] = label
    if any(
        first.startswith(second + ": ") for first in result for second in result if first != second
    ):
        raise UnsafePath("Los alias producen prefijos de remitente ambiguos.")
    return result


def load_participants(directory: int) -> Participants | None:
    try:
        return participants_from(read_json(directory, PARTICIPANT_FILE, limit=65536))
    except FileNotFoundError:
        return None


def save_participants(directory: int, data: object) -> None:
    """Conserva asignaciones confirmadas; solo permite sumar alias."""
    confirmed = participants_from(data)
    previous = load_participants(directory)
    if previous is not None and any(
        confirmed.get(alias) != role for alias, role in previous.items()
    ):
        raise UnsafePath("No se puede quitar o reasignar un alias confirmado.")
    write_json(directory, PARTICIPANT_FILE, data, replace=True)


@contextmanager
def snapshot(raw: int, scratch: int, name: str, limit: int) -> Iterator[tuple[TextIO, str, int]]:
    """Copia y verifica la entrada en un temporal privado anónimo antes de analizarla."""
    if not FILE_NAME.fullmatch(name):
        raise ImportIssue("archivo", "Usa un nombre opaco terminado en .txt, sin directorios.")
    with (
        read_file(raw, name) as original,
        tempfile.TemporaryFile(dir=f"/proc/self/fd/{scratch}") as copy,
    ):
        initial = file_stat(original.fileno())
        if not 0 < initial.st_size <= limit:
            raise ImportIssue("tamano", "La exportación está vacía o supera el tamaño autorizado.")
        fingerprint = hashlib.sha256()
        size = 0
        while chunk := original.read(128 * 1024):
            size += len(chunk)
            if size > limit:
                raise ImportIssue("tamano", "La exportación supera el tamaño autorizado.")
            fingerprint.update(chunk)
            copy.write(chunk)
        final = file_stat(original.fileno())
        if (size, final.st_mtime_ns, final.st_ctime_ns) != (
            initial.st_size,
            initial.st_mtime_ns,
            initial.st_ctime_ns,
        ):
            raise ImportIssue("cambio", "La exportación cambió durante la lectura.")
        copy.seek(0)
        with io.TextIOWrapper(copy, encoding="utf-8-sig", newline="") as text:
            yield text, fingerprint.hexdigest(), size


def inventory(intermediate: int) -> tuple[int, set[str], int]:
    """Solo un manifiesto válido hace visible un lote completo."""
    digests: set[str] = set()
    batches = records = 0
    for name in os.listdir(intermediate):
        if not BATCH_NAME.fullmatch(name):
            continue
        data = read_json(intermediate, name)
        if not isinstance(data, dict) or data.get("schema_version") != "1.0":
            raise UnsafePath("El manifiesto privado tiene un formato no válido.")
        fingerprints, count = data.get("sha256"), data.get("records")
        if (
            not isinstance(fingerprints, list)
            or not 1 <= len(fingerprints) <= MAX_FILES
            or not all(
                isinstance(item, str) and FINGERPRINT.fullmatch(item) for item in fingerprints
            )
            or type(count) is not int
            or count < 1
        ):
            raise UnsafePath("El manifiesto privado está incompleto.")
        with read_file(intermediate, name.removesuffix(".json") + ".jsonl"):
            pass
        digests.update(fingerprints)
        records += count
        batches += 1
    return batches, digests, records


@dataclass(frozen=True)
class ImportOptions:
    files: list[str]
    order: DateOrder | None = None
    platform: Platform | None = None
    limit: int = DEFAULT_FILE_BYTES


def scan_files(
    raw: int,
    scratch: int,
    options: ImportOptions,
    aliases: Participants | None,
    previous: set[str],
    output: BinaryIO | None,
) -> tuple[dict[str, object], list[str]]:
    """Analiza entradas completas, con contadores separados por archivo."""
    people: set[str] = set()
    digests: list[str] = []
    sources: list[dict[str, object]] = []
    repeated = total = unknown = bytes_scanned = 0
    for position, filename in enumerate(options.files, start=1):
        allowed = min(options.limit, MAX_BATCH_INPUT - bytes_scanned)
        with snapshot(raw, scratch, filename, allowed) as (text, digest, size):
            bytes_scanned += size
            if digest in previous or digest in digests:
                repeated += 1
                continue
            format_ = detect(text, options.order, options.platform)
            text.seek(0)
            source_id = uuid4().hex
            stats: Counter[str] = Counter()
            by_speaker: Counter[Speaker] = Counter()
            first = last = prior = ""
            file_people: set[str] = set()
            for message, sender in parse(text, format_, aliases):
                stats["records"] += 1
                stats[message.message_type] += 1
                stats["multiline"] += int(message.multiline)
                stats["chronological_jumps"] += int(bool(prior) and message.timestamp < prior)
                prior = message.timestamp
                first, last = min(first or prior, prior), max(last, prior)
                if sender is not None:
                    file_people.add(message.speaker or sender)
                    people.add(message.speaker or sender)
                    if len(people) > 2:
                        raise ImportIssue(
                            "grupo", "El lote contiene más de dos posibles participantes."
                        )
                if message.speaker:
                    by_speaker[message.speaker] += 1
                if output is not None:
                    if message.message_type == Kind.UNKNOWN:
                        raise ImportIssue(
                            "registro_desconocido",
                            "Hay un registro sin clasificación inequívoca.",
                            message.source_line,
                        )
                    row = {
                        "schema_version": "1.0",
                        "source_id": source_id,
                        "message_id": f"{source_id}:{message.source_sequence}",
                        "validation": "valid",
                        **asdict(message),
                    }
                    encoded = json.dumps(row, ensure_ascii=False).encode("utf-8") + b"\n"
                    if output.tell() + len(encoded) > MAX_BATCH_OUTPUT:
                        raise ImportIssue("salida", "El lote supera el límite de salida JSONL.")
                    output.write(encoded)
            sources.append(
                {
                    "input_position": position,
                    "source_id": source_id,
                    "format": asdict(format_),
                    "counts": dict(stats),
                    "human_participants": len(file_people),
                    "by_speaker": dict(by_speaker),
                    "from": first,
                    "to": last,
                }
            )
            digests.append(digest)
            total += stats["records"]
            unknown += stats[Kind.UNKNOWN]
    # Un subconjunto nuevo puede contener un solo interlocutor si ya existe histórico
    # confirmado para el mismo mapa. En un lote inicial se requieren ambos.
    if output is not None and digests and (not people or (len(people) != 2 and not previous)):
        raise ImportIssue("pareja", "Se necesitan dos participantes para la importación inicial.")
    return {
        "schema_version": "1.0",
        "files": sources,
        "records": total,
        "repeated": repeated,
        "human_participants": len(people),
        "ambiguous": unknown,
        "errors": 0,
        "validation": "blocked" if unknown else "valid",
    }, digests


def ingest(
    raw: int,
    scratch: int,
    intermediate: int,
    reports: int,
    options: ImportOptions,
    aliases: Participants,
) -> dict[str, object]:
    """Publica primero los artefactos y, al final, el marcador del lote."""
    _, known, _ = inventory(intermediate)
    batch = f"lote-{uuid4().hex}"
    try:
        with staged_file(intermediate) as (temporary, output):
            report, digests = scan_files(raw, scratch, options, aliases, known, output)
            if not digests:
                write_json(reports, f"repetido-{uuid4().hex}.json", report)
                return report
            flush_file(output)
            publish_file(intermediate, temporary, batch + ".jsonl")
            os.fsync(intermediate)
            write_json(reports, batch + ".json", report)
            write_json(
                intermediate,
                batch + ".json",
                {
                    "schema_version": "1.0",
                    "sha256": digests,
                    "records": report["records"],
                },
            )
    except (ImportIssue, UnicodeError, OSError, UnsafePath) as error:
        code = error.code if isinstance(error, ImportIssue) else "entrada_o_escritura"
        line = error.line if isinstance(error, ImportIssue) else None
        write_json(
            reports,
            f"rechazo-{uuid4().hex}.json",
            {
                "schema_version": "1.0",
                "validation": "rejected",
                "errors": 1,
                "diagnostic": code,
                "line": line,
            },
        )
        raise
    return report
