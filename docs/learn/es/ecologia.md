# Ecología. Poblaciones que crecen, colapsan y oscilan

¿Por qué se recupera una población tras una perturbación y otra desaparece?
En el plano de fases, cada punto indica el tamaño de las poblaciones. Las
tasas de crecimiento, las capturas y la capacidad de carga son parámetros.
Al variarlos podemos averiguar cuándo coexisten las especies, cuándo oscilan
y cuándo un cambio pequeño provoca un colapso.

Seguiremos los capítulos 1 y 3 de *Mathematical Biology I* de Murray **[MB]**
y los capítulos 2, 3 y 6 de *Nonlinear Dynamics and Chaos* de Strogatz **[S]**.
La [teoría de los sistemas mecánicos](mecanica.md#teoria-de-los-sistemas-mecanicos)
explica los equilibrios, la estabilidad, las bifurcaciones y las integrales primeras
según *Mecánica analítica* de Sanz Recio y Sánchez Arriaga **[MA]**.
Al final encontrarás las [referencias](#referencias).

Estudiaremos cuatro casos.

1. En una **pesquería**, una bifurcación silla-nodo separa la explotación sostenible del colapso.
2. En **Lotka–Volterra**, una cantidad conservada produce un centro y limita la utilidad del modelo.
3. En **Rosenzweig–MacArthur**, una bifurcación de Hopf explica la paradoja del enriquecimiento.
4. En un sistema con **dos especies competidoras**, las condiciones iniciales pueden decidir qué especie sobrevive.

Guarda cada modelo con el nombre que figura en la primera línea, en la misma
carpeta desde la que ejecutarás Python. Ejecuta los fragmentos de código
en orden dentro de una misma sesión. Cada cuaderno incluye el modelo
y las instrucciones en español. Las figuras y la salida del código conservan
sus etiquetas en inglés.

## Cómo se modelan las poblaciones

**Crecimiento y recursos.** Una población $x$ cambia según $\dot{x}=x\,g(x)$,
donde $g$ es la tasa de crecimiento por individuo. Si $g=r$ es constante,
el crecimiento es exponencial. En la **ecuación logística** $\dot{x}=rx(1-x/K)$
la tasa por individuo se anula en la capacidad de carga $K$, la población
máxima que puede sostener el medio [MB, cap. 1 y S, cap. 2].
En esta ecuación unidimensional la población se aproxima a un equilibrio
de forma monótona y no puede oscilar.

**Dos especies.** La depredación reduce la población de presas y alimenta
a los depredadores. La competencia perjudica a ambas especies [MB, cap. 3].
En un equilibrio de *coexistencia*, las dos poblaciones son positivas.
En uno de *exclusión* o *extinción*, al menos una vale cero. Si el equilibrio
es inestable en la dirección de la especie ausente, unos pocos individuos
de esa especie pueden invadir el medio.

**Respuesta funcional.** La cantidad que come un depredador por unidad
de tiempo depende de la densidad de presas $x$. El modelo lineal más
sencillo da $ax$. Si procesar una presa requiere un tiempo $h$, la respuesta
se satura, como en $ax/(1+ahx)$. Rosenzweig y MacArthur (1963) mostraron
que la forma de la isoclina de crecimiento nulo de la presa determina la
estabilidad de la coexistencia. En el tercer ejemplo veremos su criterio gráfico.

**Cantidades conservadas y estabilidad estructural.** Una integral primera
restringe las órbitas a sus curvas de nivel. Un mínimo estricto en un
equilibrio implica estabilidad por el teorema de Lagrange [MA §8.2.3].
En Lotka–Volterra las órbitas son cerradas y el equilibrio no atrae a las
trayectorias vecinas. Como en el péndulo sin rozamiento, la amplitud depende
del estado inicial. Una modificación arbitrariamente pequeña de las ecuaciones
puede convertir el centro en un foco estable o inestable. El retrato de fases
cambia cualitativamente y el modelo es *estructuralmente inestable*
[MA §8.1.3, p. 194 y §9.1, p. 222].

**Umbrales y ciclos.** En una bifurcación silla-nodo se encuentran un
equilibrio estable y otro inestable y ambos desaparecen. Un pequeño cambio
del parámetro puede llevar la población a un estado lejano. A veces volver
al valor anterior no basta para recuperarla. Es la *histéresis*
[MA §9.1.1 y S, cap. 3]. En una bifurcación de Hopf aparecen o desaparecen
órbitas periódicas [MA §9.1.1]. En ambos casos un parámetro que cambia
lentamente alcanza un valor crítico.

## Ejemplo 1. Una población sometida a capturas

<!-- worked comparison: fish -->

[Descarga el modelo fish.ode](../worked/fish/fish.ode){ download="fish.ode" } ·
[Cuaderno de la pesquería](cuadernos/fish.ipynb){ download="fish.ipynb" }

Una población crece de forma logística con capacidad de carga 1.
Cada unidad de tiempo se extrae una cantidad fija $h$, como en una
pesquería con cuota.

$$
\dot{x} = x (1 - x) - h
$$

```ode
# fish.ode
x' = x*(1-x) - h
par h=0.2
init x=0.5
@ total=60, dt=0.05, xlo=0, xhi=60, ylo=-0.5, yhi=1.1
done
```

Los equilibrios satisfacen $x^2-x+h=0$, por lo que
$x^*=(1\pm\sqrt{1-4h})/2$. Hay dos si $h<1/4$, uno si $h=1/4$ y ninguno
por encima de ese valor. Para $h=0.2$ el equilibrio estable es 0.7236 y
el inestable es 0.2764. Por debajo de ese **umbral**, las capturas superan
al crecimiento y la población colapsa. En $h=1/4$ las dos ramas se unen
y desaparecen. La expresión $\dot{x}=(1/4-h)-(x-1/2)^2$ es la forma normal
de la bifurcación silla-nodo [MA §9.1.1, p. 224]. La cuota máxima sostenible
es $1/4$ de la capacidad de carga por unidad de tiempo. En ese límite, un
aumento de la cuota o una pequeña caída de la población puede provocar
el colapso. En el ejercicio 3 compararás la cuota fija con un esfuerzo de
pesca fijo [MB, cap. 1].

```python
import numpy as np
import xpplab as xs

fish = xs.load("fish.ode")
high = fish.equilibrium({"x": 0.9})
low = fish.equilibrium({"x": 0.1})
high.kind, high["x"]                   # 'stable node', 0.7236
low.kind, low["x"]                     # 'unstable node', 0.2764

ok = fish.run(x=0.5)                   # settles at 0.7236
gone = fish.run(x=0.1)                 # below the threshold: goes through zero
ok["x"][-1], gone["x"].min() < 0
```

Con AUTO, sigue el equilibrio estable al aumentar las capturas.

```python
fish.initial_conditions["x"] = 1.0
fish.parameters["h"] = 0.0
d = fish.auto.equilibria("h", parmax=0.4)
d.special("LP")                        # [<LP #2: ... h=0.25 ...>]
d.special("LP")[0].value               # 0.25
```

El diagrama se pliega en un punto límite (LP) en $h=0.25$. La rama estable
de mayor población se une a la rama inestable que marca el umbral.
Al aumentar $h$ la población desciende suavemente hasta 0.5. Más allá
del pliegue desaparece el equilibrio.

!!! note "Ejercicios"
    1. Para $h=0.3$, parte de $x=1$. ¿Cuándo cruza la población el cero? ¿Qué significa para el modelo?
    2. Al detectar el colapso se reduce la cuota a $h=0.2$. Queda una población de 0.2, por debajo de 0.2764. ¿Se recupera? ¿Qué valor de $h$ permitiría recuperarla desde $x=0.2$?
    3. Sustituye la cuota por una captura proporcional a la población, `h*x`. Calcula los equilibrios y el rendimiento sostenible. ¿Sigue existiendo el pliegue?

??? success "Soluciones"
    1. Para $h>1/4$ la población decrece en todo punto. Desde 1 cruza el cero en $t=10.3$. Los valores negativos posteriores carecen de sentido biológico. En el modelo la población se ha extinguido.
    2. Con $h=0.2$ continúa el colapso. Para que la población crezca, el equilibrio inestable debe cumplir $(1-\sqrt{1-4h})/2<0.2$, es decir, $h<0.16$. Con $h=0.16$ permanece en el equilibrio inestable 0.2. Con $h=0.15$ crece hasta 0.8162. La recuperación exige reducir la cuota muy por debajo de la que provocó el colapso.
    3. En $\dot{x}=x(1-x-h)$ los equilibrios $x=0$ y $x=1-h$ intercambian su estabilidad en una bifurcación transcrítica en $h=1$. Es la ecuación logística $\dot{x}=x(a-x)$ con $a=1-h$ [MA §9.1.1, ejemplo 3, p. 225]. El rendimiento $hx^*=h(1-h)$ alcanza su máximo de $1/4$ con $h=1/2$. La población está a la mitad de la capacidad de carga, lejos del umbral de extinción.

### Dos umbrales en una plaga forestal

Abre **Spruce budworm outbreaks** en la ventana **Models** de la aplicación
de escritorio o descarga [budworm.ode](../../gallery/models/budworm.ode){ download="budworm.ode" }.
Fija $k=10$ y $r=0.5$. Simula primero con $u(0)=1.99$ y luego con
$u(0)=2.01$. ¿Por qué dos densidades iniciales tan próximas dan lugar
a poblaciones finales tan distintas?

El modelo combina el crecimiento logístico con una tasa de depredación
que se satura. Para $u>0$, divide el segundo miembro por $u$ y obtendrás
$g(u)=r(1-u/k)-u/(1+u^2)$. Con estos parámetros, la ecuación de equilibrio
se factoriza como $(u-2)(u^2-8u+5)=0$. La raíz intermedia $2$ es inestable.
Los dos atractores son $4-\sqrt{11}$ y $4+\sqrt{11}$.

[Compara las tres condiciones iniciales en el laboratorio](laboratorio.md?lesson=budworm).
La gráfica temporal superpone dos soluciones independientes del modelo
original. **UA** parte de 1.99 y **UB** de 2.01. Elige **UC** como segunda
serie temporal para ver la tercera solución, que empieza exactamente en 2.
Se mantiene allí aunque una pequeña perturbación crezca. Prueba con 1.999
y 2.001 y pulsa **Simular**. ¿Cuánto tiempo permanecen cerca de 2?
**Exportar CSV** guarda las tres series. La segunda gráfica compara dos
soluciones en los mismos instantes. Cada población sigue una ecuación escalar.

Para observar la histéresis, parte de $u=0.7$ y sigue el equilibrio con
AUTO en el sentido de las $r$ crecientes. Usa un paso inicial positivo
de 0.01, un paso máximo de 0.04, límites de 0.3 y 0.65 para $r$ y 400 pasos.
Localiza las dos etiquetas **LP**. La rama de baja densidad termina cerca
de $r=0.559525$. Una vez establecida la plaga, bajar $r$ de nuevo a 0.5
no basta para eliminarla. El umbral de retorno está cerca de $r=0.383971$.

Comprueba las coordenadas de ambos pliegues resolviendo $g=g'=0$.
La curva resultante es $k=2u^3/(u^2-1)$ y $r=2u^3/(1+u^2)^2$ para $u>1$.
Repite las dos simulaciones en el [cuaderno de la plaga forestal](cuadernos/budworm.ipynb){ download="budworm.ipynb" }
y acerca las condiciones iniciales al umbral.

[Localiza ambos pliegues en el navegador](bifurcaciones.md?lesson=budworm).
Pulsa **Continuar equilibrios** y selecciona los dos puntos **LP**.
El navegador usa $v=u/10$ y multiplica la ecuación de $v$ por $1+100v^2$.
Este factor positivo permite trabajar con un polinomio y conserva los
equilibrios y su estabilidad. Multiplica **V** por diez para comparar las
densidades. La escala temporal cambia, así que para calcular trayectorias
y tiempos de crecimiento debes usar el modelo original.

<!-- xpplab-study -->

## Ejemplo 2. El centro de Lotka-Volterra

<!-- worked comparison: lv -->

[Descarga el modelo lv.ode](../worked/lv/lv.ode){ download="lv.ode" } ·
[Cuaderno de Lotka–Volterra](cuadernos/lv.ipynb){ download="lv.ipynb" }

Las presas $x$ crecen por sí solas. Los depredadores $y$ necesitan comer
presas para crecer [MB, cap. 3].

$$
\begin{aligned}
\dot{x} &= a x - b x y \\
\dot{y} &= -c y + d x y
\end{aligned}
$$

```ode
# lv.ode
x' = a*x - b*x*y
y' = -c*y + d*x*y
par a=1, b=1, c=1, d=1
init x=1.5, y=1
@ total=100, dt=0.01, xp=x, yp=y, xlo=0, xhi=4, ylo=0, yhi=4
done
```

El equilibrio de coexistencia es $(c/d,a/b)=(1,1)$. El jacobiano tiene
traza 0 y determinante $ac$. Los autovalores son $\pm i\sqrt{ac}$.
La linealización no decide la estabilidad. Sin embargo, existe una
**cantidad conservada**.

$$
H = d x - c \ln x + b y - a \ln y
$$

Las órbitas positivas son curvas de nivel cerradas de $H$. El mínimo
estricto en el equilibrio implica estabilidad por el teorema de Lagrange
[MA §8.2.3, p. 199]. Con $u=\ln x$ y $v=\ln y$ obtenemos $\dot{u}=a-be^v$
y $\dot{v}=-c+de^u$. Son las ecuaciones de Hamilton
$\dot{v}=\partial H/\partial u$ y $\dot{u}=-\partial H/\partial v$,
con coordenada $v$ y momento $u$. El sistema hamiltoniano de un grado
de libertad conserva áreas en el plano $(\ln x,\ln y)$ y no admite
atractores [MA §6.6.1 y §8.1.3]. El periodo depende de la amplitud.
Para oscilaciones pequeñas vale $2\pi/\sqrt{ac}\approx6.28$ y para la
órbita que parte de $x=1.5$ aumenta a 6.38.

```python
lv = xs.load("lv.ode")
eq = lv.equilibrium({"x": 1.1, "y": 0.9})
eq["x"], eq["y"], eq.eigenvalues       # 1, 1, +/- 1i

def H(s):
    return s["x"] - np.log(s["x"]) + s["y"] - np.log(s["y"])

rk = lv.run()
H(rk).max() - H(rk).min()              # about 1e-7: conserved by the integrator

lv.set(meth="euler")
eu = lv.run()
H(eu).max() - H(eu).min()              # 0.16: Euler's method does not keep H
lv.set(meth="rungekutta")
```

En la segunda simulación el método de Euler dibuja una espiral hacia fuera.
El error numérico puede confundirse con un efecto biológico. Para tiempos
largos conviene usar integradores simplécticos que respeten la estructura
hamiltoniana [MA, recuadro 8.2, p. 191].

!!! note "Ejercicios"
    1. Da a la presa crecimiento logístico con `x' = a*x*(1 - x/K) - b*x*y` y $K=5$. Calcula el equilibrio y sus autovalores. ¿Qué ocurre con el centro?
    2. Representa las dos poblaciones originales frente al tiempo. La presa comienza en su máximo. ¿Cuándo llega al máximo el depredador?
    3. Parte de $x=0.1$, $y=0.1$. Lee las densidades extremas. ¿Qué significan para unos pocos cientos de animales?

??? success "Soluciones"
    1. El equilibrio es $(1,0.8)$ porque $x^*=c/d$ e $y^*=(a/b)(1-x^*/K)$. La traza vale $-ax^*/K=-0.2$. Los autovalores $-0.100\pm0.889i$ corresponden a un foco estable. Las oscilaciones se amortiguan.
    2. La presa alcanza 1.5 en $t=0$ y el depredador alcanza también 1.5 en $t=1.31$.
    3. Las densidades oscilan entre 0.023 y 5.5. Una fracción de 0.023 de unos pocos cientos representa muy pocos individuos. El azar podría extinguir una población que en el modelo sigue oscilando.

## Ejemplo 3. La paradoja del enriquecimiento

<!-- worked comparison: rm -->

[Descarga el modelo rm.ode](../worked/rm/rm.ode){ download="rm.ode" } ·
[Cuaderno de Rosenzweig–MacArthur](cuadernos/rm.ipynb){ download="rm.ipynb" }

En el modelo de Rosenzweig–MacArthur la presa crece de forma logística
y la respuesta funcional del depredador se satura.

$$
\begin{aligned}
\dot{x} &= x \left(1-\frac{x}{K}\right)-\frac{xy}{1+x} \\
\dot{y} &= y \left(\frac{x}{1+x}-d\right)
\end{aligned}
$$

La unidad de densidad de presas $x$ es la densidad de semisaturación.
La capacidad de carga $K$ mide la riqueza del medio. La mortalidad del
depredador $d$ se expresa en unidades de su tasa máxima de crecimiento.

```ode
# rm.ode
x' = x*(1-x/K) - x*y/(1+x)
y' = y*(x/(1+x) - d)
par K=1.2, d=0.25
init x=0.5, y=0.3
@ total=400, dt=0.05, xp=x, yp=y, xlo=0, xhi=3, ylo=0, yhi=2
done
```

**Coexistencia.** La isoclina del depredador impone $x^*=d/(1-d)=1/3$,
independientemente de $K$. La de la presa da $y^*=(1-x^*/K)(1+x^*)$,
que vale 0.963 para $K=1.2$. En este equilibrio, el depredador necesita
una densidad mínima de presas y la mantiene. Al enriquecer el medio
aumenta la densidad de depredadores.

**Estabilidad.** La traza del jacobiano cambia de signo en

$$
K_H=1+2x^*=\frac{1+d}{1-d}.
$$

En este caso $K_H=5/3\approx1.667$. Cerca de este umbral, para $K<K_H$
la coexistencia es un foco estable y para $K>K_H$ pasa a ser un foco
inestable rodeado por un ciclo límite. La bifurcación de Hopf ocurre en
$K=K_H$ [MA §9.1.1]. Al enriquecer el medio, las oscilaciones aumentan y
las densidades mínimas de ambas poblaciones disminuyen. Rosenzweig (1971)
llamó a este fenómeno *paradoja del enriquecimiento*.

```python
rm = xs.load("rm.ode")
eq = rm.equilibrium({"x": 0.33, "y": 0.5})
eq.kind, eq["x"], eq["y"]              # 'stable focus', 1/3, 0.963
eq.eigenvalues                         # -0.049 +/- 0.365i

rm.initial_conditions.update(x=eq["x"], y=eq["y"])
d = rm.auto.equilibria("K", parmax=3)
hb = d.first("HB")
hb.value                               # 1.667 = (1 + d)/(1 - d)
```

Por debajo del punto de Hopf una perturbación se amortigua en espiral,
con una tasa de decaimiento de 0.049 para $K=1.2$. Por encima de él,
la órbita crece hasta el ciclo límite. Usa `sweep` para medir cómo
cambia su amplitud al aumentar $K$.

```python
rm.set(total=800)
Ks = [1.2, 2.0, 3.0, 4.0]
lows = rm.sweep("K", Ks, measure=lambda s: s["x"][len(s.t) // 2:].min())
highs = rm.sweep("K", Ks, measure=lambda s: s["x"][len(s.t) // 2:].max())
```

| $K$ | Densidad mínima de presas | Densidad máxima de presas |
|-----|-----------------------|----------------------|
| 1.2 | 0.333 | 0.333 |
| 2.0 | 0.052 | 1.05 |
| 3.0 | 0.0017 | 2.36 |
| 4.0 | 0.00005 | 3.55 |

Con $K=4$ la densidad mínima es 5 por cada 100 000 unidades de la densidad
de semisaturación. Un ciclo estable en el modelo puede atravesar densidades
tan bajas que una población real se extinga.

!!! note "Ejercicios"
    1. Deduce $y^*=(1-x^*/K)(1+x^*)$ y el jacobiano en el equilibrio. Comprueba que la traza se anula en $K=1+2x^*$.
    2. Aumenta $d$ a 0.4. ¿Adónde se desplaza el punto de Hopf? ¿Cuánto vale $x^*$? Compara el ciclo para $K=3$.
    3. Si $K<d/(1-d)$, aquí $1/3$, la presa no alcanza el umbral que permite sobrevivir al depredador. Compruébalo con $K=0.3$.
    4. Abre `rm.ode`, activa **Nullclines** y mueve el deslizador de `K`. ¿Cómo cambia la isoclina de la presa? ¿Dónde está el equilibrio respecto a su máximo cuando se produce la bifurcación de Hopf?

??? success "Soluciones"
    1. La condición $x(1-x/K)=xy/(1+x)$ da $y=(1-x/K)(1+x)$. En el equilibrio, $\partial f/\partial x=1-2x/K-y/(1+x)^2$ y $\partial g/\partial y=x/(1+x)-d=0$. Sustituye $y^*/(1+x^*)^2=(1-x^*/K)/(1+x^*)$. La traza queda $x^*(K-1-2x^*)/(K(1+x^*))$. Se anula en $K=1+2x^*$, que vale $5/3$ para $d=1/4$. Por debajo, la traza es negativa en el equilibrio de coexistencia.
    2. $K_H=(1+d)/(1-d)\approx2.333$ y $x^*=d/(1-d)\approx0.667$. Para $K=3$ la presa oscila entre 0.100 y 2.10, frente a 0.0017 y 2.36 para $d=0.25$. Un depredador que necesita más presas para vivir no reduce tanto su densidad.
    3. Con $K=0.3$ la coexistencia exigiría $x^*=1/3>K$. El depredador desaparece, con $y$ cerca de 1e-8 al final, y la presa se estabiliza en $K=0.3$. El equilibrio $(K,0)$ es estable.
    4. El máximo de la isoclina de la presa está en $x=(K-1)/2$ y se desplaza a la derecha al crecer $K$. La isoclina del depredador es la recta vertical $x=x^*$. Para $K<K_H$ el máximo queda a la izquierda y el equilibrio está en la parte descendente. En la bifurcación se cumple $(K-1)/2=x^*$. Después, el equilibrio cae en la parte ascendente y es inestable. Es el criterio gráfico de Rosenzweig y MacArthur (1963).

## Ejemplo 4. Dos especies en competencia

<!-- worked comparison: comp -->

[Descarga el modelo comp.ode](../worked/comp/comp.ode){ download="comp.ode" } ·
[Cuaderno de competencia](cuadernos/comp.ipynb){ download="comp.ipynb" }

Dos especies compiten por un recurso. Cada población limita su propio
crecimiento y también el de la otra mediante los coeficientes $a$ y $b$.
Este es el modelo de competencia de Lotka–Volterra [MB, cap. 3 y S, cap. 6].

$$
\begin{aligned}
\dot{x} &= x (1-x-ay) \\
\dot{y} &= r y (1-y-bx)
\end{aligned}
$$

```ode
# comp.ode
x' = x*(1 - x - a*y)
y' = r*y*(1 - y - b*x)
par a=0.5, b=0.5, r=1
init x=0.1, y=0.1
@ total=60, dt=0.05, xp=x, yp=y, xlo=0, xhi=1.2, ylo=0, yhi=1.2
done
```

En los casos simétricos del ejemplo hay cuatro equilibrios. En $(0,0)$
ambas especies se extinguen. En $(1,0)$ y $(0,1)$ solo sobrevive una.
En $x=y=1/(1+a)$, con $a=b$, coexisten las dos.

- Con $a=b<1$ la competencia entre especies es débil. La coexistencia es un nodo estable y los dos estados de exclusión son sillas. Si inicialmente hay individuos de ambas especies, sobreviven las dos.
- Con $a=b>1$ la competencia es fuerte. La coexistencia es una silla y los dos estados de exclusión son nodos estables. La variedad estable de la silla separa sus cuencas de atracción. Las condiciones iniciales deciden qué especie gana. Si siempre gana la misma se habla de *exclusión competitiva* [MB, cap. 3].

```python
comp = xs.load("comp.ode")
box = {"x": (0, 1.5), "y": (0, 1.5)}
for a in (0.5, 1.5):
    comp.set(a=a, b=a)
    found = comp.find_equilibria(200, box=box)
    print(a, [(round(e["x"], 3), round(e["y"], 3), e.kind) for e in found])
# 0.5: (0,0) unstable (type unresolved), (1,0) saddle, (0,1) saddle, (0.667,0.667) stable node
# 1.5: (0,0) unstable (type unresolved), (1,0) stable node, (0,1) stable node, (0.4,0.4) saddle

comp.set(a=1.5, b=1.5)
x_ahead = comp.run(x=0.6, y=0.5)       # ends near (1, 0)
y_ahead = comp.run(x=0.5, y=0.6)       # ends near (0, 1)
x_ahead["x"][-1], y_ahead["y"][-1]     # both 1.0
```

En el origen, el jacobiano es la identidad para $r=1$. Los dos valores
propios son $+1$, así que ambas especies crecen a densidades bajas. El
valor repetido explica el mensaje `unstable (type unresolved)`. El signo
indica inestabilidad, pero la separación numérica de un valor propio
doble no permite distinguir con fiabilidad entre nodo y foco.

Los estados iniciales difieren en 0.1 en cada variable y terminan en
equilibrios opuestos. Por simetría, la recta $x=y$ es la variedad estable
de la silla. Gana la especie que comienza con ventaja.

Para ver las cuencas, representa las isoclinas y el campo de direcciones
con `nullclines` y `dirfield`, o utiliza `comp.phase_plane("x", "y")` en Python.

!!! note "Ejercicios"
    1. Para $a=b=0.5$ calcula los autovalores en coexistencia y demuestra que el equilibrio es un nodo. ¿Puede aparecer un ciclo en este modelo de competencia entre dos especies?
    2. Fija $a=0.5$ y $b=1.5$. ¿Qué ocurre si partes de estados aleatorios? Busca los equilibrios.
    3. ¿Dónde está la silla para $a=b=1.5$? Calcula su variedad estable con `comp.manifolds()` y compárala con la recta $x=y$.

??? success "Soluciones"
    1. Para $r=1$ el jacobiano en $(2/3,2/3)$ es $-(2/3)\begin{pmatrix}1 & a \\ b & 1\end{pmatrix}$. Los autovalores $-(2/3)(1\pm\sqrt{ab})$ son reales y negativos. El criterio de Dulac excluye las órbitas periódicas. Al multiplicar el campo por $1/(xy)$, la divergencia es $-1/y-r/x$, negativa en todo el cuadrante abierto [MA §8.4.1, p. 203]. Para producir ciclos se necesitaría una tercera especie u otro mecanismo.
    2. Gana $x$. El equilibrio de coexistencia tendría $x=2$, $y=-2$, fuera del cuadrante. Dentro de él, `find_equilibria` encuentra $(0,0)$ inestable, $(0,1)$ de tipo silla y $(1,0)$ estable. Si $x>0$ al inicio, la trayectoria termina en $(1,0)$.
    3. La silla está en $(0.4,0.4)$. La función `comp.manifolds()` devuelve la silla y las ramas de sus variedades invariantes. Las dos ramas estables están sobre la recta $x=y$, la frontera entre las cuencas.

## Para continuar

- Prueba `ecofilip.ode` para estudiar capturas que se activan al superar un umbral. En `logbif.ode` puedes seguir la cascada de duplicación de periodo del mapa logístico [MA §9.1 y §10.3.1].
- Los capítulos 1 de [MB] y 3 de [S] estudian el modelo de la oruga de las yemas del abeto con dos estados estables separados por uno inestable.
- La [guía de AUTO](../../manual/auto.md) explica cómo continuar el punto de Hopf en el plano $(K,d)$.
- Consulta la [guía del plano de fases](../../python/phase-plane.md) para representar isoclinas, campos de direcciones y variedades en Python.

## Referencias

- **[MB]** Murray, J. D. (2002). *Mathematical Biology I: An Introduction*, 3.ª edición, Springer, ISBN 978-0-387-95223-9. El capítulo 1 estudia poblaciones individuales y el capítulo 3 las interacciones.
- **[S]** Strogatz, S. H. (2024). *Nonlinear Dynamics and Chaos: With Applications to Physics, Biology, Chemistry, and Engineering*, 3.ª edición, CRC Press, ISBN 978-0-367-02650-9. Capítulos 2, 3 y 6.
- **[MA]** Sanz Recio, F. J. y Sánchez Arriaga, G. (2019). *Mecánica analítica: lagrangiana, hamiltoniana y sistemas dinámicos*. McGraw-Hill/Interamericana de España, ISBN 978-84-486-1539-0.
- Rosenzweig, M. L. y MacArthur, R. H. (1963). Graphical representation and stability conditions of predator-prey interactions. *The American Naturalist* 97, 209–223.
- Rosenzweig, M. L. (1971). Paradox of enrichment: destabilization of exploitation ecosystems in ecological time. *Science* 171, 385–387.
