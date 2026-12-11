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

La [fase 1](ingestion.md) entrega el importador y permite validar localmente
los formatos. Antes de usar datos reales, verifica la cuenta privada, el
consentimiento y el aislamiento. La fase 2 podrá partir del JSONL confirmado
para definir reglas de limpieza conservadora y reconciliación de solapamientos.
