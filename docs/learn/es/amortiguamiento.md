---
template: classroom.html
experiment: damping
hide:
  - toc
---

# ¿Puede volver la masa sin pasar al otro lado?

Estira un resorte una unidad hacia la derecha y suelta la masa desde
el reposo. **¿Pasará por el centro?** Prueba con un amortiguamiento
relativo $\zeta$ de $0{,}25$, luego de $1$ y por último de $2$.
Antes de mover el control, predice en qué caso estará más cerca del
centro en $t=4$.

## Sigue un mismo punto en dos gráficas { #experiment }

<!-- interactive investigation -->

La gráfica de posición indica **cuándo** pasa la masa por un punto.
El plano de fases indica **en qué sentido** se mueve. Selecciona el
control de tiempo y usa las flechas del teclado. La primera vez que
la masa pasa por $x=0$, ¿es positiva o negativa la velocidad $v$?

??? success "Comprueba tu predicción"
    Con $\zeta=0{,}25$ la masa pasa por el centro por primera vez en
    $t\approx1{,}88$. Se mueve hacia la izquierda, así que $v<0$.
    En $t=4$ las tres posiciones son $-0{,}33723$, $0{,}09158$ y
    $0{,}36888$. En el segundo caso la masa está más cerca del centro.
    Un amortiguamiento mayor puede retrasar el regreso.

## Interpreta el retrato de fases { #portrait }

En unidades adimensionales, las ecuaciones son
$\dot x=v$ y $\dot v=-x-2\zeta v$. Los valores propios son
$\lambda_\pm=-\zeta\pm\sqrt{\zeta^2-1}$.

| Valor de $\zeta$ | Qué se observa | Por qué ocurre |
| --- | --- | --- |
| 0 | Una circunferencia | La energía $(x^2+v^2)/2$ se conserva. |
| 0,25 | Una espiral hacia el centro | Los valores propios tienen parte real negativa y parte imaginaria distinta de cero. |
| 1 | La masa se acerca al centro sin cruzarlo | El valor propio doble es $-1$. En este caso $x=(1+t)e^{-t}$. |
| 2 | La masa tarda más en acercarse al centro | El valor propio $-2+\sqrt 3$ está más cerca de cero. |

Prueba con $\zeta=0{,}95$. Si observas la masa poco tiempo, puede que
no llegues a ver el primer cruce. Las gráficas muestran la solución exacta
cuando **la masa parte del reposo**. Si le das un impulso inicial suficiente
hacia el centro, puede cruzarlo incluso en régimen sobreamortiguado.

## Pon a prueba tu predicción en XPP Lab { #verify }

1. Fija $\zeta=1$ y $t=4$. Pulsa **Simular en XPP Lab**. El laboratorio
   resuelve el mismo modelo de $t=0$ a $t=12$ con el método de
   Runge–Kutta de cuarto orden. El control de tiempo solo sirve para
   seleccionar el instante que quieres examinar.
2. Pulsa **Exportar CSV**. En la fila de $t=4$, compara la posición con
   $5e^{-4}$ y la velocidad con $-4e^{-4}$. Deberías obtener aproximadamente
   $0{,}09158$ y $-0{,}07326$.
3. En el código, cambia `init x=1,v=0` por `init x=1,v=-2`.
   Pulsa **Simular**. ¿Cruza ahora la masa el centro?

??? success "Explica el cambio de trayectoria"
    Los valores propios siguen siendo los mismos. Con la nueva velocidad
    inicial, $x(t)=(1-t)e^{-t}$ y la masa cruza el centro en $t=1$.
    El equilibrio sigue siendo estable. Cruzar el centro no implica
    que el equilibrio pierda estabilidad.

### Reproduce el experimento inicial { #model }

Guarda este código como `damping.ode` o pulsa **Descargar modelo**
para conservar el amortiguamiento que has elegido. El código de abajo
usa el valor inicial. En el archivo se escribe el punto decimal.

```ode
par zeta=0.25
x'=v
v'=-x-2*zeta*v
init x=1,v=0
@ total=12,dt=0.015625,meth=rungekutta
done
```

Para continuar, [mide el error de integración](convergencia-numerica.md),
[compara el resultado con una oscilación sostenida](curso-en-video.md#part-4)
o [prueba un sistema con dos atractores](horquilla.md).
