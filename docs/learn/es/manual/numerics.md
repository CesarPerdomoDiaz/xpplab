# Métodos numéricos { #numerical-methods }

XPP Lab ofrece los quince integradores de XPPAUT. Elige uno en la barra
de herramientas, en **Workspace > Numerics** o mediante `@ meth=...` en
el archivo del modelo.

| Método | Tipo | Cuándo usarlo |
|---|---|---|
| rungekutta | RK4 de paso fijo | Buena opción inicial para sistemas suaves y no rígidos. |
| 5dp | Dormand-Prince 5(4) adaptativo | Resultados precisos sin necesidad de ajustar dt. |
| 83dp | Dormand-Prince 8(5,3) adaptativo | Alta precisión. |
| stiff | Rosenbrock adaptativo | Sistemas rígidos con escalas de tiempo rápidas y lentas. |
| cvode | CVODE (BDF o Adams) | Sistemas grandes o rígidos. |
| 2rb | Rosenbrock 2(3) | Sistemas rígidos, con opción de usar una matriz jacobiana en banda. |
| gear | Gear | Integrador clásico para problemas rígidos. |
| adams | Adams-Bashforth 4 | Problemas suaves con paso fijo. |
| euler | Euler explícito | Ruido (wiener) y comprobaciones rápidas. |
| modeuler | Euler modificado (Heun) | Ruido, con algo más de precisión. |
| backeul | Euler implícito | Problemas muy rígidos y ruido. |
| qualrk | RK4 con control del error | RK4 adaptativo. |
| volterra | Para ecuaciones integrales | Modelos con `int{...}`. |
| ymp | Simpléctico | Pares consecutivos de posición y velocidad con fuerzas que derivan de un potencial y dependen solo de la posición. |
| discrete | Mapas | Ecuaciones en diferencias x(t+1) = f(x(t)). |

## Ajustes principales { #the-settings-that-matter }

- **Total** determina la duración de la simulación.
- **dt** fija el paso en los métodos de paso fijo. En los adaptativos
  establece el intervalo entre los puntos almacenados.
- **Output every** (nout) guarda un punto cada n pasos. Permite reducir
  el tamaño de los datos en simulaciones largas.
- **Transient** descarta los datos anteriores al tiempo indicado.
- **Bound** detiene la simulación si el valor absoluto de una variable
  supera el límite. Así se
  detecta una divergencia antes de llenar la pantalla de valores infinitos.
  Las cantidades `aux` también cuentan. Una variable `aux` en grados puede
  superar con facilidad el valor predeterminado de 100 y provocar una
  parada anticipada con el mensaje «out of bounds». En ese caso aumenta
  el límite con `@ bound=1000000`.
- **Tolerances** (tol, atol) permite ajustar las tolerancias de error de
  los métodos adaptativos.

## ¿Puedo usar el método simpléctico? { #can-i-use-the-symplectic-method }

Usa `ymp` en sistemas de masa unitaria como el ejemplo `henhei.ode`.
Escribe cada posición justo antes de su velocidad, como en este ejemplo.

```text
q'=v
v'=-q
init q=1
@ meth=ymp,dt=.01,total=20
done
```

XPPAUT actualiza cada posición directamente con la variable de estado
que la sigue. Omite la fórmula que hayas escrito para la derivada de la
posición. XPP Lab comprueba que esa fórmula sea exactamente la variable
de velocidad y que la aceleración solo dependa de posiciones y constantes.
Rechaza incluso las formas equivalentes que no puede verificar, como
`q'=1*v`. Si hay amortiguamiento, fuerzas externas que varían con el tiempo
o un orden de variables distinto, usa un método general como `rungekutta`.
La comprobación no permite demostrar que una fuerza acoplada derive de un
potencial. Verifícalo por separado, reduce el paso a la mitad y compara
el error en la energía y la fase durante el mismo intervalo.

## ¿Es rígido mi sistema? { #is-my-system-stiff }

Si necesitas un paso `dt` muy pequeño para mantener la estabilidad
numérica del método o si un método adaptativo avanza con extrema lentitud,
es posible que el sistema sea rígido. En estos sistemas se combinan procesos muy rápidos
y muy lentos. Prueba `stiff` o `cvode`. Un ejemplo habitual son los modelos
de neuronas con picos muy rápidos.

## Retardos y ruido { #delays-and-noise }

Las ecuaciones con retardo (`delay(x,tau)` o `x(t-tau)`) requieren un
valor de `@ delay=` al menos tan grande como el mayor retardo. Para el
ruido (`wiener`) usa `euler`, `modeuler` o `backeul`. Los métodos
adaptativos no admiten términos aleatorios.
