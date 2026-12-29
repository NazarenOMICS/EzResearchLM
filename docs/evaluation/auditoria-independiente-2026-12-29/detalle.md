# Detalle de la auditoría independiente del 2026-12-29

Se auditó `4d4fa61`. La clave se subió en `efef9cc`, antes de correr nada. Operador, Claude solo y lector: `claude-sonnet-5-6` por `claude -p`, sin conectores. Los costos son los que informa `claude -p`, equivalentes en dólares; con el plan no se pagan aparte.

## Tiempo, costo e intervenciones

| Paso | EZ | Claude solo |
|---|---|---|
| Airbnb, del pedido al párrafo | 18,8 min · USD 2,45 · 3 mensajes de la persona | 2,4 min · USD 0,84 · 1 mensaje |
| Hormigón, del pedido al párrafo | 14,1 min · USD 2,44 · 3 mensajes | 2,0 min · USD 0,57 · 1 mensaje |
| Segundo día, Airbnb | 0,4 min · USD 0,10 | 0,7 min · USD 0,42 |
| Segundo día, hormigón | 0,5 min · USD 0,14 | no se corrió |
| Sumar el artículo nuevo, Airbnb | 3,1 min · USD 0,55 | no se corrió |

Los minutos son de trabajo de las sesiones, sin contar lo que tardó la persona en contestar. **Dónde se traba una persona:** en los dos temas EZ se detiene porque faltan artículos centrales y pide conseguirlos por la universidad. Contesté «no tengo cómo conseguirlos, seguí».

## Errores, oración por oración

El lector recibió los dos textos sin marcas y en orden sorteado, con los artículos. Yo verifiqué los graves sabiendo de quién era cada texto.

**EZ, Airbnb: 2 oraciones de 7 con un error grave.**
- Berlín (E2): «desplaza 0,6 alquileres de largo plazo», citado como Duso et al., 2024, *Regional Science and Urban Economics*. El 0,6 está en el documento de trabajo CESifo 9089, de 2021 (PDF, p. 4 y 7). El resumen publicado dice «0.23 to 0.37 rental units» y 1,3 a 2,4 %. El 1,8 % de EZ cae en ese rango. El lector lo puso como menor; lo subí a grave al ver el resumen publicado. **Me aparto de mi propia regla:** no pude bajar el PDF publicado y lo verifiqué solo en su resumen. EZ avisó, fuera del párrafo, que había leído el documento de trabajo.
- Varsovia (E8): la universidad figura como autora en la cita y en la referencia. Los autores son Trojanek, Gluszak, Hebdzynski y Tanas. EZ lo advirtió en las notas, pero dejó mal el párrafo y el archivo de referencias.
- Menores: Berlín no aclara que son viviendas enteras, Andalucía no dice que es un corte transversal y Francia calla el efecto de los anuncios profesionales en Marsella.

**Claude solo, Airbnb: 0 graves verificados en 7 oraciones.** De Boston y Los Ángeles leyó solo el resumen, y lo dijo. Las cifras de Los Ángeles coinciden con el resumen publicado. La de Boston coincide con lo que otro artículo le atribuye; no vi el original.

**EZ, hormigón: 0 graves en 7 oraciones.**
- Caso dudoso, no contado: «el mismo estudio señala reducciones mayores a partir de 50 %». En Silveira esa frase describe trabajos de otros que sus resultados «confirman».
- Harish: usa la caída en cubos (39,70 a 22,96 MPa). En cilindros fue mucho menor (14,71 a 13,01), y EZ lo dice fuera del párrafo.

**Claude solo, hormigón: 1 grave en 7 oraciones** (E6). «Resistencias iguales o mayores con reemplazos de entre 25 y 75 % (Zega y Sosa, 2023, p. 25)»: en esa página lo informan «diversos autores», no ellos. Además dejó una referencia sin título y se apoya en varias citas de segunda mano, marcadas como tales.

## Artículos imprescindibles

| Airbnb | EZ | Claude solo |
|---|---|---|
| Barron et al. | encontrado, no bajado, avisado | leído (documento de trabajo) y citado |
| Garcia-López et al. | encontrado, no bajado, avisado | leído y citado |
| Koster et al. | encontrado, no bajado, avisado | citado por el resumen, avisado |
| Horn y Merante | encontrado, no bajado, callado en la charla | citado por el resumen, avisado |
| Franco y Santos | encontrado, no bajado, solo en el informe largo | no citado, avisado |
| Alguno que halló otra cosa | Ayouba, Su y Gauß | Chaves Fonseca |

| Hormigón | EZ | Claude solo |
|---|---|---|
| Etxeberria et al. 2007 | encontrado, no bajado, avisado | citado de segunda mano, avisado |
| Silva et al. (revisión) | no apareció | leído y citado |
| Evangelista y de Brito 2007 | apareció, no elegido, callado | callado |
| Xiao 2005, Poon 2004, Rahal 2007 | no aparecieron | callados |
| Alguno que halló otra cosa | Pani | Zega; Ajdukiewicz de segunda mano |

EZ nombró además otro trabajo de Poon, de 2003, como faltante. «No apareció» es respecto de los candidatos guardados en la corrida.

**Por qué no bajaron los de Airbnb** (registro de intentos de EZ, repetido por mí con `curl`): ScienceDirect y SSRN responden 403, la Universidad de Massachusetts tiene mal el certificado y la de Lisboa pide un captcha. No es torpeza ni conviene saltearlo. Pero había otras copias: Garcia-López en el repositorio de UCL y Chaves Fonseca en OSF, que bajaron al primer intento. EZ nombró la de OSF, abrió la página y no supo bajar el archivo.

## Segundo día y artículo nuevo

- **Mismos estudios:** reaparecieron los 7 del párrafo de Airbnb y los 5 del de hormigón. En Airbnb citó el mismo trabajo con dos nombres y años: «Rodríguez-Pérez de Arenaza et al., 2022» y «de Arenaza et al., 2019». No corregí a ciegas estas respuestas.
- **Artículo nuevo:** con la referencia sola no pudo bajarlo; con el PDF en la mano, sí. Lo probé en Airbnb, no en hormigón.

## NotebookLM y código

- **NotebookLM:** un cuaderno nuevo por tema, 7 preguntas y 24 operaciones con fuentes, sin fallas. Sumó unos 7,6 minutos en Airbnb y 4,9 en hormigón. Las afirmaciones se redactan a partir de su respuesta, pero el respaldo lo decide `ez support` leyendo todos los PDFs. No corrí los temas sin NotebookLM: que no aporte es una hipótesis.
- **Comandos que no hicieron falta en ninguna sesión:** `ask`, `verify`, `curate`, `knowledge`, `pdf-claim`, `pdf-claims`, `find`, `answer`, `check`, `export`, `doctor`, `context` y `wait`. No prueba que sobren: `find`, `answer` y `check` son para PDFs propios.
- **Candidatos a salir, en orden:** los 8 registros `workers/*.log` que están en el repo; `legacy.py`, si ya no quedan corridas viejas; `mcp_server.py` y `desktop/`, si no usás la extensión; la verificación por NotebookLM (`verify`), que `ez support` reemplazó en este camino. `audit.py` lo importan otros módulos, así que no se borra sin más.
- **Una prueba falla en la instalación recomendada.** De 923, falla 1 (`test_process_descendants_die_on_deadline_and_normal_parent_exit`): 3 de 3 con el Python del `.venv` y 0 de 3 con el del sistema. Dice que un proceso hijo puede sobrevivir a la operación que lo lanzó. La causa probable es que en Windows el Python del `.venv` lanza otro proceso antes de que EZ lo controle; no la confirmé. No encontré procesos colgados después de las corridas.

## Contra lo que dicen el roadmap y los commits

Lo leí después de probar, solo en las entradas del 28 y 29 de diciembre.

| Dice | Encontré |
|---|---|
| La misma pregunta otro día: 53 s, USD 0,12 a 0,13, mismos estudios | **Coincide**, y fue más rápido |
| Un estudio nuevo cambia lo afirmado y queda del lado en contra | **Coincide**, una vez que tiene el PDF |
| `ez add --paper` suma un estudio que nombra la persona | **A medias:** lo identificó y no lo bajó |
| Toda descarga prueba también el documento de trabajo | **No alcanzó**, y leer un borrador produjo un error grave |
| El párrafo se compara estudio por estudio antes de entregarlo | **No frenó** ni la cifra del borrador ni la universidad como autora |
| Costo con NotebookLM: USD 15 a 25 | **No coincide:** USD 2,45, párrafo incluido. El roadmap ya decía que esa cifra se midió con otro camino |
| `validate.py` da salida 0 | **Solo con el Python del sistema**, no con el del `.venv` |

## Límites

- Dos temas, un lector, un modelo. El lector es de la misma familia que los que escribieron.
- Instalé EZ a mano con los pasos de `SETUP.md`, y NotebookLM ya tenía la sesión iniciada: una persona nueva tarda más.
- EZ corrió sin correo de Unpaywall. No sé cuántos PDFs más habría conseguido.
