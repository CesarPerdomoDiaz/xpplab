# Figuras para publicaciones { #figures-for-papers }

La ventana **Figure** permite preparar una figura para un informe, una tesis
o una revista. Ábrela con **View > Figure** o, en cualquier gráfico, con
**Export... > Add to the Figure window**. Puedes elegir el tamaño de página,
combinar varios paneles, añadir rótulos con fórmulas, personalizar los estilos
de línea y generar archivos PDF, SVG, EPS o PNG. La vista previa muestra
punto por punto el contenido del archivo.

Cada cambio queda registrado en la sesión en forma de código Python
(el [eco](../python/app.md)). Las llamadas a `xpplab.figure` reproducen
la figura y te permiten modificarla en un script
([Figuras en Python](../python/figures.md)).

## Parte de un gráfico { #start-from-a-plot }

Lo más rápido es usar un gráfico que ya tengas. En la ventana Time Series,
Phase Plane o Bifurcation, abre **Export...** y elige **Add to the Figure
window**. El gráfico se convierte en un panel. Puede contener las variables
de la serie temporal, la trayectoria del plano de fases con las simulaciones
múltiples y los equilibrios, o el diagrama de bifurcación con las ramas
estables e inestables en los colores de XPPAUT. Las órbitas se representan
mediante sus máximos y mínimos.

## Configura la página { #the-page }

- **Size** permite elegir una columna de revista (86 x 65 mm), 1.5 columnas,
  dos columnas (178 mm de ancho), una diapositiva o cualquier ancho y alto
  en milímetros. Las fuentes y líneas conservan su tamaño en puntos tal como
  saldrán impresas, independientemente del tamaño de la página.
- **Font** permite elegir una fuente sin remates (DejaVu Sans) o con remates
  (STIX, parecida a Times, habitual en artículos de LaTeX) y su tamaño en
  puntos. Los números de los ejes y la leyenda usan 0.85 veces ese tamaño.
  Los títulos usan 1.1 veces ese tamaño.
- **Rows** y **columns** fijan las filas y columnas de paneles. **Inset**
  inserta un panel pequeño dentro del seleccionado para ampliar un detalle.
  Su posición y tamaño se expresan como fracciones de los ejes del panel.

## Configura un panel { #a-panel }

Elige el panel en la lista o haz clic en él en la vista previa. A continuación
puedes configurar los siguientes elementos.

- **title**, **x label** e **y label** definen el título y los rótulos.
  El texto entre signos de dólar se interpreta como una fórmula, igual que
  en matplotlib y LaTeX. Prueba `$V_W$ [m/s]`,
  `Elevation $\Gamma$ [deg]`, `$\tilde{V}_{W,H}$`, `$T/(mg)$`,
  `$\lambda_+ > 0$` o `$1.109724/\sqrt{\Lambda}$`. Se admiten letras griegas,
  subíndices, superíndices, `\frac`, `\sqrt`, acentos (`\tilde`,
  `\hat`, `\bar`, `\dot`, `\vec`), símbolos (`\times`, `\pm`, `\leq`,
  `\approx`, `\infty`, ...) y `\mathrm{...}`. Los errores aparecen en rojo
  debajo del campo.
- Puedes dejar que los límites de **x** e **y** se calculen a partir de
  los datos con un margen del 5% o escribirlos a mano. Arrastra para
  trazar un rectángulo en la vista previa y ampliar esa zona. Haz doble
  clic para volver a ver todos los datos. **log** usa una escala logarítmica
  y **step** fija la separación entre las marcas del eje.
- Elige si mostrar la cuadrícula (**grid**) y si una unidad debe medir
  lo mismo en ambos ejes (**equal scales**), algo útil en el plano complejo
  o en un mapa. Para la leyenda (**legend**), deja que el programa elija
  la mejor esquina, elige una tú, colócala fuera del panel a la derecha u
  ocúltala.

## Series { #series }

La lista muestra las series del panel con sus colores. Selecciona una
para modificar su **label** (rótulo de la leyenda, que puedes dejar en
blanco para omitir la serie), **colour** (color), **line** (línea continua,
discontinua, punteada, de raya y punto o sin línea) y **width** (grosor
en puntos). Configura el **marker** (círculo, cuadrado, triángulo, rombo,
aspa, signo más, estrella o punto), su tamaño, su relleno y la frecuencia
con que se dibuja. Los factores **x scale** e **y scale** multiplican los
valores que se muestran. **y rad->deg** expresa en grados un ángulo calculado
en radianes. Un factor como 1/31.32 convierte la velocidad del viento en la
velocidad adimensional de un modelo.

Con **Add to this panel** puedes añadir distintos tipos de series.

- **Columns of the run** permite elegir dos columnas cualesquiera de la última
  simulación, incluidas las cantidades `aux`.
- **Many runs / shooting** añade las trayectorias de Workspace > Many runs
  (consulta [many](../reference/many.md) y [shoot](../reference/shoot.md))
  en una sola serie o en una por cada forma de terminación.
- **Bifurcation diagram** permite representar a lo largo del diagrama una
  variable o cantidad `aux` (su valor en cada estado estacionario o su máximo
  o mínimo en cada órbita), el período, la norma, los autovalores `re1`,
  `im1`, ... de los estados estacionarios (ordenados de mayor a menor parte
  real) o los multiplicadores de Floquet `mu1_abs`, `mu1_re`, `mu1_im`, ...
  de las órbitas (ordenados por módulo). El eje horizontal puede representar
  el parámetro u otra de estas cantidades. Al combinar `mu1_re` con `mu1_im`
  aparecen los multiplicadores en el plano complejo. **XPPAUT's styles**
  añade una serie por tipo de rama. También puedes elegir soluciones estables
  o inestables, estados estacionarios u órbitas, una rama o los puntos entre
  dos etiquetas (por ejemplo, la rama superior de un pliegue). Para calcular
  una cantidad `aux` a lo largo de las órbitas necesitas la solución completa
  de cada una. AUTO solo la conserva en los puntos etiquetados. Para tenerlas
  todas, fija **NPR** en 1 antes de seguir las órbitas.
- **Range (max/min)** añade los máximos y mínimos de una variable registrados
  en un barrido Range. Puedes superponer este diagrama de simulación directa
  al de AUTO.
- **Formula y = f(x)** dibuja una curva como `1.109724/sqrt(x)` en un intervalo
  de x para comparar los datos con una ley teórica.
- **Model function of a variable** representa el lado derecho de una ecuación
  (`V'` es dV/dt) o una columna de salida al recorrer un intervalo de una
  variable manteniendo las demás en sus valores iniciales. Por ejemplo,
  puedes dibujar el residuo cuyos ceros son los equilibrios.
- **Equilibria** añade marcadores en los equilibrios encontrados en el
  plano de fases.

## Anotaciones { #annotations }

Coloca texto, flechas y marcadores en cualquier parte del gráfico. Se usan
las coordenadas del propio gráfico para que las anotaciones sigan señalando
el mismo punto al cambiar los ejes, como en el menú Text, etc. de XPPAUT.

- En una ventana de gráficos (Time Series, Phase Plane, Bifurcation), pulsa
  **Annotate...** junto a **Export...**, escribe el texto y su tamaño y
  elige el color. Pulsa **Text**, **Arrow** o **Marker** y haz clic en el
  gráfico. Haz un clic para texto y marcadores, o dos para una flecha
  (primero el origen y luego la punta). Esc cancela la acción. El mismo
  menú enumera las anotaciones, cada una con su opción **delete**.
- En la ventana Figure, la sección **Annotations** ofrece el mismo menú
  para el panel seleccionado. Haz clic en la vista previa para colocarlas.

El gráfico conserva las anotaciones al repetir una simulación y las borra
al cargar un modelo nuevo. La ventana de gráficos muestra el texto tal como
lo escribiste. La ventana Figure y sus archivos PDF, SVG, EPS y PNG lo componen
como un rótulo, por lo que `$V_W$` da lugar a un subíndice. La posición del
texto corresponde al extremo izquierdo de su línea de base. Si no indicas
un tamaño, se usa el de los rótulos del panel (12 puntos en una ventana de
gráficos). La punta de la flecha tiene un tamaño fijo y los marcadores miden
6 puntos de ancho. Las anotaciones también aparecen en las exportaciones SVG
y PNG de la ventana de gráficos. **Add to the Figure window** copia las
anotaciones del gráfico al nuevo panel.

Cada panel y cada ventana de gráficos admiten hasta 16 anotaciones.

## Exportación { #export }

**PDF...**, **SVG...** y **EPS...** generan figuras vectoriales. Las líneas
se mantienen nítidas a cualquier escala y el texto se dibuja mediante
contornos. Los archivos no necesitan fuentes y conservan el mismo aspecto
en todos los programas (`\includegraphics` de LaTeX, Word, Inkscape,
Illustrator). **PNG...** genera una imagen con la resolución en **dpi**
que elijas y guarda dicha resolución en el archivo para conservar el tamaño
al insertarla. Una figura de 86 mm a 600 dpi tiene 2031 píxeles de ancho.

## Comandos { #commands }

Cada operación de la ventana tiene un comando para la ventana de comandos
o un script de `xpplab-batch`. Prueba `figure new 86 65 1 2`, `figure run T V`,
`figure xlabel Wind velocity $V_W$ [m/s]`, `figure export figure.pdf` y
`annotate figure text 2.2 0.4 saddle`. Encontrarás todas las variantes
con ejemplos resueltos en [figure](../reference/figure.md) y
[annotate](../reference/annotate.md).
