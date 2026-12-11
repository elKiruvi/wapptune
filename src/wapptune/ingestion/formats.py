"""Reconocimiento de encabezados y resolución explícita de día y mes."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, TextIO

DateOrder = Literal["dmy", "mdy"]
Platform = Literal["android", "ios"]
MAX_LINE = 256 * 1024
SPACE = r"[^\S\r\n]"
BIDI = "\u200e\u200f\u061c\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
DATE = r"(?P<a>[0-9]{1,2})(?P<sep>[/.\-])(?P<b>[0-9]{1,2})(?P=sep)(?P<y>[0-9]{4}|[0-9]{2})"
CLOCK = (
    rf"(?P<h>[0-9]{{1,2}}):(?P<m>[0-9]{{2}})(?::(?P<s>[0-9]{{2}}))?"
    rf"(?:{SPACE}*(?P<ampm>[ap])\.?{SPACE}*m\.?)?"
)
IOS = re.compile(rf"\[{DATE},?{SPACE}+{CLOCK}\]{SPACE}?(?P<body>.*)", re.I)
ANDROID = re.compile(rf"{DATE},?{SPACE}+{CLOCK}{SPACE}+[-–]{SPACE}(?P<body>.*)", re.I)
# Un parecido parcial sin delimitador estructural sigue siendo texto multilínea.
HEADER_LIKE = re.compile(
    rf"(?:\[[0-9][0-9./-]*[, ]+{SPACE}*[0-9]+:.*\]|"
    rf"[0-9][0-9./-]*[, ]+{SPACE}*[0-9]+:[0-9:]+.*?{SPACE}[-–]{SPACE})"
)


class ImportIssue(ValueError):
    """Diagnóstico para el usuario que no transporta contenido ni rutas."""

    def __init__(self, code: str, explanation: str, line: int | None = None) -> None:
        self.code = code
        self.line = line
        super().__init__(explanation)


@dataclass(frozen=True)
class Header:
    platform: Platform
    fields: re.Match[str]

    def timestamp(self, order: DateOrder) -> datetime:
        fields = self.fields
        first, second = int(fields["a"]), int(fields["b"])
        day, month = (first, second) if order == "dmy" else (second, first)
        year = int(fields["y"])
        if len(fields["y"]) == 2:
            year += 2000
        hour = int(fields["h"])
        if period := fields["ampm"]:
            if not 1 <= hour <= 12:
                raise ValueError("Hora de doce horas inválida.")
            hour = hour % 12 + (12 if period.lower() == "p" else 0)
        return datetime(year, month, day, hour, int(fields["m"]), int(fields["s"] or "0"))


def header_for(line: str, number: int) -> Header | None:
    structural = line.lstrip(BIDI)
    if fields := IOS.fullmatch(structural):
        return Header("ios", fields)
    if fields := ANDROID.fullmatch(structural):
        return Header("android", fields)
    if HEADER_LIKE.match(structural):
        raise ImportIssue("encabezado", "Encabezado incompleto o inválido.", number)
    return None


def source_lines(source: TextIO) -> Iterator[tuple[str, str, int]]:
    """Entrega texto, terminación original y número de línea con memoria acotada."""
    number = 0
    while raw := source.readline(MAX_LINE + 1):
        number += 1
        if len(raw) > MAX_LINE:
            raise ImportIssue("linea", "Una línea supera el límite de recursos.", number)
        ending = "\r\n" if raw.endswith("\r\n") else "\n" if raw.endswith("\n") else ""
        line = raw.removesuffix(ending) if ending else raw
        if any(c < " " and c != "\t" or c == "\x7f" for c in line):
            raise ImportIssue("binario", "La exportación contiene controles no admitidos.", number)
        yield line, ending, number


@dataclass(frozen=True)
class ExportFormat:
    platform: Platform
    order: DateOrder
    separator: str


def detect(
    source: TextIO, order: DateOrder | None = None, platform: Platform | None = None
) -> ExportFormat:
    """Interseca órdenes válidos para todo el archivo sin inferir por el idioma."""
    orders: set[DateOrder] = {order} if order else {"dmy", "mdy"}
    detected: Platform | None = None
    separator = ""
    for line, _, number in source_lines(source):
        header = header_for(line, number)
        if header is None:
            if detected is None and line:
                raise ImportIssue("apertura", "Hay texto antes del primer encabezado.", number)
            continue
        if detected is None:
            detected, separator = header.platform, header.fields["sep"]
        if detected != header.platform or separator != header.fields["sep"]:
            raise ImportIssue("formato_mixto", "Cambió el formato dentro del archivo.", number)
        if platform and platform != detected:
            raise ImportIssue("plataforma", "El archivo no corresponde a la plataforma elegida.")
        invalid = set()
        for candidate in orders:
            try:
                header.timestamp(candidate)
            except ValueError:
                invalid.add(candidate)
        orders.difference_update(invalid)
        if not orders:
            raise ImportIssue(
                "fecha_hora", "Fecha u hora inválida, u orden de fecha incompatible.", number
            )
    if detected is None:
        raise ImportIssue("vacio", "No se encontró ningún encabezado admitido.")
    if len(orders) != 1:
        raise ImportIssue("fecha_ambigua", "Fecha ambigua: elige --date-order dmy o mdy.")
    return ExportFormat(detected, orders.pop(), separator)
