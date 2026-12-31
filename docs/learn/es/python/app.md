# Controlar la aplicación de escritorio { #driving-the-desktop-app }

Desde un cuaderno, un script o un agente de programación puedes controlar
la ventana de XPP Lab abierta en el mismo ordenador. La aplicación ejecuta
cada solicitud como si la hubieras escrito en su ventana de comandos.
Los gráficos, el panel **Workspace** y el script de Python de la sesión
se actualizan con cada acción, de modo que ves en directo lo que hace el
código.

```python
import xpplab as xs

app = xs.app.connect()          # the XPP Lab window on this computer
app.parameters                  # {'iapp': 0.05, 'phi': 0.333, ...}
app.set(iapp=0.2)               # the sliders move; in Live mode it reruns
sol = app.run(total=200)        # a Trajectory, every number exact
app.command("nullclines")       # anything the command window takes
app.command("auto steady iapp")
app.close()
```

| Método | Función |
|---|---|
| `app.command(text)` | Ejecuta un comando (`run`, `set iapp=0.2`, `range iapp 0 0.3 20 V`, `auto from 2 periodic`, `export d.csv auto`, etc.). Devuelve lo que mostró la ventana de comandos. Si el comando falla, lanza `xs.app.AppError`, cuyo atributo `log` contiene el texto de la ventana. `app.last_python` guarda el código Python que generó la aplicación para ese comando. |
| `app.set(**values)`, `app.get(name)` | Permiten modificar y consultar parámetros, valores iniciales y opciones del modelo abierto. |
| `app.run(**values)` | Asigna los valores, ejecuta la simulación en la aplicación y devuelve el resultado. |
| `app.last_run()` | Devuelve la simulación que muestra la aplicación. |
| `app.parameters`, `app.initial_conditions` | Contienen los valores actuales en forma de diccionarios. |
| `app.open(path)` | Abre un archivo de modelo en la aplicación. |

El resultado coincide bit a bit con el que da `xs.load(...).run()` para
los mismos valores, ya que la aplicación y el paquete comparten el motor
de XPPAUT.

## En la consola de la aplicación { #in-the-apps-own-console }

La ventana de comandos también admite Python. Haz clic en el indicador
`>>` para usarlo. Python se ejecuta en su propio proceso con `app` ya
conectado y `m = app.model()`. Este objeto `Model` tiene los atributos
`parameters` e `initial_conditions` y métodos `set()`, `get()` y `run()`
que actúan en la aplicación. Así puedes ejecutar sin cambios las líneas
que genera la aplicación para cada acción. `app.model()` funciona igual
desde un cuaderno. Los demás métodos de `Model` hacen los cálculos con
una copia privada del modelo que tiene los valores actuales de la
aplicación. `m.local()` devuelve esa copia. Si el ordenador aún no tiene
Python, la aplicación ofrece descargar su propia versión con NumPy y
Matplotlib ([python](../reference/python.md)).

## Cómo se establece la conexión { #how-it-connects }

Al iniciarse, la aplicación solo acepta conexiones desde el propio
ordenador (127.0.0.1, en un puerto que elige el sistema). Guarda el puerto
y un código de acceso aleatorio en `~/.xpplab/channel.json`, un archivo que
solo tú puedes leer. `connect()` lee el archivo. La aplicación rechaza a los
clientes que no presenten el código. El comando `serve off` cierra el canal
y `serve on` vuelve a abrirlo. `xpplab --no-serve` inicia la aplicación sin
abrir el canal. Si la aplicación no está en marcha, `connect()` lanza
`AppError` con un mensaje que lo indica.

Cada solicitud ocupa una línea de JSON con el código de acceso, una
operación (`hello`, `command`, `get`, `values`, `run`) y el texto
correspondiente. Cada respuesta también ocupa una línea de JSON. La
aplicación atiende una solicitud por cliente y por fotograma, por lo
que sigue actualizando la pantalla mientras se ejecuta el script.
