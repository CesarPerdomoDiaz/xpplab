# Primeros pasos con Python { #python-quick-start }

## Instalación { #install }

```
pip install xpplab            # the engine (NumPy is the only dependency)
pip install "xpplab[all]"     # plus matplotlib and pandas
```

El paquete wheel incluye el motor de XPPAUT ya compilado. No necesitas
compilador ni servidor X11. Para ejecutar también los ejemplos con gráficos
y tablas de pandas, elige la segunda opción.

## Empieza desde la aplicación de escritorio { #start-from-the-desktop-app }

En la ventana de comandos, la aplicación de escritorio escribe el código
de xpplab que corresponde a cada acción. Con **File > Save session as
Python script** conviertes la sesión en un script que reproduce exactamente
cada valor numérico. Explora con el ratón y luego continúa en Python con
el script que guardaste.

## Carga un modelo y simúlalo { #load-a-model-and-run-it }

Puedes usar un archivo `.ode` de XPPAUT o escribir el modelo directamente
en el código.

```python
import xpplab as xs

m = xs.Model.from_text("""
v' = v - v^3/3 - w + I
w' = eps*(v + a - b*w)
par I=0.5, a=0.7, b=0.8, eps=0.08
init v=-1, w=1
@ total=100, dt=0.05
done
""")

sol = m.run()               # integrate with the file's settings
sol.t                       # times (NumPy array)
sol["V"]                    # a variable (names ignore case)
sol.to_pandas()             # a DataFrame indexed by time
sol.plot("V", "W")          # a quick matplotlib plot
```

## Modifica el modelo { #change-things }

Puedes consultar los parámetros y los valores iniciales como en un
diccionario. Usa `m.set` para modificar varias opciones a la vez. La última
línea del ejemplo solo se aplica a archivos que declaren un conjunto llamado
`fast`. Omítela si estás usando el modelo que acabas de escribir.

```python
m.parameters["I"] = 0.2
m.initial_conditions["v"] = 0.5
m.set(total=300, meth="stiff")    # anything an ODE-file @ line can set
m.run(I=0.4)                      # set, then run
m.apply_set("fast")               # a named 'set' from the file
```

## Explora el modelo { #explore }

```python
eq = m.equilibrium()       # Newton's method from the initial values
eq.kind, eq.eigenvalues    # 'unstable focus', array([...])

m.phase_plane("v", "w")    # trajectory, nullclines, flow, equilibrium
```

## Bifurcaciones { #bifurcations }

```python
m.parameters["I"] = 0
d = m.auto.equilibria("I", parmax=2)   # follow the rest state in I
d.special()                            # [<HB #2: ... I=0.331>, <HB #3: ...>]
orbits = m.auto.continue_from(d.first("HB"), "periodic")
m.auto.diagram.plot("V")
```

## Cómo se muestran los resultados en un cuaderno { #notebook-display }

En Jupyter, los objetos `Model`, las simulaciones (`Trajectory`), los
equilibrios y los diagramas de AUTO aparecen como tablas HTML. Verás
las variables con sus valores iniciales, los parámetros y los puntos
especiales de cada diagrama. Para cada equilibrio se indica si es estable,
inestable o si la estabilidad queda sin determinar. De las tablas largas
solo se muestran las primeras 20 filas. En la terminal se mantiene la
representación habitual de `repr`.

## Cuadernos { #notebooks }

En la carpeta `notebooks/` del repositorio hay prácticas guiadas de
simulación, análisis de bifurcaciones, diseño de sistemas de control,
[sincronización de fase](../fase.md), iteración de mapas y
refinamiento del paso. El cuaderno 07 explora qué ocurre al
[volver a un valor del parámetro](simulation.md#revisit-a-parameter)
e incluye una introducción en español. Para los cuadernos 06 y 07 usa
versiones de desarrollo del paquete y del motor que correspondan entre sí.
Abre los cuadernos con los siguientes comandos.

```
pip install "xpplab[all]" jupyterlab
jupyter lab notebooks/
```

Los tres primeros cargan los modelos mediante `xs.example("lecar.ode")`.
Esta función devuelve la ruta de un modelo incluido en el paquete. Busca
primero en `$XPPLAB_EXAMPLES`, luego en la copia del paquete y por último
en el árbol de código fuente. Por eso basta con instalar el paquete con
`pip install xpplab` para usar `xs.load(xs.example("lecar.ode"))`. Si el
nombre no coincide con ningún archivo, la función lanza `FileNotFoundError`
con una lista de nombres parecidos.

## Varios modelos a la vez { #several-models-at-once }

Cada `Model` tiene su propia copia del motor, por lo que los modelos son
independientes entre sí.

```python
a = xs.load(xs.example("lecar.ode"))
b = xs.load(xs.example("lecar.ode"))
a.parameters["iapp"] = 0.3     # b is unaffected
```

Usa `with xs.load(...) as m:` o `m.close()` para liberar la memoria del
modelo en cuanto termines de utilizarlo.
