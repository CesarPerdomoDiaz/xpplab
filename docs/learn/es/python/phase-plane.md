# Plano de fases { #phase-plane }

![m.phase_plane() y m.sweep() aplicados al modelo de FitzHugh-Nagumo](../../../images/python-phase-plane.png)

## Una sola llamada { #one-call }

```python
ax = m.phase_plane("v", "w", xlim=(-2.5, 2.5), ylim=(-1, 2.5))
```

Este código dibuja la trayectoria, las dos nulclinas, el campo de
direcciones y el equilibrio más cercano. El marcador del equilibrio es
sólido si es estable y hueco en caso contrario. Puedes desactivar cada
elemento por separado con `nullclines=False`, `field=False`,
`trajectory=False` o `equilibrium=False`. Pasa `ax=` para dibujar sobre
tus propios ejes.

## Los elementos por separado { #the-pieces }

```python
xn, yn = m.nullclines("v", "w", (-2.5, 2.5), (-1, 2.5), grid=150)
```

La llamada devuelve dos matrices de segmentos de recta, cada una de
dimensiones (n, 4), con las coordenadas `x1, y1, x2, y2`. Los segmentos
proceden del algoritmo de trazado de curvas de nivel de XPPAUT. Para
dibujarlos usa `LineCollection(xn.reshape(-1, 2, 2))` de matplotlib.

```python
X, Y, U, V = m.vector_field("v", "w", (-2.5, 2.5), (-1, 2.5), n=20)
plt.quiver(X, Y, U, V)
```

```python
f = m.rhs({"v": 0.5, "w": 0.2})     # dv/dt and dw/dt at a point
```

Si el modelo tiene más de dos variables, las que no aparecen en los ejes
conservan sus valores iniciales.

### Nulclinas al variar un parámetro { #nullclines-as-a-parameter-changes }

```python
values = np.linspace(0, 0.4, 6)
frozen = m.nullcline_sweep("iapp", values, "V", "W", (-0.6, 1.2), (-0.25, 1.2))
m.phase_plane("V", "W", xlim=(-0.6, 1.2), ylim=(-0.25, 1.2), frozen=frozen)
xs.Table.from_nullclines(frozen, first=1).to_csv("nc.csv")
```

`nullcline_sweep` corresponde a *Nullcline > Freeze > Range* en XPPAUT.
Devuelve un par `(x_nullcline, y_nullcline)` por cada valor y al final
restablece el parámetro. `phase_plane(frozen=...)` dibuja esos pares en
tonos tenues detrás de las nulclinas actuales. `Table.from_nullclines`
enumera los segmentos, uno por fila (conjunto, nulclina 1 o 2, x1,
y1, x2, y2), igual que el comando `export nc.csv nullclines` de la
aplicación de escritorio.

## Equilibrios { #equilibria }

```python
eq = m.equilibrium()                     # start from the initial values
eq = m.equilibrium({"v": 1.0, "w": 0.5}) # or from a guess
eq.values           # {'V': ..., 'W': ...}
eq.eigenvalues      # complex NumPy array
eq.stable, eq.kind  # False, 'unstable focus'
m.equilibrium(set_initial=True)          # also make it the initial value
```

En `kind` encontrarás una de estas clasificaciones en inglés. *Stable node*
es un nodo estable y *unstable node*, un nodo inestable. *Stable focus* y
*unstable focus* indican un foco estable e inestable, respectivamente.
*Saddle* corresponde a un punto de silla y *saddle-focus* a una silla-foco.
Para los mapas, el resultado es *stable* (estable) o *unstable* (inestable).

### Buscar todos los equilibrios y seguirlos al variar un parámetro { #every-equilibrium-and-equilibria-over-a-parameter }

```python
eqs = m.find_equilibria(guesses=200, box={"V": (-0.6, 0.6), "W": (-0.1, 0.8)})
eqs                 # <3 equilibria: unstable focus, saddle, stable node>
eqs.to_csv("eqs.csv")

t = m.equilibrium_sweep("iapp", np.linspace(0, 0.3, 31))
t.columns           # ['iapp', 'V', 'W', 'unstable', 'stable']
```

`find_equilibria` corresponde a *Sing pts > Monte Carlo* en XPPAUT.
Aplica el método de Newton a partir de puntos aleatorios de una región
rectangular y conserva cada equilibrio distinto. Para las variables que
no se incluyan en `box` se usa el intervalo de -10 a 10 predeterminado
en XPPAUT. La secuencia de números aleatorios de XPPAUT se repite, así
que la misma llamada encuentra la misma lista.

`equilibrium_sweep` corresponde a *Sing pts > Range*. Para cada valor del
parámetro, la búsqueda parte del equilibrio hallado en el valor anterior.
La tabla indica cuántos autovalores son inestables y cuántos son
estables. Si no se encuentra un equilibrio, la fila contiene NaN. Al
terminar se restablece el parámetro.

### Disparo en la dirección de los autovectores { #shooting-along-eigenvectors }

```python
runs = m.shoot({"V": -0.3, "W": 0.0}, eps=1e-5, total=50)
runs.equilibrium        # the equilibrium found from the guess
runs.directions         # [(eigenvalue, +1), (eigenvalue, -1), ...]
```

`shoot` localiza el equilibrio, linealiza el sistema en ese punto e
integra desde `x_e ± eps v` a lo largo de cada autovector real `v`.
Para los autovalores positivos integra hacia delante en el tiempo
(`directions="unstable"`, la opción predeterminada). Para los negativos
integra hacia atrás (`"stable"`). Con `"all"` sigue ambos sentidos.
Las trayectorias trazan el comienzo de las variedades invariantes.
`manifolds()` sigue el criterio de XPPAUT y solo las dibuja para puntos
de silla. En este caso también se siguen las dos direcciones inestables de un nodo.
`m.eigenvector(A, lam)` obtiene un autovector con la rutina de XPPAUT.
