# Privacidad

La fase 0 trabaja únicamente con textos sintéticos y un modelo base público cuya
revisión y hashes se verifican. No admite importar datos reales, registrar
consentimiento ni guardar sesiones. El benchmark guarda el adaptador sintético
en un temporal y lo elimina tras comprobar la recarga.

En fases posteriores, conversaciones, perfiles, estadísticas, consentimientos,
prompts, datasets, pesos adaptados y cualquier otro derivado serán privados. En
Linux el espacio previsto es `~/.local/share/wapptune/`, configurable por medio de
`WAPPTUNE_PRIVATE_DIR`. Deberá crearlo el usuario, fuera de Git y de la sesión de
OpenCode, bajo una cuenta separada y con permisos restrictivos. El desarrollo no
necesita acceso a ese espacio.

El procesamiento real requerirá autorización explícita de ambos participantes.
La aplicación deberá indicar qué se procesa, qué derivados se generan y cómo
revocar el consentimiento. La revocación tendrá que invalidar el procesamiento
y localizar los originales, las particiones, adaptadores, checkpoints, informes,
cachés y copias asociados para su eliminación. Ninguna salida representará
opiniones o intenciones reales; WappTune no enviará mensajes.

La seudonimización reduce exposición, pero no garantiza anonimato. Usar cifrado
del sistema de archivos o disco y copias cifradas con retención limitada; no
suponer que borrar archivos elimina copias en SSD, snapshots o backups.
