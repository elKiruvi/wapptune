"""Clasifica encabezados y conserva el texto y la secuencia de cada registro."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal, TextIO

from wapptune.ingestion.formats import BIDI, ExportFormat, ImportIssue, header_for, source_lines

Speaker = Literal["P1", "P2"]
Participants = dict[str, Speaker]
MAX_MESSAGE = 1024 * 1024


class Kind(StrEnum):
    TEXT = "text"
    STICKER = "sticker"
    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    VOICE_NOTE = "voice_note"
    GIF = "gif"
    DOCUMENT = "document"
    CALL = "call"
    DELETED = "deleted"
    OMITTED_MEDIA = "omitted_media"
    SYSTEM = "system"
    UNKNOWN = "unknown"


MARKERS: dict[str, Kind] = {
    "sticker omitted": Kind.STICKER,
    "sticker omitido": Kind.STICKER,
    "image omitted": Kind.IMAGE,
    "imagen omitida": Kind.IMAGE,
    "video omitted": Kind.VIDEO,
    "video omitido": Kind.VIDEO,
    "vídeo omitido": Kind.VIDEO,
    "audio omitted": Kind.AUDIO,
    "audio omitido": Kind.AUDIO,
    "voice message omitted": Kind.VOICE_NOTE,
    "nota de voz omitida": Kind.VOICE_NOTE,
    "gif omitted": Kind.GIF,
    "gif omitido": Kind.GIF,
    "document omitted": Kind.DOCUMENT,
    "documento omitido": Kind.DOCUMENT,
    "media omitted": Kind.OMITTED_MEDIA,
    "multimedia omitido": Kind.OMITTED_MEDIA,
    "multimedia omitida": Kind.OMITTED_MEDIA,
    "archivo multimedia omitido": Kind.OMITTED_MEDIA,
    "this message was deleted": Kind.DELETED,
    "you deleted this message": Kind.DELETED,
    "se eliminó este mensaje": Kind.DELETED,
    "eliminaste este mensaje": Kind.DELETED,
    "missed voice call": Kind.CALL,
    "missed video call": Kind.CALL,
    "llamada perdida": Kind.CALL,
    "llamada de voz perdida": Kind.CALL,
    "videollamada perdida": Kind.CALL,
}
ATTACHMENT = re.compile(r"<(?:attached|adjunto): (.+)>|(.+) \((?:file attached|archivo adjunto)\)")
SYSTEM = re.compile(
    r"^(?:messages and calls (?:are|use) end-to-end encrypted\b|"
    r"los mensajes y (?:las )?llamadas (?:están cifrados|tienen cifrado) de extremo a extremo\b)"
    r"|^(?:[^:\n]+'s security code changed\.|cambió tu código de seguridad con .+)\s*$"
)
ATTACHMENT_EXTENSIONS = {
    "jpg": Kind.IMAGE,
    "jpeg": Kind.IMAGE,
    "png": Kind.IMAGE,
    "heic": Kind.IMAGE,
    "mp4": Kind.VIDEO,
    "mov": Kind.VIDEO,
    "opus": Kind.VOICE_NOTE,
    "mp3": Kind.AUDIO,
    "m4a": Kind.AUDIO,
    "gif": Kind.GIF,
    "pdf": Kind.DOCUMENT,
    "docx": Kind.DOCUMENT,
}


def classify(content: str) -> Kind:
    """Reconoce marcadores completos sin transformar lo que se persiste."""
    marker = content.strip(BIDI + " \t").casefold()
    key = marker
    if marker and (marker[0], marker[-1]) in {("<", ">"), ("[", "]"), ("*", "*")}:
        key = marker[1:-1].strip()
    if key in MARKERS:
        return MARKERS[key]
    if SYSTEM.search(key):
        return Kind.SYSTEM
    if match := ATTACHMENT.fullmatch(marker):
        filename = match[1] or match[2]
        if filename.startswith("stk-") and filename.endswith(".webp"):
            return Kind.STICKER
        return ATTACHMENT_EXTENSIONS.get(filename.rpartition(".")[2], Kind.OMITTED_MEDIA)
    return Kind.TEXT


@dataclass(frozen=True)
class Message:
    source_sequence: int
    source_line: int
    speaker: Speaker | None
    timestamp: str
    timestamp_precision: Literal["minute", "second"]
    message_type: Kind
    content: str
    multiline: bool


def identify(body: str, names: Participants | None, line: int) -> tuple[str | None, str]:
    kind = classify(body)
    if kind in {Kind.SYSTEM, Kind.CALL}:
        return None, body
    if names is not None:
        matching = [name for name in names if body.startswith(name + ": ") or body == name + ":"]
        if len(matching) == 1:
            name = matching[0]
            return name, body[len(name) + 1 :].removeprefix(" ")
        if matching or ": " in body or body.endswith(":"):
            raise ImportIssue("participante", "Remitente sin asignación inequívoca a P1/P2.", line)
        return None, body
    name, delimiter, content = body.partition(": ")
    if delimiter and name:
        return name, content
    if body.endswith(":") and body[:-1]:
        return body[:-1], ""
    return None, body


def parse(
    source: TextIO, format_: ExportFormat, names: Participants | None
) -> Iterator[tuple[Message, str | None]]:
    """Entrega cada registro sin guardar la conversación completa en memoria."""
    previous = None
    pieces: list[str] = []
    ending = ""
    size = 0
    index = 0
    recorded_line = 0
    sender = None

    def current() -> tuple[Message, str | None]:
        assert previous is not None  # noqa: S101  # Invariante del ensamblado.
        content = "".join(pieces)
        kind = classify(content)
        if sender is None and kind not in {Kind.SYSTEM, Kind.CALL}:
            kind = Kind.UNKNOWN
        return Message(
            index,
            recorded_line,
            names[sender] if names is not None and sender else None,
            previous.timestamp(format_.order).isoformat(),
            "second" if previous.fields["s"] is not None else "minute",
            kind,
            content,
            len(pieces) > 1,
        ), sender

    for line, next_ending, number in source_lines(source):
        if header := header_for(line, number):
            if previous is not None:
                yield current()
            previous, recorded_line = header, number
            sender, content = identify(header.fields["body"], names, number)
            pieces, size = [content], len(content)
            index += 1
        elif previous is not None:
            size += len(ending) + len(line)
            if size > MAX_MESSAGE or len(pieces) >= 8192:
                raise ImportIssue("mensaje", "Un mensaje multilínea supera el límite.", number)
            pieces.append(ending + line)
        ending = next_ending
    if previous is not None:
        yield current()
