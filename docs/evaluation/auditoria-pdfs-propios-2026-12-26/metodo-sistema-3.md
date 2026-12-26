# Método para responder sobre una carpeta de artículos

1. **Texto por página, una vez.** Extraé el texto de cada PDF a `texto/<nombre>.txt`, con una marca `[[PAGINA n]]` antes de
   cada página. Comprobá que ninguno haya quedado vacío o cortado; si alguno no se puede leer, decilo en cada respuesta.
2. **Leer, no buscar.** Una búsqueda por palabras se saltea los artículos que lo dicen de otra forma. La primera vez, hacé
   leer enteros todos los artículos: repartilos entre subagentes con el modelo haiku, en paralelo, de a 5 o 6 por
   subagente. Cada uno escribe una ficha por artículo en `fichas/<nombre>.md` con: tipo de trabajo (medición propia,
   revisión, teórico), materiales y de dónde salieron, cómo se prepararon las muestras, métodos y equipos, condiciones y
   rangos, resultados con sus números, comparación con la teoría o con otros trabajos, conclusiones y limitaciones. Cada
   dato va con su frase exacta y su página, y separa lo que hicieron los autores de lo que cuentan de otros.
3. **Una tabla por pregunta.** Armá `tablas/<pregunta>.md` con una fila por artículo, todos, y el dato pedido con su frase y
   página, o «no lo dice». Partí de las fichas; en las filas que la ficha no resuelve, hacé releer ese artículo entero
   para ese dato.
4. **Comprobar las frases.** Con un script, verificá que cada frase que vas a citar esté en la página que decís. Corregí o
   sacá las que no estén.
5. **Contar con código**, no a ojo. Mostrá juntos los artículos que se contradicen.
6. **Decir que algo no está** solo cuando todas las filas se leyeron para ese dato.
