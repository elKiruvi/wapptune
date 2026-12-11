# Modelo de amenazas

Activos: conversaciones, identificadores, mapeos de seudónimos, consentimientos,
fragmentos del historial, adaptadores, checkpoints, reportes, credenciales y
código. Un derivado privado conserva la clasificación de su insumo.

Límites de confianza: cuenta del agente con salida a Internet, desarrollo
sintético y cuenta privada offline. Git, runners, proveedores, registros de
paquetes, descargas, cachés y servicios de publicación son superficies de
exposición. Los futuros importadores, generadores y servidores locales tratarán
sus entradas como no confiables.

| Amenaza | Mitigación y límite |
|---|---|
| Conversaciones o derivados en Git | Separación física, allowlist, bloqueo de formatos y auditoría; un chat en prosa puede pasar inadvertido. |
| Secretos y credenciales | Gitleaks local y CI, más Push Protection si está disponible; los patrones tienen cobertura parcial. |
| Pesos o adaptadores publicados | Rutas y tipos explícitos; bloqueo de binarios y punteros de Git LFS. Pesos en almacenamiento externo. |
| Agente remoto leyendo datos | Cuentas distintas, permisos del sistema y montajes selectivos; las instrucciones no sustituyen el aislamiento. |
| Memorización y PII | Consentimiento y minimización; en fases futuras, seudonimización y mediciones de extracción sintética, sin garantía de anonimato. |
| Dependencias comprometidas | Índices explícitos, hashes, actualización revisada y auditoría; la base de avisos no detecta paquetes maliciosos desconocidos. |
| Modelo o código remoto malicioso | Fuente oficial, revisión fijada, SHA-256, safetensors, código remoto y kernels del Hub desactivados. |
| Symlinks, enlaces duros y carreras de archivos | Apertura por descriptor sin seguir enlaces, comprobación del dueño y modo del archivo abierto, bloqueo por espacio privado y snapshot de lectura. La cuenta privada y su administrador siguen siendo de confianza. |
| Logs, notebooks o temporales sensibles | Reportes locales, mensajes sin coincidencias y exclusión de archivos y metadatos; stderr del backend sintético no es material público. |
| Egreso o telemetría involuntarios | La ingestión usa biblioteca estándar, HOME temporal y un espacio de red Bubblewrap comprobado. El fallo de aislamiento cancela la operación. |
| Consentimiento ausente o revocado | Declaración local de ambos participantes; la ingestión se bloquea sin vigencia. No acredita identidad ni elimina copias anteriores. |
| Escritura interrumpida o reintento | El manifiesto del lote se instala al final; los artefactos huérfanos no cuentan como importados. |
| Interfaz expuesta | En etapa futura, bind a localhost y controles contra solicitudes locales no autorizadas. |
| Copias de seguridad inseguras | Cifrado del sistema y backups cifrados con retención revisada; los snapshots y SSD dificultan el borrado verificable. |
| Historial o hooks manipulados | Auditoría de árbol completo, índice y ancestros salientes; revisión humana y CI. Un proceso con acceso al mismo usuario puede modificar herramientas o configuración. |
| Suplantación | Consentimiento, señalización continua de simulación y sin integración de envío de mensajes. |

Para responder a un incidente, usa la política `SECURITY.md` de la raíz.
Los controles no certifican anonimato ni impiden que una cuenta comprometida
publique por fuera de Git.
