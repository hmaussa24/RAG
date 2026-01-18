# Checklist de mejoras para un RAG óptimo

Objetivo: maximizar precisión en tareas de programación, reducir costo y evitar alucinaciones.

## 1) Recuperación más precisa
- [x] Chunking por AST (funciones/clases/métodos) en lugar de cortes por tokens.
- [x] Enriquecer metadata: símbolo, clase, archivo, imports, framework.
- [x] Normalizar paths y extensiones para filtros consistentes.
- [x] Peso por carpeta (boost para `/src`, `/app`, `/lib`).
- [x] Reducir ruido: ignorar `dist/`, `build/`, `node_modules/`, artefactos.

## 2) Ranking y relevancia
- [x] Re-ranker cross-encoder para ordenar chunks con mayor precisión.
- [x] Diversidad: evitar múltiples chunks del mismo archivo si no aportan.
- [x] Ajustar `BM25_TOP_K`, `VECTOR_TOP_K` y `RERANK_TOP_K` con métricas reales.

## 3) Contexto inteligente
- [x] Context packing: agrupar chunks cercanos del mismo archivo.
- [x] Deduplicación de contenido similar.
- [x] Expansión de contexto: incluir definición de símbolos referenciados.
- [x] Heurística de “estructura”: preferir funciones completas vs líneas sueltas.

## Extras implementados
- [x] Grafo de dependencias: incluir archivos importados en el contexto.

## 4) Respuestas más confiables
- [x] Modo “strict”: responder solo con evidencia en el contexto.
- [x] Señal de confianza: score de relevancia y número de chunks usados.
- [ ] Citas obligatorias: incluir fuentes por respuesta.
- [x] Si no hay evidencia suficiente, responder “no hay información”.

## 5) Optimización de costos
- [x] Cache por pregunta + repo + hash de contexto.
- [x] Resúmenes cacheados de archivos grandes.
- [x] Compresión de prompts (quitar ruido, normalizar espacios).
- [x] Top‑K dinámico según longitud de pregunta.

## 6) UX para programación
- [ ] Enlaces directos a archivos y líneas.
- [ ] Vista de diff/patch sugerida con opción “copiar”.
- [ ] Botón “abrir en editor” con `file://` o path.
- [ ] Vista de historial por repo con búsqueda.

## 7) Observabilidad y calidad
- [ ] Métricas: tiempo de retrieval, tokens por respuesta, costo aproximado.
- [ ] Registro de preguntas fallidas y feedback (útil/no útil).
- [ ] Tests de regresión: preguntas de ejemplo por repo.

## 8) Seguridad y control
- [x] Limitar rutas locales a un root permitido (ya existe).
- [x] Sanitizar prompts (evitar inyección de instrucciones desde archivos).
- [x] Rate limit básico si expones el backend en red.

## 9) Mantenimiento del índice
- [x] Reindex programado por cambios detectados.
- [x] Index incremental por archivo cambiado.
- [x] Limpieza de chunks huérfanos tras cambios de ruta.

---

Siguiente paso sugerido: empezar por **chunking por AST**, **re‑ranker**, y **modo strict**.

