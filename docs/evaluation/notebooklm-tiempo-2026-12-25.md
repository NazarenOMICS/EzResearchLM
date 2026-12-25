# Tiempo y tokens alrededor de NotebookLM, y el recorrido del tesista (2026-12-25)

Qué se construyó el 25 de diciembre sobre la prioridad que fijó Naza el 24 («la velocidad de la consulta local
está bien; el problema es el tiempo y los tokens que se gastan al trabajar con NotebookLM»), y qué queda
pendiente de medirse. Todo está en la rama `claude/notebooklm-tiempo-y-tokens`, con el CI en verde en las cuatro
combinaciones (Ubuntu y Windows, Python 3.10 y 3.12) y 741 pruebas offline, con el único error ajeno de
`test_mcp_server` (el `mcp` instalado es 2.x).

## De dónde salen los números

Medido el 2026-12-24 sobre las 11 corridas de la instalación y los registros del agente del 8 y el 13 de
diciembre. Las 5 investigaciones son 12.816 s de reloj: 33 % esperando a NotebookLM, 15 % otras llamadas y 52 %
fuera de las llamadas. Las 6 extracciones, que no buscan ni descargan, son 1.233 s con 85 % de NotebookLM. Por
pregunta, la mediana es 72 s de espera en una investigación y 32 en una extracción; por artículo, unos 10 s de
subida. En tokens, 283 llamadas y 117,9 M releídos: mientras NotebookLM carga y contesta, el agente gasta el
6 %, así que lo caro no es esperar sino todo lo que el agente hace alrededor.

## Lo que se construyó

**Preguntar de a dos** (`14c772f`). Esperar a NotebookLM cuesta lo mismo con una pregunta en vuelo o con dos: en
la medición en vivo del 24, sobre el corpus de 30 fuentes, dos preguntas tardaron 61,5 s contra 120 de a una,
sin mezcla entre las respuestas y con todas las citas apuntando a fuentes del notebook. Eso es −22 % de la
espera y −6 % del reloj en una investigación, y −38 % y −29 % en una extracción; con la verificación incluida,
−30 % y −8 %. `Engine.notebook_many` manda la tanda y lee cada resultado con el mismo lector que usa una
pregunta sola, así que las pausas (tamaño, cuota, acceso, formato) son las de siempre; `qa()` arma tandas de
`EZ_QUESTIONS_AT_ONCE`, 2 por omisión; `prefetch_verification` pide de a dos los lotes de verificación que
todavía no tienen respuesta y los guarda con el mismo recibo, así que `verify` los encuentra guardados y no
vuelve a preguntar. Cada pregunta sigue abriendo su propia conversación con `--new`, cada respuesta se asienta
sola en el journal, una sesión que vence en mitad de tanda manda el resto de a una y un lote que NotebookLM
rechaza por tamaño queda para `verify`, que lo parte.

**Cargar los PDF de a dos** (`263657d`). Una subida tarda alrededor de 10 s, así que 30 artículos se iban cinco
minutos solo en mandarlos. `upload()` reconcilia primero todas las fuentes contra lo remoto y le pasa a
`send_uploads` solo lo que falta; las tandas son de `EZ_UPLOADS_AT_ONCE`, 2 por omisión. La reconciliación no
cambió: título determinista, la tanda entera marcada como pendiente antes de que salga nada, y una subida que
llegó mientras la tanda fallaba se encuentra por su título en la corrida siguiente en vez de mandarse dos veces.
Esto NO está medido en vivo, a diferencia de las preguntas; `EZ_UPLOADS_AT_ONCE=1` vuelve al camino anterior.

**Avance visible** (`139fb05`). Una investigación tarda entre cinco y diez minutos y la persona miraba una
conversación quieta, porque `phase`, `signals` y `next_action` están escritos para el agente. Ahora el estado
lleva `progress`, una línea en palabras llanas con su conteo: buscando en los índices, descargando los PDF,
cargando los artículos («van 7 de 30»), preguntándole a NotebookLM, comprobando las afirmaciones. `ez wait` la
devuelve en cada respuesta y `AGENTS.md` manda decírsela a la persona tal cual, una vez por cambio y no en cada
chequeo.

**El costo antes del sí** (`0911fcc`, y `82c1401` para el tiempo). La estimación del plan ya decía cuántos
minutos; ahora dice también cuántos dólares de la cuenta de IA de la persona, con las anclas medidas (3,02 USD
una corrida sobre el corpus ya cargado; 56,68 USD tres investigaciones desde cero), y cuenta tandas en vez de
preguntas, así que cinco preguntas son tres tandas. Con cuatro preguntas desde cero el rango pasó de 11-27 a
9-25 minutos.

**Instalación de un comando** (`9e49781`). `scripts/install.ps1` y `scripts/install.sh` crean el entorno dentro
de la carpeta elegida, instalan con `requirements.lock`, corren `ez setup --check` y `ez setup`, y avisan con la
ruta exacta; `-AddToPath` es lo único que toca variables de entorno. Además, todo mensaje de EZ que nombra un
comando lo deletrea como funciona en esa máquina: `ez` cuando el nombre resuelve a esta instalación, y
`& "<ruta>"` en Windows cuando no, que es exactamente lo que le pasó a Naza el 24. Los instaladores se
escribieron leyendo, no corriendo: en el contenedor no hay PowerShell ni un Windows limpio, así que la primera
corrida de verdad sigue pendiente.

**Dónde queda un proyecto** (`eab7a4a`). La guía del usuario decía `~/.ezresearch/projects/` y `SETUP.md` decía
que la primera conversación ofrece moverlos a una carpeta a la vista. Las dos cosas son ciertas, así que la guía
ahora lo dice y nombra `projects_dir` como la ruta en la que confiar.

## Lo que falta

1. La extracción de las 30 fuentes y la corrida completa del arnés (~56 USD), las dos autorizadas por Naza y las
   dos frenadas porque necesitan su máquina con la sesión de Google.
2. Medir en vivo la carga de a dos y la verificación de a pares, que hoy están construidas pero sin medición
   propia.
3. La primera corrida real de `scripts/install.ps1` en un Windows limpio.
4. El dato sin explicar del 24: las mismas preguntas trajeron 25-47 citas por respuesta contra 60-74 el 13 de
   diciembre, también de a una, así que no es culpa del paralelo.
