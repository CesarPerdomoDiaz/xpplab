# Si ya usas MATLAB { #coming-from-matlab }

XPP Lab tiene un aspecto familiar para quien usa MATLAB. Hay una ventana
de gráficos, un espacio de trabajo con valores identificados por su nombre
y una ventana de comandos. El motor en C de XPPAUT 8.0 realiza los cálculos
numéricos y el paquete de Python `xpplab` devuelve los resultados en matrices
de NumPy. Esta página muestra las equivalencias de las operaciones de
MATLAB (`ode45`, `fsolve`, `eig`, `ss` y `ctrb`) y resuelve en ambos
entornos el ejemplo del oscilador de van der Pol.

## Diferencias principales { #the-main-differences }

- En lugar de una referencia a una función, el modelo se define en un
  archivo de ecuaciones (`.ode`). Incluye el lado derecho de las ecuaciones,
  los parámetros y los valores iniciales. Después puedes modificarlos por
  su nombre.
- Las columnas de resultados tienen nombre. Así, `sol["x"]` ocupa el
  lugar de `y(:,1)`. Los nombres no distinguen entre mayúsculas y minúsculas.
- Python cuenta desde 0 y selecciona los primeros cinco elementos con
  `a[:5]`, el equivalente de `a(1:5)`.
- El integrador predeterminado es un Runge-Kutta de paso fijo.
  Para usar el par adaptativo de Dormand-Prince de `ode45`, elige `5dp`.
- El motor calcula directamente los diagramas de bifurcación con AUTO.
  Consulta [Análisis de bifurcaciones con AUTO](auto.md).

## Equivalencias entre MATLAB y XPP Lab { #matlab-and-xpp-lab-side-by-side }

| MATLAB | XPP Lab (Python) | Observaciones |
|---|---|---|
| `ode45(f, [0 T], y0)` | `m.set(meth="5dp")`, después `m.run(total=T)` | Devuelve una tabla con una columna `T` y una por variable. Los puntos están separados por `dt`. Los pasos adaptativos internos no se muestran. |
| `odeset('RelTol', r, 'AbsTol', a)` | `m.set(tol=r, atol=a)` | Se usa en los métodos adaptativos. |
| `ode15s`, `ode23s` | `m.set(meth="stiff")` o `meth="cvode"` | Consulta los quince métodos en [Métodos numéricos](numerics.md). |
| `y0`, parámetros en una estructura | `m.initial_conditions["x"]`, `m.parameters["mu"]` | Diccionarios con los nombres como claves. Una asignación modifica el modelo. |
| `plot(t, y)` | `sol.plot("x")` | Usa Matplotlib. `sol.to_numpy()` devuelve la matriz. |
| `fsolve(@(y) f(0,y), y0)` | `m.equilibrium(guess={"x": 0.1, "y": 0.1})` | Método de Newton aplicado al lado derecho de las ecuaciones del modelo. Devuelve un objeto `Equilibrium` cuyo atributo `values` contiene el punto. |
| `eig(A)` | `eq.eigenvalues` o `lin.eigenvalues` | Autovalores de la matriz jacobiana en el equilibrio. `eq.kind` indica el tipo, por ejemplo «unstable focus» (foco inestable). |
| `linearize`, `jacobian` | `m.linearize(inputs=["u"])` | Cálculo numérico de A y B. B tiene una columna por cada parámetro indicado en `inputs`. |
| `ss(A, B, C, D)` | `lin.A`, `lin.B` | Matrices de NumPy. No se generan C, D ni un objeto de espacio de estados. Si lo necesitas, pasa las matrices a una biblioteca de control. |
| `ctrb(A, B)` | `lin.controllability` | Matriz [B, AB, ...]. |
| `rank(ctrb(A, B))` | `lin.rank`, `lin.controllable` | El rango se calcula a partir de los valores singulares. |
| `K = place(A, B, p)` | `K = lin.place_poles(p)` | `lin.closed_loop(K)` escribe el sistema no lineal en lazo cerrado como modelo y lo carga. |
| `lqr(A, B, Q, R)`, `dlqr` | `lin.lqr(Q, R)` | `.K`, `.P` (solución de Riccati) y `.poles`. Para un mapa (`meth=discrete`) equivale a `dlqr`. |
| `rlocus` | `lin.root_locus(K, gain=(0, 2))` | Varía la ganancia. Para variar un parámetro usa `m.root_locus("mu", (0, 1))`. `.crossings()` indica dónde cambia la estabilidad de una rama y `.plot()` dibuja el lugar de las raíces. |
| Herramientas adicionales de bifurcación (MatCont, COCO) | `m.auto.equilibria("mu")` y `m.auto.continue_from(...)` | AUTO-07p, como en XPPAUT. Devuelve un objeto `Diagram` con los puntos especiales, por ejemplo `d.special("HB")`. |

El paquete no ofrece equivalentes para algunas funciones que no figuran
en la tabla, como las funciones de eventos, los integradores de sistemas
DAE como `ode15i` o la función `pdepe`. Para las ecuaciones con retardo,
el ruido y las ecuaciones en diferencias, consulta el
[formato de los archivos `.ode`](odefile.md).

## Ejemplo con el oscilador de van der Pol { #example-the-van-der-pol-oscillator }

Las ecuaciones del oscilador son

    x' = y
    y' = mu (1 - x^2) y - x + u

con `mu = 1`. La fuerza `u` vale cero y se incluye para poder usarla como
entrada del sistema lineal. Guarda el modelo siguiente como `vdp.ode` o
ábrelo con File > Open...

```ode
# van der Pol oscillator; u is a force that can be used as an input
p mu=1,u=0
x'=y
y'=mu*(1-x^2)*y-x+u
x(0)=2
y(0)=0
@ total=20,xlo=-3,xhi=3,ylo=-3,yhi=3
d
```

En MATLAB escribirías lo siguiente.

```matlab
mu = 1;
f = @(t,y) [y(2); mu*(1-y(1)^2)*y(2) - y(1)];
opts = odeset('RelTol', 1e-8, 'AbsTol', 1e-8);
[t, y] = ode45(f, [0 20], [2; 0], opts);
plot(t, y(:,1))

y0 = fsolve(@(y) f(0, y), [0.1; 0.1]);   % the equilibrium
A = [0 1; -1 mu];  B = [0; 1];           % linearised by hand
eig(A)                                   % 0.5 +/- 0.866i
rank(ctrb(A, B))                         % 2
```

En XPP Lab se hace así.

```python
import xpplab as xs

m = xs.load("vdp.ode")
m.set(meth="5dp", tol=1e-8, atol=1e-8)
sol = m.run(total=20)
sol["x"][-1]                  # about 2.008: x at t = 20
sol.plot("x")

eq = m.equilibrium(guess={"x": 0.1, "y": 0.1})
eq.values                     # {'X': 0.0, 'Y': 0.0}
eq.kind                       # 'unstable focus'
eq.eigenvalues                # 0.5 +/- 0.866i

lin = m.linearize(inputs=["u"])
lin.A                         # [[0, 1], [-1, 1]]
lin.B                         # [[0], [1]]
lin.rank, lin.controllable    # (2, True)
```

`m.linearize` calcula A y B a partir del modelo y te ahorra derivar a mano
la matriz jacobiana. Los autovalores coinciden con los de `eq` porque
ambos cálculos linealizan en el equilibrio.

Para explorar las bifurcaciones, haz que `mu` pase por cero y sigue el
estado estacionario.

```python
m.set(mu=-0.5)
d = m.auto.equilibria("mu", parmin=-1, parmax=1)
hb = d.first("HB")            # a Hopf point
hb.value                      # 0 (to 1e-7): the oscillation appears at mu = 0
```

## El mismo análisis en la aplicación { #the-same-in-the-app }

Cada operación anterior tiene un botón o una orden en la aplicación.
Cada acción muestra en la ventana de comandos la línea de Python
correspondiente, precedida de `>>>`. Abre primero el modelo y escribe
estas órdenes.

```commands
set total=30 meth=5dp
run
eq
linearize at eq inputs u
set mu=-0.5
auto set parmin=-1 parmax=1
auto steady mu
```

La ventana de comandos responde con las líneas siguientes.
`xpplab-batch vdp.ode --echo -c ...` imprime lo mismo. Como el archivo
indica `total=20`, solo se escriben los valores que han cambiado.

```text
>>> m.set(meth="5dp")
>>> m.set(total=30.0, dt=0.05, nout=1.0)
>>> sol = m.run()
>>> eq = m.equilibrium()
>>> print(eq.kind, eq.evidence)
>>> lin = m.linearize(inputs=["u"])
>>> m.parameters["mu"] = -0.5
>>> m.auto.set(parmin=-1.0, parmax=1.0)
>>> m.auto.equilibria("mu")
```

Las llamadas son las mismas que en el script anterior, con los valores
predeterminados de la aplicación indicados de manera explícita. Si pegas
estas líneas en un script, obtendrás los mismos números. File > Save session
as Python script guarda toda la sesión en ese formato.

## Para continuar { #where-to-go-next }

- [Tu primer modelo paso a paso](tutorial.md), si aún no has creado
  un archivo de modelo.
- [Análisis de bifurcaciones con AUTO](auto.md), para los diagramas.
- [Si ya usas XPPAUT](xppaut.md), para identificar las opciones por
  sus nombres en XPPAUT.
