---
template: simulation.html
---

# Laboratorio de simulación

Elige un modelo, cambia un parámetro o el estado inicial y pulsa **Simular**.
XPPAUT calcula la trayectoria en este dispositivo. Descarga el modelo con
los ajustes de la simulación para repetirla en el escritorio o en Python.

<!-- simulation panel -->

## Compara trayectorias

La primera gráfica muestra la evolución temporal. Elige **Ninguna** en la
segunda serie para ver una sola curva. Si hay dos o más variables de salida,
puedes elegir los ejes del retrato de fases. Los selectores cambian la vista
sin volver a integrar. **Exportar CSV** guarda todas las columnas.

Prueba el [atractor de Lorenz](lorenz.md). Fija el tiempo final en 40 y el
paso en 0.01. Elige **X** en horizontal y **Z** en vertical. Cambia el eje
vertical a **Y** para observar la misma trayectoria desde otra dirección.
En la [práctica de ecología](ecologia.md) puedes comparar tres poblaciones
iniciales muy próximas y ver cuáles evolucionan hacia el mismo equilibrio.

Cada ejecución admite hasta 8000 intervalos de salida y ocho segundos de
cálculo. CVODE elige sus propios pasos internos. Para resolver una oscilación
rápida, reduce el paso de salida y acorta el intervalo. En un modelo local,
`@ tol=1e-6,atol=1e-9` fija las tolerancias relativa y absoluta. La opción
`cvodeold=1` reproduce la asignación histórica invertida. Comprueba los
valores efectivos en el mensaje de la simulación.

## Mide un periodo

En el oscilador armónico, con $X(0)=1$ e $Y(0)=0$, la solución es
$X(t)=\cos(\omega t)$. El tiempo entre dos máximos es $2\pi/\omega$.
Duplica `omega`, estima el periodo en el CSV y comprueba la predicción.
Repite con CVODE. Descarga el modelo junto a este programa para repetir
el cálculo en Python.

```python
import xpplab as xs

with xs.load("harmonic.ode") as modelo:
    modelo.run().to_csv("harmonic-python.csv")
```

## Itera un mapa

En el mapa de Hénon, dos iteraciones desde $(0,0)$ dan $(1,0)$ y
$(-0.4,0.3)$. Prueba con 1000 iteraciones. El CSV incluye el estado
inicial en `T=0` y una fila por iteración. Para mapas de una variable,
practica con el [diagrama de telaraña](mapas.md).

## Abre tu propio modelo

Selecciona **Archivo .ode local o código**, abre un archivo UTF-8 o pega
el código y pulsa **Inspeccionar modelo**. Comprueba las condiciones
iniciales y los parámetros. Ajusta el tiempo de integración y el método o
el número de iteraciones y pulsa **Simular**.

Para repetir una simulación descargada, abre el archivo y pulsa **Aplicar
ajustes del archivo**. Se copian las opciones `total`, `dt` y `meth` en los
controles. En mapas, `total` indica el número de iteraciones y `dt` debe
valer uno. Los ajustes ausentes conservan su valor actual. Revisa los
controles antes de simular. Si una opción está repetida, se excede un
límite o aparece una directiva no admitida, los ajustes no cambian.
Prueba a guardar el oscilador armónico con un paso de 0.02 y un tiempo
final de 10. Ábrelo como modelo local y compara las 501 filas del CSV.

Prueba el [oscilador amortiguado](../../gallery/models/oscillator.ode){ download="oscillator.ode" }
con **Aplicar ajustes del archivo**. La simulación llega a 50 con un paso
de 0,01 y guarda 5001 muestras. Las opciones de escritorio `xp`, `yp`,
`xlo`, `xhi`, `ylo` e `yhi` solo definen la vista. El mensaje indica
cuáles se omiten en la simulación y el archivo descargado. Elige los
ejes en las gráficas. Para [Wilson y Cowan](neurociencia.md), usa el
[archivo para el navegador](../files/wilson-cowan-browser.ode){ download="wilson-cowan-browser.ode" }
para respetar el límite de pasos.

Usa ecuaciones diferenciales explícitas o mapas discretos, declaraciones
numéricas `par` e `init`, cantidades fijas y salidas `aux`. Termina con
`done`. En mapas, escribe cada actualización como `x(t+1)=...`. Todas
usan el estado anterior. El archivo exportado indica `meth=discrete` y
`dt=1`. No se admiten archivos auxiliares, inclusiones, tablas, matrices
ni eventos. El límite es de 16 KiB, 160 líneas, 480 caracteres por línea,
ocho estados, 32 parámetros y 16 columnas de salida además del tiempo.
Si falla el cálculo, consulta el mensaje en español y despliega el
diagnóstico original de XPPAUT para ver los detalles del motor.

Para seguir equilibrios u órbitas periódicas al variar un parámetro,
abre el [laboratorio de bifurcaciones](bifurcaciones.md).
