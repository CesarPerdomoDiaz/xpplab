# Figuras para publicaciones { #figures-for-papers }

Con unas pocas llamadas a `xs.Figure` puedes preparar una figura para un
informe o una revista científica. Define la página en milímetros, distribuye
los paneles, traza curvas de simulaciones y diagramas, añade etiquetas con
expresiones matemáticas y guarda el resultado en PDF, SVG, EPS o PNG. La
[ventana Figure](../manual/figures.md) de la aplicación de escritorio
registra cada cambio como una de estas llamadas. Así puedes reproducir
con un script una figura creada con el ratón. Las figuras se
dibujan con Matplotlib y usan las mismas fuentes que la aplicación
(DejaVu Sans o, con `font="serif"`, STIX).

```python
import math
import xpplab as xs

m = xs.load("lecar.ode")
sol = m.run(total=200)

fig = xs.Figure(86, 65)                 # a journal column, millimetres
p = fig[0]
p.run(sol, "T", "V", label="$V$", color="k")
p.run(sol, "T", "W", label="$W$", line="--")
p.set(xlabel=r"time $t$ [ms]", ylabel="voltage", legend="upper right")
fig.save("lecar.pdf")                   # .pdf, .svg, .eps, or .png
fig.save("lecar.png", dpi=600)
```

## La página y sus paneles { #the-page-and-its-panels }

```python
fig = xs.Figure(178, 70, rows=1, cols=3, font="serif", fontsize=8)
fig[0], fig[1], fig[2]                  # the panels, row by row
fig.grid(2, 2)                          # another grid; panels beyond it go
small = fig.inset(0, (0.55, 0.55, 0.4, 0.4))   # inside panel 0: x, y, w, h
fig.set(width=120, height=80)
```

`width` y `height` se expresan en milímetros. El tamaño del texto y el
grosor de las líneas se mantienen en puntos. `fontsize` fija el tamaño de
las etiquetas. Para los números de las marcas de los ejes y las leyendas se
usa el 85 % de ese tamaño.

## Paneles { #panels }

```python
p.set(title="", xlabel=r"$V_W$ [m/s]", ylabel=r"$\Gamma$ [deg]",
      xlim=(2.1, 2.3), ylim=None,       # None: from the data, plus 5%
      logx=False, logy=True, grid=True,
      xstep=0.05, ystep=None,           # tick spacing; None: chosen
      legend="lower right",             # best, upper right, upper left,
                                        # lower left, outside, none
      equal=False)                      # the same scale on both axes
```

Las etiquetas admiten mathtext, el subconjunto de TeX que utiliza
matplotlib. Usa cadenas literales sin procesar (`r"..."`) para conservar
las barras invertidas.

## Anotaciones { #annotations }

Puedes añadir texto, flechas y marcadores en las coordenadas de los
datos del panel. Se dibujan después de las curvas, igual que con el menú
**Annotate** y el comando `annotate` de la aplicación de escritorio.

```python
p.text(2.2, 0.4, r"saddle $V_W$", size=10, color="#d62728")   # left end of its baseline
p.arrow(2.1, 0.2, 2.2, 0.35)            # from the first point to the second
p.marker(2.2, 0.35, "o")                # o s ^ D x + * .
p.clear_annotations(1)                  # delete the second; no argument: all
fig.text(2.2, 0.4, "label", panel=1)    # the same on fig[1]
```

`size` se expresa en puntos. Si se omite, el texto usa el tamaño de las
etiquetas del panel. `xs.Annotations()` conserva las anotaciones de las
ventanas de gráficos de la aplicación para usarlas en el script de sesión.
`notes["phase"].text(...)` añade una anotación y
`notes["phase"].draw(ax)` las dibuja sobre los ejes del plano de fases
creado por el script. Las ventanas se identifican con `"time"`, `"phase"`,
`"auto"` y `"auto2"`.

## Series { #series }

```python
s = p.line(x, y, label="data", color="#d62728", line="--", width=1.0,
           marker="o", markersize=4, markerfill=False, every=10,
           scale=(1, 180 / math.pi))    # shown as x*1, y*180/pi
s.set(color="k")
p[0].set(label="first")                 # a panel's series by number
p.remove(1)
```

Un NaN en los datos interrumpe el trazo de la línea. Además de `line`,
cada panel admite las mismas opciones que la aplicación de escritorio.

| Llamada | Qué dibuja |
|------|---------------|
| `p.run(sol, x, y)` | Dos columnas de una simulación |
| `p.runs(runs, x, y, event=1)` | Las simulaciones de una [`RunList`](simulation.md#many-initial-values-and-how-each-run-ended), todas o solo las que detuvo un evento de tipo *flag* |
| `p.diagram(d, y, ...)` | Una magnitud a lo largo de un diagrama de bifurcación (véase más abajo) |
| `p.function("1.109724/sqrt(x)", (30, 10000))` | Una fórmula en función de x |
| `p.curve(m, "om'", "gam", (-1.6, 1.6), at={"om": 0})` | El miembro derecho de una ecuación o una columna de salida al recorrer una variable un intervalo |

## Diagramas { #diagrams }

`p.diagram(d, y)` dibuja un valor por cada punto del diagrama `d`.
Este puede ser `m.auto.diagram` o el resultado de una continuación.
Puedes elegir las siguientes magnitudes.

- Una variable. Se representa su máximo en cada órbita (`which="min"` para
  el mínimo) y su valor en cada equilibrio.
- Una magnitud `aux`. Se representa del mismo modo, con `model=m` para
  calcularla ([`Auto.along`](auto.md#auxiliary-quantities-along-a-diagram)).
- `"period"`, `"norm"` o un parámetro.
- `"re1"`, `"im1"`, `"re2"`, etc. Son las componentes de los autovalores
  de los equilibrios, ordenados por parte real de mayor a menor.
- `"mu1_abs"`, `"mu1_re"`, `"mu1_im"`, etc. Dan el módulo y las componentes
  de los multiplicadores de Floquet de las órbitas, ordenados por módulo.

`x=` admite los mismos nombres y usa por defecto el parámetro. Así,
`p.diagram(d, "mu1_im", x="mu1_re")` representa los multiplicadores en el
plano complejo. Puedes elegir qué puntos mostrar con `stable=True/False`,
`periodic=True/False`, `branch=`, `between=(label1, label2)` y
`where=(column, "min" or "max", low, high)`.

```python
inf = float("inf")
taut = ("tens", "min", 0, inf)        # orbits whose tension stays positive
p.diagram(d, "V", stable=True, periodic=False, color="#d62728")
p.diagram(d, "V", stable=False, periodic=False, color="k", line="--")
p.diagram(d, "period", periodic=True, where=taut, model=m)
```

Cada tramo seleccionado empieza en el punto anterior de su rama, de modo
que un tramo estable y otro inestable queden unidos. Si quieres
representarlos de otra manera, la función `xs.figure.diagram_xy` devuelve
las mismas matrices de datos.

## Dibujo { #drawing }

`fig.draw()` devuelve la figura de matplotlib para que puedas hacer otros
cambios antes de guardarla. En un cuaderno de Jupyter, los objetos `Figure`
se muestran automáticamente.
