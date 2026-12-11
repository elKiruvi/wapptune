# Importar exportaciones TXT en el entorno privado

La ingestión conserva los originales y escribe JSONL versionado, informes y
metadatos privados. Usa Python 3.12, la biblioteca estándar y Bubblewrap con
`--bind-fd`. No necesita GPU. Durante el desarrollo, usa solo datos sintéticos.

## Preparar la cuenta privada

1. Usa una cuenta local sin privilegios, distinta de la cuenta de OpenCode.
   No compartas grupo, acceso administrativo, credenciales ni volúmenes.
   El código y el intérprete deben instalarse separados del almacenamiento
   privado. Prepara Python, la venv y el paquete antes de acceder a los chats.
2. Desde una copia auditada del proyecto público, construye `uv build --wheel`.
   Transfiere **solo** el wheel y, en la terminal privada, instala sin índice
   ni dependencias en una venv de Python 3.12 ya preparada:

   ```bash
   "$HOME/.local/venvs/wapptune/bin/python" -m pip install --no-index --no-deps /ruta/al/wheel
   export PATH="$HOME/.local/venvs/wapptune/bin:$PATH"
   umask 077
   export WAPPTUNE_PRIVATE_DIR="${WAPPTUNE_PRIVATE_DIR:-$HOME/.local/share/wapptune}"
   wapptune init-private
   wapptune consent status
   ```

   `consent status` debe poder iniciarse en Bubblewrap. Si falla, detente.
3. Comprueba los permisos efectivos antes de copiar archivos reales. Un
   administrador local autorizado puede verificar que la cuenta que ejecuta
   OpenCode tiene otro UID y no puede atravesar la raíz privada:

   ```bash
   read -r -p 'Cuenta del agente de desarrollo: ' AGENT_USER
   test "$(id -u "$AGENT_USER")" != "$(id -u)" &&
     sudo -u "$AGENT_USER" -- test ! -x "$WAPPTUNE_PRIVATE_DIR"
   stat -c '%a %n' "$WAPPTUNE_PRIVATE_DIR" "$WAPPTUNE_PRIVATE_DIR/data/01_raw"
   ```

   Ambas carpetas deben tener modo `700`. La comprobación solo vale si
   también confirmas que el agente no tiene privilegios para cambiar de UID
   ni un montaje alternativo. Usa almacenamiento local cifrado, sin
   sincronización. No ejecutes estos pasos desde OpenCode.

## Consentimiento, copia y validación

Dedica cada raíz privada a una pareja y a una conversación. Lee la política
de privacidad 1.0 en `PRIVACY.md`. Registra solo autorizaciones otorgadas por
ambas personas. `--allow-training` y `--allow-simulation` son independientes
y se omiten a menos que ambos autoricen explícitamente el uso correspondiente.
El registro local es una declaración, no una verificación de identidad.

```bash
wapptune consent register --confirm-p1 --confirm-p2 --accept-policy
```

En WhatsApp abre el chat y sigue las [instrucciones oficiales de exportación](https://faq.whatsapp.com/android/chats/how-to-save-your-chat-history/?lang=es).
Selecciona **Exportar chat** y **Sin archivos** o **Sin multimedia**, según
la versión. En Android aparece en el menú del chat, bajo **Más**; en iOS,
consulta los pasos de la pestaña correspondiente. Usa una transferencia local,
sin sincronización ni correo. Si el sistema entrega un contenedor ZIP, extrae
manualmente y fuera de Git solo el TXT; WappTune no abre archivos comprimidos.

En Bash, copia el TXT con nombre opaco y permisos `600`, sin reemplazar una
copia existente. Repite con otros números para las siguientes exportaciones:

```bash
umask 077
read -r -p 'Ruta del TXT original: ' SOURCE
DEST="$WAPPTUNE_PRIVATE_DIR/data/01_raw/exportacion-001.txt"
(set -o noclobber; cat -- "$SOURCE" > "$DEST") && stat -c '%a %n' "$DEST"
wapptune data inspect exportacion-001.txt
```

Si la fecha es ambigua, elige `--date-order dmy` para día/mes o `mdy` para
mes/día tras comprobar la exportación de forma local. No adivines según el
idioma. `--platform android|ios` valida una plataforma elegida. Inspecciona
cada archivo por separado si usa un orden distinto. `inspect` informa el
formato y número de candidatos; no muestra nombres ni guarda resultados.
Una inspección puede describir un archivo con un solo interlocutor; la primera
importación requiere observar a ambos en el lote.

Prepara un archivo JSON de alias bajo el directorio temporal privado con un
editor local. Ejemplo inventado: `{"P1":["Sonda Coral"],"P2":["Nube Izar"]}`.
Usa el nombre exacto tal como aparece en el TXT. Cada lista puede contener
variantes confirmadas del mismo interlocutor. No pegues ese JSON en el
comando ni en mensajes de soporte.

```bash
nano "$WAPPTUNE_PRIVATE_DIR/tmp/mapa.json"
wapptune data participants < "$WAPPTUNE_PRIVATE_DIR/tmp/mapa.json"
wapptune data inspect --date-order dmy exportacion-001.txt
wapptune data ingest --date-order dmy exportacion-001.txt
wapptune data status
wapptune consent status
```

Usa el orden previamente validado en ambos comandos. Las listas aceptan hasta
32 archivos con nombres alfanuméricos opacos y separadores `-` o `_`. La
asignación se conserva entre archivos y ejecuciones; se pueden sumar alias
pero no reasignar ni quitar los existentes. El lote inicial debe incluir a
P1 y P2; una exportación nueva confirmada puede contener solo a uno si ya
existe historial importado para esa misma pareja. Una tercera persona o un
remitente ambiguo bloquea el lote.

Desde la cuenta privada, verifica que el directorio no sea un árbol de Git:

```bash
if git -C "$WAPPTUNE_PRIVATE_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo 'Bloqueado: el directorio está dentro de Git.' >&2
else
  echo 'El directorio privado no está dentro de un árbol de Git.'
fi
```

Esta comprobación manual complementa la validación por descriptor de la CLI.
El importador no acepta una ubicación de salida arbitraria.

## Formatos, límites y resultados

- TXT UTF-8 con o sin BOM, LF o CRLF. Android y iOS en español e inglés,
  día/mes o mes/día, separadores `/`, `.` o `-`, hora de 12 o 24 horas y
  segundos opcionales. Los años de dos dígitos se interpretan como 2000–2099.
- Se preservan caracteres, emojis, ZWJ, selectores, puntuación, contenido
  multilínea y orden. Solo se extraen los delimitadores estructurales del
  encabezado y la terminación que separa dos registros. No se inventa zona
  horaria ni se ordenan mensajes con marcas iguales. Un cambio de formato,
  fecha inválida o registro no identificado se informa sin texto privado.
- Un encabezado completo escrito dentro de un mensaje puede ser indistinguible
  de un encabezado real en un TXT. La inspección detecta variantes parciales
  con delimitadores estructurales inválidos; una línea con solo fecha/hora
  y sin marcador de encabezado permanece en el mensaje. La clasificación de
  notificaciones y multimedia se limita a marcadores conocidos; si no se
  conoce el tipo del adjunto se conserva `omitted_media`.
- No se importan ZIP, adjuntos, URLs, UTF-16, chats grupales ni formatos de
  exportación distintos del TXT documentado. El límite por defecto es
  64 MiB por archivo (`--max-bytes` hasta 256 MiB), 256 Ki caracteres por
  línea y 1 Mi caracteres por mensaje. Cada lote admite hasta 512 MiB de
  entrada y 1 GiB de JSONL. Se conservan archivos solapados y
  mensajes repetidos; solo se omiten exportaciones idénticas por bytes.

Cada fila JSONL de `data/02_intermediate/` incluye `schema_version`,
`source_id` opaco, `message_id`, `source_sequence`, `source_line`, `speaker`
(P1/P2 o nulo), `timestamp`, `timestamp_precision`, `message_type`, `content`,
`multiline` y `validation`. Los registros del sistema se conservan. El cuerpo
puede contener información personal aunque la etiqueta del remitente sea P1/P2.
El contenido, orden y clasificación son reproducibles con las mismas opciones;
los identificadores opacos se generan al confirmar la importación.

El informe de `reports/` contiene procedencia opaca, formato, conteos por tipo
y participante, rango temporal, saltos cronológicos y repeticiones. Los
rechazos tienen código y, cuando se conoce, línea, sin fragmentos ni rutas.
Un resultado `lote-*.jsonl` se considera confirmado únicamente si existe su
manifiesto `lote-*.json` correspondiente en `data/02_intermediate/`. El hash
privado está solo en ese manifiesto. Los temporales u objetos huérfanos de
una interrupción no cuentan como importados. No publiques ningún resultado.

## Revocar y retirar datos

Ejecuta `wapptune consent revoke` para bloquear nuevas importaciones. Tras
confirmar qué retener, cierra los procesos y elimina manualmente los originales
autorizados en `01_raw`, JSONL y manifiestos en `02_intermediate`, reportes,
mapas locales, temporales y sus copias o respaldos. Revisa archivos huérfanos
de lotes sin manifiesto por separado. No hay eliminación automática ni
garantía de borrado físico en SSD, sistemas con snapshots o copias remotas.
