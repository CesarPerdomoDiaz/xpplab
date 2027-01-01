# Mide la convergencia numérica con una masa y un resorte

Empieza con el [laboratorio de métodos numéricos](metodos.md) en el navegador o [prueba a reducir el paso a la mitad](proyectos.md#check) en la aplicación de escritorio.

Reserva 35 minutos. Elige un paso de integración que reproduzca el
desplazamiento de la masa con un error máximo de $10^{-5}$ unidades
de longitud en 17 instantes prefijados. Necesitas la versión de
desarrollo de XPP Lab con `xpplab.verification`, NumPy y Matplotlib.

[Descarga el cuaderno](cuadernos/06_step_refinement.ipynb){ .md-button download="06_step_refinement.ipynb" }
[Descarga el modelo del oscilador](../../gallery/models/oscillator.ode){ .md-button download="oscillator.ode" }

El cuaderno contiene las instrucciones en español. Los mensajes de
diagnóstico y las etiquetas de las figuras se conservan en inglés.

## Predice el efecto de refinar el paso

Anula el amortiguamiento y fija en uno tanto la masa como la rigidez.
Si sueltas la masa desde la posición uno, sin velocidad inicial, $x(t)=\cos t$. ¿Cómo esperas
que cambie el error en $t=8$ al reducir el paso a la mitad? ¿Qué ocurrirá si, en cambio,
guardas una muestra con el doble de frecuencia sin cambiar el paso de
integración?

Abre el archivo en la aplicación de escritorio y ejecuta estos comandos.
Repite con `dt=.125 nout=4` y exporta el segundo resultado con otro
nombre. En ambas simulaciones se guardan muestras en los instantes 0, 0.5, …, 8.

<!-- lesson block: text -->

## Estima el orden y examina una integración interrumpida

1. Ejecuta el cuaderno hasta la gráfica de errores. Para cada método,
   identifica el mayor paso ensayado que cumple el objetivo. Si $E_h$
   es el máximo error absoluto de posición en los 17 instantes, estima
   el orden observado con $p=\log_2(E_h/E_{h/2})$.
2. Con RK4 y paso 0.125, reduce a la mitad el intervalo de salida.
   Compara la posición en los 17 instantes comunes. Explica con tus
   archivos CSV la diferencia entre el paso del integrador y el tiempo
   entre muestras.
3. Ejecuta Euler con paso 0.25 y límite 1.15. Anota el tiempo final
   solicitado, el instante de parada y el de la última fila guardada.
   Compara la solución exacta con el límite. Entrega el CSV de errores
   y la gráfica con una explicación de la parada anticipada.

??? example "Comprobaciones para el profesorado"

    Con RK4 y pasos 0.25, 0.125 y 0.0625, los errores máximos de posición
    rondan $2.60\times10^{-4}$, $1.63\times10^{-5}$ y $1.01\times10^{-6}$.
    El orden observado es próximo a cuatro. El mayor paso que cumple el
    objetivo es 0.0625. Con los dos pasos más pequeños el error ronda
    $2.93\times10^{-8}$. A esa escala limita la precisión del
    almacenamiento en `float32`. Euler se acerca al orden uno y
    queda fuera del objetivo con los seis pasos ensayados.

    Duplicar el número de intervalos de salida da 33 muestras y reproduce
    exactamente las 17 posiciones comunes. Euler con límite pide llegar
    a 8, se detiene en 1.5 y guarda su última muestra en 1. El valor
    absoluto de la posición y el de la velocidad exactas nunca superan uno.
    El crecimiento que provoca la parada es numérico. El cuaderno usa la
    fórmula discreta de cada método para contrastar, de forma independiente,
    todas las posiciones y velocidades almacenadas.

En sistemas con eventos, neuronas o retardos, elige una magnitud que
responda a la pregunta física. El
[estudio de convergencia](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/numerical-convergence)
(en inglés) compara la forma de los disparos en instantes comunes,
los eventos de reinicio y la potencia óptica media.
