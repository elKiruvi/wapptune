# Privacidad

El desarrollo trabaja únicamente con textos sintéticos. El benchmark usa un
modelo base público y elimina su adaptador temporal tras comprobar la recarga.
La fase 1 permite importación local únicamente desde el entorno privado
descrito en la [guía de ingestión](docs/ingestion.md).

Conversaciones, estadísticas, consentimiento y cualquier derivado son privados.
En Linux el espacio es `~/.local/share/wapptune/`, configurable por medio de
`WAPPTUNE_PRIVATE_DIR`. Deberá crearlo el usuario, fuera de Git y de la sesión de
OpenCode, bajo una cuenta separada y con permisos restrictivos. El desarrollo no
necesita acceso a ese espacio.

Se exige una declaración explícita de autorización de ambos participantes,
por pareja y versión de política. Entrenamiento y simulación futura se
registran aparte y son opcionales. La revocación bloquea nuevas lecturas
de originales para procesarlos; las fases futuras tendrán que consultar la
misma política antes de entrenar o simular. La revocación no borra archivos.
Las instrucciones de eliminación manual están en la [guía](docs/ingestion.md#revocar-y-retirar-datos).

La seudonimización reduce exposición, pero no garantiza anonimato. Usar cifrado
del sistema de archivos o disco y copias cifradas con retención limitada; no
suponer que borrar archivos elimina copias en SSD, snapshots o backups.
