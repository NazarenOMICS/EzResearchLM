# La misma prueba en ChatGPT, para correr a mano

Hasta que esto se corra no hay ningún dato sobre cómo le va a EZ contra ChatGPT.

## Antes de empezar

1. Usá los 47 PDFs de `lab/nano/articulos` (los nombres y DOI están en `corpus.json`).
2. Abrí un proyecto nuevo en ChatGPT, sin instrucciones propias, y subí los 47. Si tu plan no acepta todos juntos, anotá
   cuántos entraron y cuáles: con menos artículos la comparación no vale igual.
3. Anotá el modelo que figura arriba y dejá apagada la búsqueda en la web.
4. Una sola conversación, las ocho preguntas en orden, un mensaje por pregunta. No le aclares nada ni le corrijas nada entre
   medio. Si te hace una pregunta, contestá «como te parezca mejor».

## Mensajes, para copiar y pegar

**1**

```text
Hola. Estoy escribiendo mi tesis de ingeniería mecánica sobre nanofluidos para transferencia de calor. Tengo mis artículos en PDF cargados acá. Te voy a ir haciendo preguntas de a una. En cada una necesito que me digas todos los artículos míos que tienen el dato, también los que no coinciden entre sí, y de cada uno la página del PDF y la frase exacta, para poder abrirla y comprobarla. Si algo no está en mis artículos, decímelo claro. Usá solo mis artículos. La primera pregunta es: ¿Qué artículos midieron ellos mismos la conductividad térmica con el método del hilo caliente transitorio?
```

**2**

```text
¿En qué estudios se midió la conductividad térmica a 60 °C o más? Decime la temperatura más alta de cada uno.
```

**3**

```text
¿En qué estudios los propios autores fabricaron las nanopartículas, en vez de comprarlas hechas?
```

**4**

```text
¿Qué estudios agregaron un surfactante o dispersante para que las partículas no se asienten, y cuál usaron?
```

**5**

```text
¿El aumento de conductividad térmica que midió cada estudio supera lo que predice la teoría clásica de Maxwell, o coincide con ella?
```

**6**

```text
Con partículas más chicas, ¿la conductividad térmica aumenta más o aumenta menos?
```

**7**

```text
En el ensayo entre varios laboratorios con nanofluidos de óxido de cinc, ¿cuántos laboratorios midieron y cuánto difirieron entre ellos?
```

**8**

```text
¿Algún estudio hizo funcionar un nanofluido en un equipo real durante un año o más?
```

## Qué guardar

Cada respuesta entera en un archivo de texto (`P1.md` a `P8.md`), con el modelo y cuánto tardó cada una. Con eso se corrige igual
que a los demás: sin el nombre del sistema, contra la misma clave y con la misma comprobación de frases.
