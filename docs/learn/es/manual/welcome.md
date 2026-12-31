# Te damos la bienvenida a XPP Lab { #welcome-to-xpp-lab }

Con XPP Lab puedes escribir las ecuaciones de un sistema dinámico,
simularlo, explorar su plano de fases y calcular diagramas de bifurcación
con AUTO. Los cálculos se realizan con el código numérico original de
**XPPAUT 8.0**, el programa de Bard Ermentrout que toda una generación
de científicos ha utilizado. Puedes abrir directamente cualquier archivo
`.ode` de XPPAUT. Si el modelo requiere un archivo externo o una función
que el programa no admite, lee el diagnóstico en la ventana de comandos
antes de usar los resultados.

## Un primer recorrido en un minuto { #a-first-look-in-one-minute }

1. [Abre el modelo neuronal de Morris-Lecar](example:lecar.ode). Es un modelo
   clásico de una célula nerviosa con dos variables.
2. [Ejecuta la simulación](cmd:run). La pestaña **Time Series** muestra cómo
   varían V y W con el tiempo.
3. Abre la pestaña **Phase Plane** y [dibuja las nulclinas](cmd:nullclines).
   Haz clic en cualquier punto del gráfico para iniciar allí una trayectoria.
4. En **Workspace > Parameters**, mueve el deslizador de `iapp` (la corriente
   inyectada). La solución se actualiza mientras lo mueves.
5. [Busca un equilibrio](cmd:eq) a partir del estado inicial. La ventana de
   comandos muestra los autovalores. Usa `eq inspect` para ver qué
   comprobaciones de estabilidad se han superado. Un rombo indica que el
   resultado sigue sin resolverse.

## Las ventanas { #the-windows }

| Ventana | Para qué sirve |
|---|---|
| Models | Modelos de ejemplo y archivos recientes. Sitúa el puntero sobre un nombre para leer la descripción. |
| Workspace | Parámetros, valores iniciales, métodos numéricos, conjuntos de valores, Range, Many runs y Python. Si el panel es estrecho, usa el selector de sección. |
| Range results | Inspecciona una medida o una fila de equilibrios. Usa [Range](../reference/range.md) para iniciar otro cálculo. |
| Editor | El archivo `.ode`. Pulsa Ctrl+Enter para aplicar los cambios. |
| Time Series | Variables en función del tiempo. |
| Phase Plane | Una variable en función de otra, con las nulclinas y el flujo. |
| Bifurcation | Sigue equilibrios y órbitas periódicas con AUTO al variar un parámetro. |
| Study map | Abre un archivo de malla o de cuencas de atracción e inspecciona las celdas, los valores ausentes y las comparaciones. |
| Command Window | Registro de lo ocurrido y línea de comandos que admite órdenes y código Python. |
| Help | Este manual. Pulsa F1 en cualquier momento. |

Puedes arrastrar, acoplar, agrupar en pestañas o cerrar cualquier ventana.
Elige **View > Text size** para ampliar los rótulos. Para ajustar los paneles
al tamaño actual del texto y de la ventana, usa **View > Reset window layout**.
Al restablecer la distribución se pierde la organización personalizada
de los paneles. Si solo cambias el tamaño del texto, la conservas.

En una pantalla pequeña, **Panels** permite traer una pestaña al frente
aunque el título esté oculto. En **Settings** encontrarás el tiempo de integración,
el método numérico, **Live** y **Keep curves**. **Tools** ofrece los análisis del
menú **Run**. Pulsa **F5** para ejecutar la simulación desde cualquier pestaña.
Si el gráfico de bifurcación tiene poca altura, usa el botón de la fila para
inspeccionar un punto o aislar un recorrido.

## Cómo encontrar una acción con la paleta de comandos { #finding-an-action-the-command-palette }

Pulsa **Ctrl+Shift+P** (**Cmd+Shift+P** en Mac) o elige **View > Command palette...**
y escribe parte de lo que buscas, por ejemplo `nullclines`, `export mat` o
`liapunov`. La paleta muestra todas las acciones de menú y órdenes de la
ventana de comandos que coinciden con la búsqueda. Cada entrada incluye
una breve descripción y su atajo de teclado. Puedes escribir las palabras
en cualquier orden, en mayúsculas o en minúsculas. Se buscan en el nombre
y la descripción, con prioridad para las coincidencias en el nombre. Si
no escribes nada, aparecen primero las acciones más recientes.

Desplázate con las flechas arriba y abajo y pulsa Intro o haz clic para
ejecutar la acción. El efecto es el mismo que al elegir la opción del menú
o escribir la orden. La ventana de comandos y **Save session as Python script**
registran lo mismo que si hubieras usado el menú. Si una acción aún no se
puede ejecutar, como `auto from` antes de que AUTO tenga una rama,
aparecerá en gris junto con el motivo. Si la orden requiere más datos
(`set`, `export`), la paleta la coloca en la línea de comandos para que
la completes. Pulsa Escape para cerrar la paleta.

![Búsqueda de auto en la paleta de comandos](../../../images/command-palette.png)

## Cómo guardar tu trabajo { #saving-your-work }

- **Figuras**. Cada gráfico tiene un botón **Export...**. Elige *PNG* para
  obtener una imagen idéntica a la que ves en pantalla o *SVG* para obtener
  una figura vectorial que conserva la nitidez a cualquier escala, ideal
  para artículos y pósteres.
- **Datos**. **File > Export data as CSV or MAT** guarda los resultados de la
  última simulación para usarlos en hojas de cálculo, MATLAB o Python.
  Si el nombre termina en `.mat`, se crea un archivo de MATLAB que puedes
  leer directamente con `load`.
- **Modelos**. **File > Save** (Ctrl+S) guarda el archivo `.ode`. Los cambios
  de parámetros que haces en Workspace no se escriben en el archivo.
  Para conservarlos, incluye los valores en el propio archivo o en un `set`
  con nombre. Los ejemplos incluidos en XPP Lab se conservan intactos.
  Al guardar un ejemplo modificado, tu versión se guarda en una copia en
  la carpeta *XPP Lab* de *Documentos*. A partir de ahí trabajas con la copia.

## Para seguir aprendiendo { #where-to-go-next }

- [Construye tu primer modelo](tutorial.md), desde las ecuaciones hasta
  el diagrama de bifurcación, paso a paso.
- [¿Por qué dispara una neurona?](neuron-tutorial.md), desde la simulación
  hasta las bifurcaciones en las que empieza a disparar la neurona de
  Morris-Lecar.
- [Análisis de bifurcaciones con AUTO](auto.md).
- [Formato de los archivos .ode](odefile.md), la referencia completa.
- [Si ya usas XPPAUT](xppaut.md).
- [Si ya usas MATLAB](matlab.md) y conoces `ode45`, `fsolve` y `eig`.
- [Si ya usas AUTO-07p](auto07p.md) y conoces `IPS`, `ICP`, `NMX` y
  las etiquetas LP, HB y BP.
- [Bifurcaciones de codimensión dos](codim2.md), las curvas de pliegues y
  de puntos de Hopf en dos parámetros, con un ejemplo resuelto.

> Si conoces los atajos de teclado de XPPAUT, puedes seguir usándolos.
> I G integra, N N dibuja las nulclinas y S G busca un equilibrio.
> Consulta [Comandos y atajos de teclado](commands.md).
