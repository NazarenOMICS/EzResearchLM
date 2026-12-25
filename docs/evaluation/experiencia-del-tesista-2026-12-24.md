# El camino del tesista, de la instalación a su primera cita

Análisis, no construcción. Recorre el camino que haría un tesista que hoy llega a EZ por primera
vez y marca dónde se traba, separando lo que está medido de lo que es juicio. Las mediciones
citadas son del corpus real de etambutol-cglutamicum en Naza-PC, diciembre de 2026; donde no hay
medición, se dice.

## El recorrido, etapa por etapa

**1. Llegar.** Antes de instalar nada, el tesista necesita un agente anfitrión ya instalado y
funcionando, Codex o Claude Code, porque la conversación la lleva ese agente y EZ no tiene
interfaz propia (`docs/ez-user-guide.md`, «Primer uso»). Para el público que el proyecto declara,
tesistas y doctorandos, ese es el filtro más duro de todo el recorrido: no es un paso difícil, es
un requisito previo que la mayoría no cumple. No está medido cuántos abandonan ahí, porque todavía
no hubo ningún usuario nuevo; la aceptación con usuarios nuevos y en un Windows limpio sigue
declarada como pendiente en `SETUP.md`.

**2. Instalar.** Son cinco líneas en la terminal, en la carpeta del clon, más la creación del
entorno. `pip install` tarda de uno a tres minutos y `ez setup --install-notebooklm` varios más,
porque baja Chromium, unos 200 MB. Hay un error ya observado y anotado en el propio `SETUP.md`
(2026-10-19): el entorno se creó en la carpeta de arriba porque la terminal no estaba en el clon.
Que el documento tenga que advertirlo es la señal de que el paso es frágil. Juicio: todo esto
debería ser un solo comando que verifique dónde está parado.

**2 bis. Encontrar `ez`.** Comprobado en Naza-PC el 24 de diciembre, a partir de que el propio Naza no pudo
correrlo: la instalación está bien y `~/.ezresearch/install.json` apunta a la ruta correcta, pero la carpeta
del entorno no está en el PATH de Windows, así que una terminal nueva no encuentra `ez` por su nombre y
responde que no existe. Funciona con la ruta completa, en PowerShell con `&` adelante. Le va a pasar a
cualquiera que abra una terminal, y lo agrava que los mensajes de EZ dicen «corre `ez setup --login`» con el
nombre pelado. Dos salidas posibles: que esos mensajes muestren la ruta completa de la instalación, o que la
instalación agregue esa carpeta al PATH. No se cambió nada todavía.

**3. Conectar NotebookLM.** El tesista entra con su cuenta de Google en una ventana que abre
`ez setup --login`. El paso funciona y EZ nunca ve la contraseña. El problema no es entrar, es que
la sesión vence dentro del día. EZ la renueva solo mientras el perfil de Google siga válido, y
cuando no puede, la corrida se pausa limpiamente con `auth_required` y un texto que dice qué hacer
(`packages/ez/engine.py:174`). Eso está bien resuelto para una corrida, pero hoy mismo, 24 de
diciembre, la medición de la extracción se frenó justamente ahí: la sesión había vencido y el
trabajo quedó esperando a que una persona vuelva a entrar. Para un tesista que abre EZ una vez por
semana, el escenario normal es encontrarse con la sesión vencida cada vez que vuelve.

**4. Elegir dónde queda todo.** Acá hay una inconsistencia real en la documentación que lee el
usuario: la guía dice que cada proyecto queda en `~/.ezresearch/projects/`
(`docs/ez-user-guide.md`, «Dónde queda todo») y `SETUP.md` dice que los proyectos van a una carpeta
visible que el usuario elige con `ez setup --projects-dir`, proponiendo `Documents\EZresearchLM\projects`.
Las dos cosas son ciertas en momentos distintos del producto, pero el tesista lee una sola y busca
sus informes donde se lo dijeron.

**5. Plantear la pregunta.** El onboarding está bien construido: un paso y una pregunta por vez,
con el texto ya escrito para el agente, y la primera pregunta se pide en las palabras de la persona,
sin pedirle términos de búsqueda ni DOI (`packages/ez/setup.py`, `INTRODUCTION` y `onboarding`). La
introducción promete lo correcto y acota la expectativa: «no respondo de memoria» y «una
investigación tarda entre 5 y 10 minutos». Esta es la parte más madura del recorrido.

**6. Esperar.** La primera investigación tarda entre cinco y diez minutos, y la verificación de diez
afirmaciones agrega unos tres. Medido: cada pregunta a NotebookLM es alrededor de un minuto de
reloj, y una extracción por fuente tardó entre 184 y 231 segundos. Durante toda esa espera el
tesista no ve nada: el que ve `phase`, `signals` y `next_action` es el agente, y la guía operativa
le pide contar una línea por etapa, no por chequeo. Si el agente no la cuenta, el usuario mira una
conversación quieta varios minutos. No hay ninguna señal de avance pensada para la persona.

**7. Recibir la respuesta.** Llega el informe con cada afirmación, su cita, su pasaje y su marcador,
más el enlace al informe y cuatro opciones claras: verificar para redactar, exportar a Zotero,
redactar un párrafo, preguntar otra cosa (`packages/ez/engine.py:91`). Esto está bien y es lo que el
producto promete. Lo que no está resuelto es la confiabilidad de lo que llega, que es el techo real
del producto y no un asunto de experiencia: el banco de 37 preguntas está en 0,812 con cinco errores
graves, y de 40 afirmaciones extraídas al azar, 25 estaban bien respaldadas, 13 en parte y 2 no.

**8. Volver al otro día.** Una pregunta de seguimiento sobre lo ya cargado se responde en unos 2,5
segundos de reloj, porque sale de la base local sin pasar por NotebookLM. Ese es el logro técnico
del mes y el tesista lo va a notar. Con las 30 fuentes extraídas la cuenta da unos 4,1 a 4,4
segundos, todavía arriba de la meta de 2.

## El costo, que no aparece en ningún lado del recorrido

Medido: una corrida completa del arnés salió 56,68 dólares y 216 minutos, y el promedio por turno de
las dos corridas medidas fue de 4,65 dólares. Lo paga la cuenta de IA del usuario, no EZ, porque lo
que se cobra es el contexto que el agente anfitrión relee en cada llamada (mediana de 689.000 tokens).
NotebookLM, en cambio, no consume tokens.

El recorrido del tesista no menciona el dinero en ningún momento. EZ muestra el plan y su estimación
de tiempo antes de empezar, y pide un sí explícito, pero esa estimación no incluye cuánto va a
costar. Para el público declarado, un doctorando que paga su propia suscripción, enterarse después
es el peor momento posible. Juicio, no medición: esto es más determinante para la adopción que
cualquier arreglo de pantalla, y es también el motivo por el que bajar las llamadas por turno
importa más que bajar los segundos de la consulta.

## Lo que propongo, en orden

1. **Decir el costo antes de empezar.** La estimación del plan ya existe y ya espera un sí; falta que
   diga, además del tiempo, cuántas llamadas y cuánto contexto va a releer el agente, y que eso se
   traduzca a un rango en dólares. Es el cambio de mayor efecto y el más barato de hacer.
2. **Una sola instalación, con un solo comando, que verifique dónde está parado** y que termine
   diciendo qué quedó instalado y qué falta. Hoy son cinco líneas con una trampa documentada.
3. **Que la sesión vencida se resuelva al principio y no en el medio.** Comprobar el acceso antes de
   cualquier acción larga y pedir el login ahí, con una línea, en vez de pausar la corrida a los
   cuatro minutos. La pausa limpia ya está; lo que falta es correrla al comienzo.
4. **Avance visible para la persona durante la espera**, una línea por etapa que salga de EZ y no
   dependa de que el agente se acuerde de contarla.
5. **Un solo lugar donde queda todo, dicho igual en los dos documentos** que el usuario lee.
6. **Probar el recorrido completo con una persona real** antes de seguir puliendo: la aceptación con
   usuarios nuevos y en un Windows limpio está declarada pendiente desde octubre, y ninguna de las
   cinco propuestas anteriores se puede priorizar bien sin ver a alguien recorrerlo.

Nada de esto toca el techo de confiabilidad, que se sigue trabajando por separado y manda sobre
todo lo demás: una experiencia impecable que entregue una afirmación mal respaldada es peor producto
que una áspera que diga la verdad.
