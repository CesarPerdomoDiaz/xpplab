# Formato de los archivos .ode { #the-ode-file-format }

Un modelo se escribe en un archivo de texto plano, normalmente con
extensión `.ode`. XPP Lab lee exactamente el formato de XPPAUT 8.0,
por lo que puedes usar los archivos de XPPAUT sin modificarlos.
Escribe cada instrucción en una línea y termina el archivo con `done`.
Los nombres no distinguen entre mayúsculas y minúsculas.

## Ejemplo completo { #a-complete-example }

```
# Lotka-Volterra predator-prey model
x' = a*x - b*x*y
y' = -c*y + d*x*y
par a=1, b=0.5, c=0.75, d=0.25
init x=2, y=1
aux total = x + y
@ total=50, dt=0.02, xp=x, yp=y, xlo=0, xhi=8, ylo=0, yhi=6
done
```

## Ecuaciones { #equations }

| Forma | Significado |
|---|---|
| `x' = f` o `dx/dt = f` | Ecuación diferencial. |
| `x(t+1) = f` | Mapa (ecuación en diferencias). Usa el método `discrete`. |
| `x(t) = f` | Ecuación integral de Volterra (`f` puede contener `int{...}`). |
| `0=f` | Restricción algebraica de un sistema de ecuaciones diferenciales y algebraicas (DAE). Escribe `0=` sin espacios. |
| `s = expression` | Cantidad intermedia que se calcula en cada paso. |
| `aux name = expression` | Salida auxiliar. Se representa y se guarda, pero no se integra. |

## Declaraciones { #declarations }

| Instrucción | Significado |
|---|---|
| `par a=1, b=2` | Parámetros. |
| `init x=0.1, y=0` | Valores iniciales (también se admite `x(0)=0.1`). |
| `number pi2=6.2832` | Constante que no se puede modificar durante la simulación. |
| `f(u,v) = u^2 - v` | Función definida por el usuario con un máximo de 9 argumentos. |
| `solv y=1` o `solve y=1` | Incógnita algebraica con una estimación inicial. Omite `=1` para empezar en cero. En un sistema DAE debe haber tantas restricciones como incógnitas algebraicas. |
| `!d = 2*a` | Parámetro derivado que se vuelve a calcular al cambiar los parámetros. |
| `table g g.tab` | Función tabulada en un archivo. |
| `wiener w` | Proceso de Wiener para introducir ruido. Usa `euler` o `backeul`. |
| `markov z 2` | Variable de una cadena de Markov con 2 estados. A continuación va la tabla de transición. |
| `global 1 x-1 {x=0}` | Evento que restablece `x=0` cuando `x-1` cruza el cero en sentido ascendente. |
| `bdry x-1` | Condición de contorno para un problema de valores en la frontera. |
| `set name {a=2, total=50}` | Conjunto de parámetros con nombre. |
| `#include file.inc` | Inserta otro archivo. |

Los vectores permiten abreviar la escritura. Por ejemplo,
`x[1..10]' = -x[j] + x[j-1]` define diez ecuaciones con `j` de 1 a 10.

## Expresiones { #expressions }

Usa `+ - * / ^` y paréntesis para las operaciones aritméticas.
Las comparaciones y las operaciones lógicas (`< > <= >= == != & |`)
devuelven 1 o 0. Por tanto, `(x>0)*x` equivale a max(x, 0).

Las funciones disponibles son `sin cos tan asin acos atan atan2 sinh cosh tanh exp ln log
log10 sqrt abs heav sign mod max min flr ran normal besselj bessely erf erfc
hom_bcs` e `if(cond)then(a)else(b)`.

Entre los términos especiales, `t` representa el tiempo, `delay(x, tau)`
o `x(t-tau)` indica un valor retardado y `pi` vale 3.14159...

## Opciones en líneas que empiezan por @ { #options-lines }

Las opciones determinan cómo se ejecuta el modelo. Puedes agrupar varias
en una línea, por ejemplo `@ total=100, dt=0.05, meth=stiff`.

| Opción | Significado |
|---|---|
| `total`, `dt`, `t0`, `trans` | Tiempo de integración, paso, tiempo inicial y transitorio que se descarta. |
| `meth` | Método de integración, a elegir entre `rungekutta`, `euler`, `modeuler`, `adams`, `gear`, `stiff`, `cvode`, `5dp`, `83dp`, `2rb`, `backeul`, `qualrk`, `volterra`, `ymp` y `discrete`. |
| `tol`, `atol` | Tolerancias relativa y absoluta de los métodos adaptativos. |
| `dtmin`, `dtmax` | Límites del paso adaptativo. |
| `bound` | Detiene la simulación si una variable supera este límite. |
| `nout` | Guarda un punto cada n pasos. |
| `maxstor` | Número máximo de puntos almacenados. |
| `delay` | Retardo máximo en las ecuaciones con retardo. |
| `xp`, `yp`, `xlo`, `xhi`, `ylo`, `yhi` | Variables y límites de la ventana del plano de fases. |
| `nmesh` | Malla para calcular las nulclinas. |
| `poimap`, `poivar`, `poipln`, `poisgn` | Secciones de Poincaré. |
| `ds`, `dsmin`, `dsmax`, `parmin`, `parmax`, `nmax`, `npr`, `ntst` | Ajustes de AUTO. |

## Comentarios { #comments }

Las líneas que empiezan por `#` son comentarios. La ventana Models muestra
las primeras líneas de comentarios como descripción del archivo. Aprovecha
ese espacio para describir tu modelo. Las líneas que empiezan por `"`
contienen texto para los tutoriales interactivos de XPPAUT.
