---
template: classroom.html
experiment: pitchfork
hide:
  - toc
---

# ¿Puede un mismo sistema tender a dos estados distintos?

Empieza en $x_0=0{,}10$ y repite el experimento desde $-0{,}10$.
En ambos casos se cumple $\dot x=ax-x^3$. **¿Tenderán las dos
trayectorias al mismo equilibrio?** Haz una predicción para $a=1$
y compara el resultado con el que obtienes para $a=-1$.

## Compara dos condiciones iniciales opuestas { #experiment }

<!-- interactive investigation -->

La primera gráfica muestra los equilibrios para cada valor del parámetro.
El punto indica el **estado del sistema** en el instante elegido y puede
quedar entre las ramas. En la segunda gráfica, el eje horizontal representa
el tiempo y el parámetro $a$ permanece fijo.

1. Con $a=1$, cambia el estado inicial de $0{,}05$ a cero y después
   a $-0{,}05$. ¿Qué cambia al pasar de un lado al otro del origen?
2. Fija $x_0=0{,}10$. Baja el valor de $a$ de $1$ a $0$ y después
   a $-1$. Compara las dos curvas en $t=4$ y en $t=12$.

??? success "Comprueba los tres casos"
    Cuando $a=1$, el signo del estado inicial determina a cuál de los
    dos equilibrios estables se acerca la solución. Si parte exactamente
    de cero, se queda allí. Cuando $a=-1$, ambas soluciones se acercan
    rápidamente a cero. Cuando $a=0$, también tienden a cero, pero tan
    despacio que en $t=12$ la solución positiva aún vale unos $0{,}08980$.

## Por qué se separan las ramas { #branches }

Resuelve $f(x)=x(a-x^2)=0$. El origen siempre es un equilibrio.
Para $a>0$ aparecen otros dos en $x=\pm\sqrt a$. Usa la derivada
$f'(x)=a-3x^2$ para predecir qué ocurre tras una pequeña perturbación.

| Parámetro | En el origen | En los demás equilibrios |
| --- | --- | --- |
| $a<0$ | Pendiente negativa, atrae | No hay otros equilibrios |
| $a=0$ | Pendiente nula, hay que estudiar el término cúbico | No hay otros equilibrios |
| $a>0$ | Pendiente positiva, repele | La pendiente es $-2a$ y ambos atraen |

Este cambio se llama **bifurcación de horquilla supercrítica**.
Cuando $a>0$, las semirrectas positiva y negativa forman dos **cuencas
de atracción**. El origen inestable las separa. En el
[experimento del lápiz en equilibrio](curso-en-video.md#part-2)
también puedes estudiar cómo influye el estado inicial.

## Estudia el caso crítico en XPP Lab { #verify }

1. Fija $a=0$, $x_0=0{,}10$ y $t=12$. Pulsa **Simular en XPP Lab**.
   El laboratorio calcula la trayectoria de trazo continuo de $0$ a $12$.
2. Pulsa **Exportar CSV**. Compara el último valor de la posición con
   $x(t)=x_0/\sqrt{1+2x_0^2t}$. ¿Por qué la derivada nula en el origen
   no basta para decidir si el equilibrio es estable?
3. Escribe `par a=1.00` en el editor. Pulsa **Simular** y exporta el CSV.
   Cambia `init x=0.10` por `init x=-0.10` y repite la simulación.
   Compara los dos resultados en $t=4$.

??? success "Explica los resultados"
    Cuando $a=0$, el término $-x^3$ apunta hacia cero a ambos lados
    del origen. La solución exacta decae de forma algebraica. Cuando
    $a=1$, las posiciones en $t=4$ son aproximadamente $0{,}98380$ y
    $-0{,}98380$. Como $f$ es una función impar, en todo instante
    las posiciones tienen el mismo valor absoluto y signos opuestos.
    Si solo simulas desde cero, no verás ninguno de los dos atractores.

### Reproduce el experimento inicial { #model }

Guarda este código como `pitchfork.ode`. Si pulsas **Descargar modelo**,
el archivo incluirá el parámetro y el estado inicial que hayas elegido.
En ambos casos se usa RK4 con 64 pasos por unidad de tiempo.
El archivo emplea el punto decimal.

```ode
par a=1.00
x'=a*x-x^3
init x=0.10
@ total=12,dt=0.015625,meth=rungekutta
done
```

Compara la horquilla con el [pliegue en la población de peces](explora.md)
o [explora la biestabilidad de un interruptor genético](circuitos-geneticos.md).
