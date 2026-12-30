# ¿Por qué coinciden dos equilibrios del modelo SIR en un umbral?

En el modelo SIR clásico, los individuos pasan de susceptibles a infectados y después a recuperados. Si las tasas de natalidad y mortalidad son iguales, se incorporan continuamente nuevos susceptibles. Esto permite que exista un equilibrio endémico positivo. Vamos a localizar el umbral de tres formas, midiendo el crecimiento inicial, resolviendo las ecuaciones de equilibrio y continuando el estado libre de infección con AUTO. Los parámetros corresponden a un ejemplo matemático en unidades de tiempo arbitrarias. [Modelos compartimentales con renovación demográfica](https://www.stat.cmu.edu/~kass/covid/SEIRmodelingINTRO.pdf)

[Descarga el modelo SIR](../files/sir_demography.ode){ .md-button download="sir_demography.ode" }
[Descarga el cuaderno](cuadernos/sir_demography.ipynb){ .md-button download="sir_demography.ipynb" }

El cuaderno contiene el modelo y las instrucciones en español. Los ejes de la figura conservan sus etiquetas en inglés.

## Simula a ambos lados del umbral

Guarda esta ampliación del modelo SIR clásico como `sir_demography.ode`. Las variables representan fracciones de la población. El coeficiente de transmisión es $\beta$, la tasa de recuperación es $\gamma$ y la tasa de natalidad y mortalidad natural es $\mu$. Si las tres fracciones suman uno al inicio, se cumple $s+i+r=1$ durante toda la simulación porque la derivada de la suma es $\mu(1-s-i-r)$.

```ode
# sir_demography.ode
par beta=.5,gamma=.2,mu=.05
s'=mu*(1-s)-beta*s*i
i'=beta*s*i-(gamma+mu)*i
r'=gamma*i-mu*r
init s=.999,i=.001,r=0
@ meth=rungekutta,dt=.125,total=200
done
```

Abre el archivo y representa `I` frente al tiempo. Con los parámetros iniciales, la fracción de infectados crece al principio. Cambia $\beta$ a $0.125$ y simula desde las mismas condiciones iniciales. Ahora la fracción de infectados disminuye.

```python
import numpy as np
import xpplab as xs

model = xs.load("sir_demography.ode")
low = model.run(beta=0.125)
high = model.run(beta=0.5)
print(low["i"][1] < low["i"][0], high["i"][1] > high["i"][0])
```

Para una fracción de infectados positiva, la segunda ecuación da $\dot i/i=\beta s-(\gamma+\mu)$. En el equilibrio libre de infección se cumple $s=1$, de modo que la tasa de crecimiento se anula cuando $\beta=\gamma+\mu$. En ese punto el cociente adimensional $R_0=\beta/(\gamma+\mu)$ vale uno. [Modelo SIR con renovación demográfica](https://www.stat.cmu.edu/~kass/covid/SEIRmodelingINTRO.pdf)

```python
gamma, mu = 0.2, 0.05
threshold = gamma + mu
growth = np.array([0.125, 0.5]) - threshold
print(threshold, growth)
```

El umbral es $0.25$ y las tasas de crecimiento lineales son $-0.125$ y $+0.25$. Una trayectoria que parte de $s=0.999$ tiene una tasa instantánea ligeramente distinta. Compara su tendencia inicial con la predicción lineal.

## Calcula los equilibrios

Una solución para cualquier $\beta$ es $(s,i,r)=(1,0,0)$. En un equilibrio positivo, al dividir la segunda ecuación por $i$ se obtiene $s=(\gamma+\mu)/\beta$. Sustituyendo en la primera se deduce $i=\mu(1-s)/(\gamma+\mu)$. La tercera da $r=\gamma i/\mu$. Para $\beta=0.5$ las fracciones son $0.5$, $0.1$ y $0.4$. Con el mismo parámetro, estas dos estimaciones iniciales hacen que el método de Newton converja a raíces distintas.

```python
model.parameters["beta"] = 0.5
free = model.equilibrium({"s": 1.0, "i": 0.0, "r": 0.0})
endemic = model.equilibrium({"s": 0.49, "i": 0.11, "r": 0.4})
print([round(endemic[k], 4) for k in ("s", "i", "r")])
```

Aquí el equilibrio endémico es atractor. Compruébalo con las partes reales de sus autovalores. Para el mismo $\beta$, el equilibrio libre de infección tiene un autovalor positivo. Los demás describen la relajación en las otras direcciones.

```python
print(np.max(endemic.eigenvalues.real) < 0, np.max(free.eigenvalues.real) > 0)
```

## Continúa la rama libre de infección

Inicia AUTO en el equilibrio libre de infección por debajo del umbral. Al aumentar $\beta$, AUTO sigue ese equilibrio a través del cambio de estabilidad. El diagrama identifica el punto de ramificación con la etiqueta `BP`.

```python
model.parameters["beta"] = 0.125
model.initial_conditions["s"] = 1.0
model.initial_conditions["i"] = 0.0
model.initial_conditions["r"] = 0.0
curve = model.auto.equilibria("beta", ds=0.003, dsmax=0.01,
                              parmin=0.1, parmax=0.5, nmax=150,
                              epss=1e-8, epsl=1e-9, epsu=1e-9)
bp = curve.special("BP")[0]
print(round(bp.value, 5), round(bp.value / threshold, 5))
```

Con cinco decimales de precisión, el punto de ramificación corresponde a $\beta=0.25$ y $R_0=1$. En ese punto la expresión del equilibrio endémico da exactamente $(1,0,0)$. Por debajo del umbral esa rama algebraica tiene una fracción de infectados negativa. Al cruzarlo, los equilibrios intercambian su estabilidad y las fracciones del equilibrio endémico pasan a ser positivas. Las ramas explícitas y el intercambio de estabilidad permiten identificar la bifurcación transcrítica.

**Ejercicio.** Calcula de nuevo el umbral con $\gamma=0.35$ sin cambiar $\mu$. El nuevo valor es 0.40. Para $\beta=0.5$ la fracción de susceptibles en el equilibrio endémico es $0.80$. Comprueba la fórmula del equilibrio y repite la continuación con AUTO para localizar el nuevo punto de ramificación.
