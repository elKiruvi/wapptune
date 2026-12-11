# Plan de desarrollo

| Fase | Entregable |
|---|---|
| 0 | Infraestructura, seguridad, modelo público y smoke test sintético |
| 1 | Ingestión Android/iOS, detección de formatos y validación de dos participantes |
| 2 | Limpieza conservadora, seudonimización, deduplicación y turnos |
| 3 | Ventanas tokenizadas, datasets P1/P2 y particiones cronológicas por sesión |
| 4 | Baselines del modelo congelado con y sin prompt de estilo |
| 5 | SFT local con dos adaptadores independientes y pérdida sobre la respuesta |
| 6 | Evaluación de estilo, coherencia, generalización y privacidad |
| 7 | Inferencia local, selección de rol y sesiones en memoria |
| 8 | Interfaz local tipo mensajería, etiquetada como simulación |
| 9 | Optimización, portabilidad y distribución |
| 10 | Memoria contextual autorizada y RAG opcional |

El siguiente trabajo comienza con fixtures sintéticos para exportaciones
multilínea, solapamientos, horas de 12/24 h y fechas ambiguas. Las ambigüedades
deben producir un diagnóstico explícito; los nombres se resuelven localmente
a P1 y P2. La ingestión real requiere primero init privado, consentimiento y
aislamiento verificados.
