# Política de seguridad

Reporta vulnerabilidades por un canal privado con las personas que mantienen el
repositorio. Comparte únicamente un caso sintético y detalles técnicos
imprescindibles. Si la notificación privada de GitHub está disponible, úsala
desde la pestaña **Security**.

## Publicación accidental

1. Detén pushes, automatizaciones y cualquier difusión. No pegues fragmentos ni
   nombres de archivos sensibles en un issue.
2. Si hubo secretos, revócalos y rótalos. Si hubo datos o artefactos, restringe el
   acceso y contacta en privado a las personas afectadas.
3. Identifica el alcance localmente: ramas, etiquetas, PR, forks, cachés,
   clonaciones y copias. Conserva solo evidencia mínima bajo control de acceso.
4. Coordina la limpieza con quienes mantienen el repositorio y
   [GitHub Support](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository).
   Un commit que borra un archivo no elimina su historial. Una reescritura no
   revoca copias ya descargadas.
5. Repite las auditorías antes de reanudar la publicación y documenta la causa
   sin incluir material sensible.

Si se pierde el control del entorno privado, revoca el consentimiento local
cuando sea seguro volver a acceder. Revisa montajes, cuentas y copias antes de
reanudar la ingestión. El procedimiento de [retirada de datos](docs/ingestion.md#revocar-y-retirar-datos)
identifica los artefactos creados por la fase 1.
