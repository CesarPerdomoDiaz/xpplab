---
template: parameter-map.html
---

# Mapas de parámetros

¿Cómo cambia una medición al variar dos entradas a la vez? Elige un
experimento y pulsa **Calcular una fila**. XPPAUT realiza una integración
independiente para cada celda. Selecciona una celda para ver la trayectoria
y la muestra que se usó para obtener la medida.

<!-- parameter map panel -->

## Predice el desplazamiento

[Abre el oscilador](mapas-de-parametros.md?lesson=harmonic). El movimiento de una masa
unida a un resorte sin rozamiento satisface $\ddot X=-\omega^2 X$. Suelta la masa desde
$X(0)=a$ en reposo. Al cabo de ocho unidades de tiempo su posición es
$X(8)=a\cos(8\omega)$.

1. Antes de calcular las 35 celdas, predice la fila central. ¿Qué ocurre si
   cambias el signo de $a$? Pulsa **Reanudar mapa** y comprueba tu predicción.
2. Elige $\omega=1$ y $a=1$. La trayectoria ha dado una vuelta completa
   en el plano de fases y ha empezado la siguiente. Lee la posición final y el error
   absoluto. Compara los resultados con la fila de $a=1/2$.
3. Recorre una fila con las flechas. Un desplazamiento final pequeño
   puede coincidir con un paso por cero. Examina la trayectoria completa
   antes de sacar conclusiones sobre el amortiguamiento.

## Compara excitación e inhibición

[Abre el mapa de Wilson y Cowan](mapas-de-parametros.md?lesson=wilson_cowan).
Cada ensayo empieza en $U=0.27$, $V=0.25$. La zona sombreada corresponde
a las primeras 64 unidades de tiempo. Cada celda muestra el mayor valor
muestreado de la actividad excitadora $U$ para $64\le t\le128$, con
ambos extremos incluidos. El círculo señala la primera muestra de ese
valor en el intervalo. Varios picos casi iguales pueden redondearse al
mismo número al guardarlos.

1. Compara las columnas −3, 0 y 3 de la fila central. Corresponden a
   estímulos de $-3/32$, $0$ y $3/32$ con sesgo nulo. ¿Qué trayectorias
   siguen oscilando durante el intervalo observado?
2. Mantén fijo el estímulo y aumenta el sesgo inhibidor subiendo una fila
   cada vez. Compara el máximo y la forma de la trayectoria.
3. Con sesgo nulo [localiza el punto de Hopf con AUTO](bifurcaciones.md?lesson=wilson_cowan).
   Un máximo en un intervalo finito no demuestra la estabilidad ni la
   existencia de una órbita periódica. Examina el retrato de fases en
   la [práctica sobre poblaciones](neurociencia.md#donde-deja-de-cambiar-cada-poblacion).

## Guarda los resultados

- **Modelo de la celda** descarga las coordenadas elegidas y los ajustes
  de integración. [Abre el archivo local](laboratorio.md), aplica sus
  ajustes y simula para recuperar ambas variables.
- **Exportar CSV** incluye las 35 celdas en orden de cálculo. La primera
  coordenada varía más rápido. Si falta una medida, consulta el estado de la celda.
  **Cancelar** conserva los ensayos terminados. Las demás celdas quedan
  sin calcular. Un fallo o una trayectoria incompleta detienen el
  estudio en las coordenadas del ensayo afectado.
- **Guardar mapa** conserva modelo, ajustes, identificador del motor,
  selección y diagnósticos. Al reabrir el mapa se comprueba que el motor
  WebAssembly sea el mismo y se repiten los ensayos ya intentados.
  Solo se reanuda una interrupción verificada. Un fallo o un ensayo sin
  resolver exigen empezar de nuevo.
- **Descargar programa en Python** requiere una versión de XPP Lab con
  [`run_grid`](python/simulation.md). El programa repite los ensayos
  medidos, comprueba cada celda e imprime la ruta del archivo nativo
  para [el escritorio](reference/study.md) y MCP. Un mapa parcial
  genera un estudio nativo parcial, limitado al número de ensayos medidos.
  El JSON del navegador conserva el motivo original de la parada.

[Videoteca](videoteca.md#study-wilson-cowan) ·
[Strange Lab en YouTube](https://www.youtube.com/channel/UCnzxBLkkjnatAy6deQ9wr2Q)
