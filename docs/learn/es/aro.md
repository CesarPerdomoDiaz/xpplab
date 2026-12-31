# ¿Dónde se detiene una cuenta en un aro giratorio?

Suelta una cuenta un poco a la derecha del punto más bajo de un aro
vertical. Si el aro gira despacio, la cuenta vuelve al fondo. Si gira
deprisa, la cuenta asciende. ¿Basta con observar el ángulo final para
saber cuándo pierde la estabilidad el punto más bajo?

## Modelo y predicción

El aro rígido de radio $R$ gira alrededor de su diámetro vertical con
velocidad angular constante $\Omega$. Modelamos la cuenta como una masa
puntual con rozamiento viscoso. Medimos $\theta$ en radianes desde la
vertical hacia abajo y el tiempo en unidades de $\sqrt{R/g}$. Con
$s=\Omega^2R/g$ y amortiguamiento adimensional $c$, obtenemos

$$
\dot\theta=v,\qquad \dot v=\sin\theta(s\cos\theta-1)-cv .
$$

En el fondo, el polinomio característico es
$\lambda^2+c\lambda+1-s$. Para $c>0$ este equilibrio atrae a la cuenta
si $s<1$ y se convierte en una silla si $s>1$. En $s=1$ se produce una bifurcación de
horquilla supercrítica de la que nacen dos ramas atractoras
$\theta=\pm\arccos(1/s)$. El punto más alto, $\theta=\pi$, es inestable.

## Comprueba el umbral

Abre el laboratorio de abajo. Usa **drag** igual a 0.8, **V** igual a 0,
RK4, paso 0.015625 y tiempo final 64. Cambia **spin** y **TH** y pulsa
**Simular** después de cada cambio.

| spin | TH inicial | TH en el instante 64 (rad) |
| ---: | ---: | ---: |
| 0.5 | 0.1 | aproximadamente 0 |
| 1 | 0.1 | 0.074609 |
| 2 | 0.1 | 1.047198 |
| 2 | −0.1 | −1.047198 |
| 2 | 0 | 0 |

En el umbral se anula la fuerza restauradora lineal. La cuenta aún se
mueve en el instante 64. Por encima del umbral, si se deja en reposo
exactamente en el fondo, permanece allí. Desplázala un poco hacia cada
lado antes de deducir la estabilidad. En ambos casos, un mapa de ángulos
finales puede llevar a conclusiones erróneas.

El cuaderno comprueba las dos ramas estables. Para verificar la disipación,
deriva $E=v^2/2+1-\cos\theta-(s/2)\sin^2\theta$ y obtén $\dot E=-cv^2$.
Fija **drag** en 0 y el tiempo final en 32. Simula con paso 0.015625 y
repite con paso 0.0078125. Compara la deriva de la energía en ambas
simulaciones.

<!-- xpplab-study -->

Consulta [École Polytechnique, MAP551, sección 4.3, ecuación 6](https://www.cmap.polytechnique.fr/~massot/MAP551_web_20182019/Notes/MAP551_PC6_3A_MassotSeries_2018_2019.pdf#page=4)
y S. H. Strogatz, *Nonlinear Dynamics and Chaos*, segunda edición,
sección 3.5. Este ejercicio conserva la inercia.
