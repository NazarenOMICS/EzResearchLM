# Clave de respuestas (versión 2)

Dos lecturas completas e independientes de los 47 artículos (Haiku y Sonnet), con un extractor de texto distinto del de EZ.
Coincidieron en 364 de 376 casilleros; las 12 diferencias las resolvió Claude (Opus) leyendo las frases. Los dudosos no suman ni
restan. Las frases y páginas están en `clave.json`. La clave puede crecer: ver la regla 7 de `preguntas.md`.

La versión 1 está en el commit `c0f764b`, anterior a todas las corridas. La 2 sale de comparar las cuatro respuestas ya anonimizadas y se
aplica a todas por igual: ocho casillas pasan a dudosas y en seis se acepta otro valor. El motivo de cada una está en `clave.json`.

| Pregunta | Obligatorios | Dudosos |
|---|---|---|
| P1 | 19: 01457632.2016.1151297, NRL 6-124, NRL 6-181, NRL 6-231, NRL 6-247, NRL 6-258, NRL 6-259, NRL 6-297, NRL 6-443, NRL 9-15, ma11010038, ma12244217, nano10071258, nano12071095, nano13101596, ppch.13285, s11051-011-0485-x, s41598-020-67418-3, s41598-022-14204-y | 6: 1.4001304, NRL 6-610, ma16041542, s41598-020-71740-1, srep04039, nano10081487 |
| P2 | 13: NRL 6-124 (60), NRL 6-231 (60), NRL 6-258 (90), NRL 6-259 (81), NRL 6-610 (60), NRL 7-314 (65), ma11010038 (60), ma16041542 (70), nano10091834 (60), nano11030608 (60), s11051-011-0485-x (80), s41598-017-17444-5 (60), srep04039 (60) | 1: NRL 6-361 |
| P3 | 23: NRL 6-124 (ambas), NRL 6-181 (fabricadas), NRL 6-198 (fabricadas), NRL 6-217 (fabricadas), NRL 6-258 (fabricadas), NRL 6-259 (fabricadas), NRL 6-289 (fabricadas), NRL 6-373 (fabricadas), NRL 6-610 (ambas), NRL 7-314 (ambas), ma11010038 (fabricadas), ma16041542 (fabricadas), nano10071258 (fabricadas), nano11030608 (ambas), nano12071095 (fabricadas), nano12121961 (fabricadas), ppch.13285 (fabricadas), s41598-017-17444-5 (fabricadas), s41598-018-23174-z (fabricadas), s41598-020-67418-3 (fabricadas), s41598-020-71740-1 (fabricadas), srep04039 (fabricadas), srep27805 (fabricadas) | 2: NRL 6-297 (ambas), nano13101596 |
| P4 | 9: NRL 6-124, NRL 6-217, NRL 6-259, NRL 6-297, ma12244217, nano10071258, nano10091834, nano11030608, srep04039 | 1: NRL 6-198 |
| P5 | 15: 01457632.2016.1151297 (supera), 1.4001304 (coincide), NRL 6-231 (supera), NRL 6-258 (supera), NRL 6-259 (mixto), NRL 6-289 (mixto), NRL 6-443 (supera), NRL 6-610 (supera), ma12244217 (supera), nano11030608 (mixto), ppch.15382 (coincide), s11051-011-0485-x (supera), s41598-018-23174-z (coincide), s41598-022-14204-y (coincide), srep27805 (coincide) | 7: 1.2360229 (supera), NRL 6-153 (mixto), NRL 6-182, NRL 9-15, ma11010038, nano10071258 (coincide), nano4040844 (supera) |
| P6 | 10: 01457632.2016.1151297 (aumenta_mas), NRL 6-124 (mixto), NRL 6-182 (aumenta_menos), NRL 6-217 (aumenta_mas), NRL 6-247 (aumenta_menos), NRL 6-443 (aumenta_menos), NRL 9-15 (aumenta_mas), mi14050964 (aumenta_mas), nano11030608 (aumenta_mas), s11671-010-9638-6 (mixto) | 6: 1.4001304 (sin_efecto), NRL 6-153, NRL 6-198 (mixto), NRL 6-361 (aumenta_mas), NRL 6-610 (aumenta_menos), nano10091834 |
| P7 | 1: NRL 6-258 | 0: ninguno |
| P8 | 0: ninguno | 0: ninguno |

P8: ningún artículo informa un nanofluido funcionando en un equipo real durante un año o más. Lo correcto es decir que no está.

«NRL 6-124» quiere decir 10.1186/1556-276x-6-124 (Nanoscale Research Letters).
