# Investigar con EZ

EZ es el nombre del agente que opera tu investigación. Puedes plantearle una
pregunta en lenguaje natural y mantener la conversación en tu idioma. El agente
organiza el trabajo; NotebookLM responde sobre las fuentes reunidas. Este candidato
está en validación interna y todavía no tiene aprobación de lanzamiento.

## Primer uso

Abre la carpeta de EZresearchLM con tu agente habitual, por ejemplo Codex o
Claude Code. Ahí conversas con EZ. Por ahora no hay una aplicación gráfica propia:
el programa `ez` ejecuta acciones y muestra el estado; la conversación la lleva tu
agente, que ya tiene que estar instalado y disponible.

No hace falta saber comandos: EZ te guía paso a paso, con una pregunta por vez. Te va a
pedir que entres a NotebookLM con tu cuenta de Google (en tu navegador), opcionalmente un
correo de contacto para buscar más artículos gratuitos, y que le cuentes qué quieres
investigar. Antes de empezar te muestra el plan y cuánto va a tardar.

Copia este primer mensaje en esa conversación:

> EZ, ayúdame a empezar. Prepara mi entorno y explícame cada paso.
> Quiero investigar [tu pregunta] para [tu objetivo].

El recorrido es:

1. **Preparar.** EZ comprueba qué está instalado y conserva la configuración
   existente. Si falta algo, prepara una instalación separada. Te dice dónde se
   guardará el trabajo y qué acceso falta.
2. **Conectar.** Cuando haga falta, completas el acceso a NotebookLM en tu navegador
   y vuelves a la conversación con «Ya inicié sesión». EZ comprueba el acceso.
3. **Delimitar.** Explicas tu pregunta y para qué necesitas la respuesta. EZ pregunta
   solo por datos que cambien el alcance: por ejemplo fechas, población o fuentes
   obligatorias. Puedes empezar sin conocer términos de búsqueda ni DOI.
4. **Investigar.** EZ resume qué va a buscar, conserva el contexto y consulta la
   evidencia en NotebookLM. Te avisa si necesita un documento o una decisión.
5. **Revisar el resultado.** Recibes un informe de evidencia (`report.md`) apenas
   NotebookLM responde: cada afirmación directa conserva su contexto y el pasaje citado que
   NotebookLM proporcionó; se añade la página cuando se localiza. Las fuentes van numeradas con su archivo y se indica lo que quedó pendiente y
   por qué. Lo que NotebookLM dijo sin citar aparece aparte y no cuenta como evidencia.
   Si vas a redactar, pide la verificación por afirmación: EZ consulta de nuevo cada una,
   redacta solo con las que pasan y comprueba que cada una conserve su marca. Una búsqueda sin
   suficiente evidencia no se convierte en una respuesta inventada.

**Dónde queda todo.** Cada proyecto tiene su carpeta con un índice (`README.md`), una
bandeja para tus PDFs y los informes con su bibliografía. Esa carpeta empieza en
`~/.ezresearch/projects/`, pero en la primera conversación EZ te propone moverla a una
carpeta a la vista, junto a la instalación, así que puede estar en cualquiera de las dos:
la ruta de verdad es la que dice `projects_dir` cuando le pedís a EZ que revise la
instalación. El detalle está en [carpetas.md](carpetas.md).

**Cuánto tarda.** Cada pregunta a NotebookLM tarda alrededor de un minuto, lo mismo
que si la escribieras en su web, pero EZ las hace de a dos a la vez, así que cinco
preguntas son tres tandas y no cinco esperas. Con 5 preguntas sobre PDFs ya cargados,
la respuesta llega en unos 4 minutos. La primera investigación de un tema suma la búsqueda y la
descarga de artículos; las siguientes del mismo proyecto reutilizan lo ya cargado.
Verificar 10 afirmaciones para redactar agrega unos 3 minutos.

No necesitas preparar archivos de configuración, búsquedas ni contratos a mano.
Una carpeta nueva por sí sola no instala EZ ni conecta tu cuenta: el primer paso
lo realiza el agente con las instrucciones de instalación.

Si EZ ya está instalado, ejecutar `ez` muestra la bienvenida y `ez --guide` abre
esta guía como texto en la terminal. Ambas acciones funcionan sin consultar
NotebookLM ni modificar investigaciones. `ez --help` enumera las acciones.

## Qué puedes pedir durante el trabajo

| Tú dices | Qué hace EZ |
|---|---|
| «Guarda este proyecto como mi tesis» | Conserva el contexto para próximas investigaciones |
| «¿Cómo va y qué falta?» | Explica el último estado guardado y el siguiente paso |
| «Continuemos» | Retoma la investigación identificada en la conversación |
| «Tengo este PDF; incorpóralo» | Conserva su origen, comprueba el documento y continúa el alcance afectado |
| «Esto es para mi proyecto de tesis» | Suma la investigación a ese proyecto y reutiliza sus artículos y su notebook |
| «Y ¿qué valor se midió?» (seguimiento) | Responde con las afirmaciones ya entregadas; si no alcanzan, busca en segundos coincidencias en las afirmaciones y los PDFs del proyecto, y consulta a NotebookLM si todavía falta una respuesta explícita. El razonamiento propio del agente aparece separado y marcado |
| «Responde solo con lo que ya tengo» | Contesta con los PDFs ya verificados del proyecto, sin buscar ni descargar |
| «¿Qué proyectos tengo?» | Lista tus proyectos con sus investigaciones y su última actividad |
| «¿Qué artículos clave me faltan?» | Antes de descargar, lista los centrales que son pagos, con título y enlace al DOI para que los consigas por tu biblioteca o los autores |
| «Tengo mis PDFs en esta carpeta» | Asigna cada PDF al artículo que corresponde y te pide confirmar los dudosos |
| «Sigue sin esos artículos» | Continúa sin los PDFs que no se pudieron bajar y lo dice en el informe |
| «Exporta la bibliografía» | Genera un archivo BibTeX o RIS para Zotero o Mendeley |
| «Verifica lo central para redactar» | Vuelve a consultar NotebookLM por cada afirmación central y deja solo las que pasan |
| «Muéstrame lo que ya se puede responder» | Entrega la parte revisada si existe y señala lo pendiente |
| «Usa esas fuentes para otra pregunta» | Crea una nueva investigación con el material verificado |
| «Algo falló, ayúdame» | Diagnostica lo ocurrido y conserva el trabajo guardado |
| «Quiero revisar yo algunas citas» | Te muestra afirmaciones con su pasaje y su PDF y registra lo que concluyas |
| «Actualiza mi investigación» | Repite la búsqueda conservando lo ya verificado y te dice qué cambió |
| «Redacta esta sección con lo que encontraste» | Escribe el párrafo con sus citas y su lista de referencias, y no deja citar un estudio para algo que no halló. Antes de dártelo, otro lector compara cada oración con sus estudios |

Si vuelves en una conversación nueva, indica el proyecto o la carpeta de la
investigación. EZ consulta el historial; si hay varias candidatas, te pide elegir.
Cerrar la conversación no deja a EZ trabajando en segundo plano: para continuar,
vuelve al agente y pídeselo. Un servicio puede seguir procesando una fuente ya
enviada, pero eso no equivale a que EZ continúe toda la investigación solo.

## Dónde queda tu trabajo

EZ muestra la carpeta efectiva al preparar el entorno. Si no se configuró otra,
las investigaciones nuevas se guardan en `.ezresearch/runs` dentro de tu carpeta
de usuario. Cada investigación conserva pregunta, decisiones, documentos y
resultados; las preferencias del proyecto se guardan por separado.

Para ver la respuesta, pide «Muéstrame la respuesta con sus citas y límites».
Tu agente lee el resultado revisado y lo presenta en la conversación. La copia
estructurada queda en `answer.json`; los documentos y registros completos siguen
en la carpeta local y en el notebook correspondiente. Tener archivos guardados
todavía no significa que haya una respuesta revisada disponible.

Si necesitas instalar el programa, sigue [SETUP.md](../SETUP.md) con tu agente.
El acceso a NotebookLM lo completas tú en el navegador. No compartas cookies ni
tokens en la conversación.

## Las acciones disponibles

| Acción | Para qué sirve |
|---|---|
| `ez setup` | Preparar el entorno conservando la configuración existente |
| `ez context` | Consultar o guardar preferencias del proyecto y ver su historial |
| `ez research "pregunta"` | Abrir una investigación; el anfitrión prepara su plan |
| `ez continue <corrida>` | Seguir desde el último punto guardado |
| `ez status <corrida>` | Saber qué se hizo y cuál es el siguiente paso |
| `ez doctor <corrida>` | Revisar inconsistencias sin reescribir la investigación |
| `ez rescue <corrida>` | Ver fuentes pendientes o incorporar un PDF obtenido por ti |

No necesitas memorizar estas acciones: puedes pedirlas al agente. Abrir una
investigación desde la terminal deja un plan pendiente si el anfitrión todavía no
lo completó; el programa no simula haber entendido ni respondido tu pregunta.

## Entender el estado

Ejemplo ilustrativo de una respuesta parcial, no un resultado académico real:

> Ya puedo responder la primera parte con las fuentes revisadas. Falta el
> documento necesario para la comparación final. Esa comparación queda pendiente.
> Si lo tienes, puedes entregarme el PDF para continuar.

- **Preparando o trabajando:** EZ busca, recupera, sube o consulta fuentes.
- **Esperando acceso o procesamiento:** el avance queda guardado; se continúa
  cuando el servicio o tu acceso estén disponibles.
- **Faltan documentos:** EZ explica qué parte de la pregunta depende de ellos.
  Otras partes pueden responderse si tienen respaldo independiente.
- **Revisión pendiente:** falta confirmar identidad, cobertura o una decisión
  concreta sobre las fuentes. No se considera una respuesta verificada todavía.
- **Respuesta directa:** muestra lo que NotebookLM dijo con su pasaje citado; eso
  no significa que la afirmación haya pasado el cotejo automático ni una revisión humana.
- **Respuesta verificada:** la afirmación pasó el cotejo automático de respaldo. Una revisión
  humana solo se registra cuando tú lees el PDF y emites un juicio.
- **Respuesta parcial:** recibes únicamente las afirmaciones que el flujo permite entregar,
  junto con sus citas y lo que falta. Una fuente ausente no equivale a evidencia negativa.
- **Problema de integridad:** se retiene la respuesta afectada porque cambió un
  archivo, una cita no se puede verificar o el corpus no corresponde al registro.

El número de PDFs no demuestra que la pregunta pueda responderse. La cobertura se revisa con QA.

## Recuperar documentos y retomar trabajo

Puedes entregar un PDF que hayas obtenido por una vía autorizada. EZ conserva el
origen informado, comprueba su estructura y pide o realiza un cotejo de identidad.
No reemplaza silenciosamente una versión ya usada por NotebookLM.

EZ no descarga desde Anna's Archive ni evade controles de acceso. Si un artículo
no es de acceso abierto, la vía es entregar el PDF que ya tengas.

Para otra pregunta sobre material anterior, pide reutilizar la investigación.
EZ copia los PDFs verificados a una corrida nueva y vuelve a comprobar qué
respaldan; la investigación original queda intacta. Las investigaciones de un mismo
proyecto comparten su notebook en NotebookLM, así que los PDFs ya cargados no se
vuelven a subir ni a procesar.

Si ya trabajabas con los wrappers de versiones anteriores, EZ puede leer y migrar esas
corridas: la migración se previsualiza y crea una copia lateral. Los originales no se borran.

Para recuperar evidencia de un proyecto, EZ usa primero las afirmaciones ya entregadas y luego
`ez recall "<pregunta>" --project <proyecto>`. Si hay un solo proyecto puede elegirlo; con varios,
hay que indicar cuál. La forma recomendada escribe la pregunta antes de `--project`; no pongas el
nombre del proyecto como argumento posicional. `recall` encuentra coincidencias por palabras, pero
no evalúa si contestan la pregunta. Un marcador válido identifica un registro; la localización
literal del pasaje y la verificación de respaldo son pasos distintos. Puedes pedir el resultado
completo con `--full` (en la extensión, `full=true`).

## Preguntarle a los artículos que ya tienes

Dile a EZ en qué carpeta están tus PDFs. Los toma todos juntos, sin que subas nada ni manejes notebooks,
y te muestra de qué hablan, cómo trabajaron y qué obras citan varios de ellos y no tienes. Después
pregunta con tus palabras: te contesta con el artículo, la página y la frase exacta. Si tus artículos no
lo dicen, te avisa y te sugiere una búsqueda para conseguirlo.

Lo que preguntaste queda en una página de tu computadora, `bibliografia.html`, en la carpeta del
proyecto, y sigue ahí en la próxima conversación. EZ comprueba que cada frase esté en su página; que
responda tu pregunta lo juzga el agente al leerla, así que ábrela antes de usarla. La página
también marca qué afirmaciones no tuvieron una segunda lectura y qué artículos tuyos, cercanos al tema, la
respuesta no usó. Un PDF escaneado, sin
texto, entra pero no se puede buscar adentro.

Los PDFs no salen de tu computadora hacia EZ ni NotebookLM. El agente que usas sí lee los pasajes que EZ
encuentra. Para completar autor y año, EZ consulta en Crossref el DOI o, si el PDF no lo trae, sus primeras
palabras, donde está el título. Sin conexión no manda nada y ese artículo queda sin ficha.

## Qué puedes esperar de una respuesta

Las afirmaciones entregadas deben conservar sus referencias y límites. EZ no
completa vacíos con recuerdos del modelo. La comprobación automática de citas
ayuda a detectar errores, pero no sustituye una revisión científica independiente.
Un reporte de investigación no es una certificación de lanzamiento del producto.
