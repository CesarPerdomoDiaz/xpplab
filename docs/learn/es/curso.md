# Aprende con doce experimentos

Elige una predicción para ver el razonamiento. Después compruébala en XPP Lab.
Anota tu predicción inicial y una medida, aunque no coincidan. Reserva entre
20 y 30 minutos por módulo. Puedes responder sin instalar nada.

- **¿Empiezas con las ecuaciones?** Primero estudia [estados y tasas](#start). Basta con leer una gráfica y multiplicar.
- **¿Sabes derivar?** Prueba con [retratos de fases](#plane) y sigue con [bifurcaciones y ciclos](#changes). Los valores propios te ayudarán en el módulo 7.
- **¿Quieres investigar?** Estudia [caos, sincronización y memoria](#advanced). Para abrir los últimos modelos, usa la [aplicación de escritorio](instalacion.md).

[Glosario breve](#glossary) · [Práctica para imprimir](#assignment) · [Guía docente](#teaching) · [Todas las prácticas](practicas.md)

<link rel="stylesheet" href="../../files/course.css">

<section class="course-progress" hidden aria-label="Progreso en las predicciones">
  <strong id="course-count"></strong>
  <progress aria-labelledby="course-count"></progress>
  <a data-resume></a>
  <label><input type="checkbox"> Recordar el progreso en este dispositivo</label>
  <button type="button" data-clear>Borrar progreso</button>
  <p>Solo se guardan los números de las preguntas resueltas, comunes a los dos idiomas. Desmarca la casilla para eliminar la copia guardada.</p>
  <p role="status"></p>
</section>

## Estados y tasas { #start }

### 1. Estado y parámetros { #module-1 }

Una población sigue la ecuación $\dot x=0{,}5x(1-x/3)$. Parte de 4, por encima de la capacidad de carga de 3.
**¿En qué sentido se mueve la curva al principio?**{ #q1 }

<div class="course-choices" role="group" aria-labelledby="q1">
  <details><summary>Sube</summary><p>Revisa tu predicción. Cuando la población supera 3, el coeficiente positivo multiplica a un factor negativo.</p></details>
  <details data-correct><summary>Baja</summary><p>Correcto. En 4, la tasa de cambio es −2/3. El estado cambia y la capacidad de carga permanece fija.</p></details>
  <details><summary>Se mantiene horizontal</summary><p>Revisa tu predicción. La tasa se anula en 0 y en 3. La población inicial puede superar la capacidad de carga.</p></details>
</div>

**Compruébalo.** Abre [tu primera simulación](primera-simulacion.md). Compara las poblaciones iniciales 1 y 4 con la misma tasa de crecimiento. Exporta los dos CSV e identifica el estado y el parámetro.

### 2. Tasas de cambio { #module-2 }

Una membrana pasiva obedece a $10\dot v=5-v$ y parte de un voltaje nulo. Cada diez unidades de tiempo, la distancia al equilibrio se divide por $e$.
**¿Cuánto vale el voltaje en el instante 10?**{ #q2 }

<div class="course-choices" role="group" aria-labelledby="q2">
  <details><summary>Unos 1,84</summary><p>Revisa tu predicción. Ese valor es la distancia que queda hasta el equilibrio, 5/e. Réstalo del voltaje de equilibrio.</p></details>
  <details><summary>Exactamente 5</summary><p>Revisa tu predicción. En 5 la tasa de cambio se anula. Si el voltaje parte de cero, se acerca a 5 poco a poco.</p></details>
  <details data-correct><summary>Unos 3,16</summary><p>Correcto. 5 × (1 − 1/e) equivale a cerca del 63 % del voltaje final. A medida que se acerca al equilibrio, el voltaje sube más despacio.</p></details>
</div>

**Compruébalo.** Simula [la membrana pasiva](neurociencia.md#1-la-membrana-pasiva) con los parámetros iniciales. Duplica la constante de tiempo de 10 a 20. ¿Cuándo alcanza la segunda curva el mismo voltaje?

### 3. Equilibrios y estabilidad { #module-3 }

La población de peces de un lago sigue la ecuación $\dot x=x(1-x)-h$ con cuota de pesca $h=0{,}21$. En $x=0{,}30$ está en equilibrio. Tras una tormenta queda en $0{,}29$.
**¿Qué sucede a continuación?**{ #q3 }

<div class="course-choices" role="group" aria-labelledby="q3">
  <details data-correct><summary>Disminuye</summary><p>Correcto. El crecimiento es de 0,2059, inferior a la cuota. Una pequeña caída aleja aún más a la población del equilibrio inferior.</p></details>
  <details><summary>Vuelve a 0,30</summary><p>Revisa tu predicción. Un equilibrio puede repeler a las trayectorias cercanas. Compara 0,29 × 0,71 con la cuota.</p></details>
  <details><summary>Se mantiene en 0,29</summary><p>Revisa tu predicción. Solo 0,30 y 0,70 equilibran las capturas. Sustituye 0,29 en la ecuación.</p></details>
</div>

**Compruébalo.** Fija [la cuota de pesca](explora.md#experiment) en 0,21. Compara las poblaciones iniciales 0,29 y 0,31. Deja de interpretar el modelo cuando la población llegue a cero.

## Retratos de fases { #plane }

Prueba el [laboratorio de métodos numéricos](metodos.md#experiment) para ver cómo un método de integración puede producir oscilaciones aunque el objeto se enfríe de forma continua.

### 4. Sistemas lineales y amortiguamiento { #module-4 }

Suelta desde el reposo una masa unida a un resorte con amortiguamiento crítico. Parte de $x=1$ y su posición es $x(t)=(1+t)e^{-t}$.
**¿Pasará al otro lado del centro para algún tiempo positivo?**{ #q4 }

<div class="course-choices" role="group" aria-labelledby="q4">
  <details data-correct><summary>No, se acerca por la derecha</summary><p>Correcto. Ambos factores siguen siendo positivos. La velocidad es −t exp(−t), de modo que la masa se acerca al centro.</p></details>
  <details><summary>Sí, en el instante 1</summary><p>Revisa tu predicción. En ese instante la posición es 2/e. Fíjate en el signo de cada factor.</p></details>
  <details><summary>Se queda quieta</summary><p>Revisa tu predicción. El reposo solo fija la velocidad inicial. El resorte ejerce una fuerza desde el principio.</p></details>
</div>

**Compruébalo.** Prueba con [el resorte](amortiguamiento.md#experiment) y un amortiguamiento relativo de 1. Lee la posición y la velocidad en el instante 4 y compáralas con el CSV. Después [mide el error de integración](convergencia-numerica.md) con la versión de desarrollo del paquete.

### 5. Dirección en el plano de fases { #module-5 }

Las presas y los depredadores siguen las ecuaciones $\dot x=x(1-y)$ e $\dot y=y(x-1)$. Representa las presas en el eje horizontal y los depredadores en el vertical.
**¿Hacia dónde apunta el vector en x = 1,5 e y = 1?**{ #q5 }

<div class="course-choices" role="group" aria-labelledby="q5">
  <details><summary>A la derecha</summary><p>Revisa tu predicción. Cuando y = 1, la población de presas tiene tasa de cambio nula. Examina también a los depredadores.</p></details>
  <details><summary>Es nulo</summary><p>Revisa tu predicción. Si una derivada se anula, el estado está sobre una nulclina. En un equilibrio se anulan ambas.</p></details>
  <details data-correct><summary>Hacia arriba</summary><p>Correcto. La componente horizontal de la velocidad es nula y la vertical vale 0,5. La tangente a la trayectoria es vertical.</p></details>
</div>

**Compruébalo.** Sigue [el ejemplo de Lotka–Volterra](ecologia.md#ejemplo-2-el-centro-de-lotka-volterra). Dibuja las dos nulclinas del cuadrante positivo y marca el primer giro. Repite desde x = 1 e y = 1,5 y explica la nueva dirección.

### 6. Cuencas de atracción { #module-6 }

En $\dot x=x-x^3$ hay equilibrios en −1, 0 y 1. Parte de −0,10.
**¿A qué equilibrio se acerca la solución?**{ #q6 }

<div class="course-choices" role="group" aria-labelledby="q6">
  <details><summary>0</summary><p>Revisa tu predicción. El equilibrio más cercano puede repeler. Calcula la derivada en −0,10.</p></details>
  <details data-correct><summary>−1</summary><p>Correcto. Entre −1 y 0 la derivada es negativa. La solución se desplaza a la izquierda sin atravesar −1.</p></details>
  <details><summary>1</summary><p>Revisa tu predicción. Para llegar a 1, la trayectoria tendría que cruzar otra solución, la que permanece en cero.</p></details>
</div>

**Compruébalo.** Compara estados iniciales opuestos en [el experimento con dos atractores](horquilla.md#experiment). Después parte de cero. Dibuja la frontera que separa ambas cuencas.

## Bifurcaciones y ciclos { #changes }

### 7. Bifurcaciones { #module-7 }

Una cuenta se mueve por un aro giratorio con rozamiento. Cerca del punto inferior, el polinomio característico es $\lambda^2+c\lambda+1-s$ con $c>0$. Aumenta el parámetro de giro $s$ de 0,5 a 2.
**¿Qué ocurre con el equilibrio inferior?**{ #q7 }

<div class="course-choices" role="group" aria-labelledby="q7">
  <details data-correct><summary>Se convierte en un punto de silla</summary><p>Correcto. Cuando s = 2, las raíces tienen signos opuestos. El equilibrio inferior persiste y en la bifurcación de horquilla surgen dos posiciones atractoras.</p></details>
  <details><summary>Desaparece</summary><p>Revisa tu predicción. Si sueltas la cuenta exactamente en el punto inferior y en reposo, se queda allí. Prueba con puntos cercanos.</p></details>
  <details><summary>Sigue atrayendo</summary><p>Revisa tu predicción. El rozamiento positivo por sí solo no basta. Fíjate en el producto de las dos raíces, 1 − s.</p></details>
</div>

**Compruébalo.** Simula [el aro](aro.md) con ángulos iniciales −0,1, 0 y 0,1. Compara el diagrama con [el pliegue](explora.md), [el cruce transcrítico](epidemias.md) y [un punto de Hopf](bifurcaciones.md?lesson=planar). Señala dónde continúa cada rama de equilibrios.

### 8. Ciclos límite { #module-8 }

Dos trayectorias se acercan a la misma curva cerrada. Dos cruces ascendentes consecutivos ocurren en 47,52 y 60,89 en una simulación y en 52,25 y 65,62 en la otra.
**¿Qué periodo sugieren ambas simulaciones?**{ #q8 }

<div class="course-choices" role="group" aria-labelledby="q8">
  <details><summary>4,73</summary><p>Revisa tu predicción. Has restado tiempos de simulaciones distintas. Obtienes la diferencia temporal entre esos cruces.</p></details>
  <details><summary>26,74</summary><p>Revisa tu predicción. Ese tiempo abarca dos vueltas. Aquí, dos cruces consecutivos en el mismo sentido delimitan una vuelta.</p></details>
  <details data-correct><summary>13,37</summary><p>Correcto. Resta los dos tiempos dentro de cada simulación. Las trayectorias pueden tener el mismo periodo y fases distintas.</p></details>
</div>

**Compruébalo.** Repite [el experimento del oscilador que acompaña al vídeo](curso-en-video.md#part-4). Marca dos retornos sucesivos en cada CSV. Estudia con [el ejemplo plano de AUTO](bifurcaciones.md?lesson=planar) cómo comprobar la atracción local con un multiplicador de Floquet transversal.

### 9. Mapas discretos { #module-9 }

En el mapa logístico $x_{n+1}=r x_n(1-x_n)$ la pendiente en el punto fijo distinto de cero vale $2-r$. Fija $r=3{,}2$ y parte muy cerca de ese punto, sin coincidir con él.
**¿Cómo cambian los pequeños errores al principio?**{ #q9 }

<div class="course-choices" role="group" aria-labelledby="q9">
  <details><summary>Alternan de signo y disminuyen</summary><p>Revisa tu predicción. La pendiente negativa invierte el signo. Para que haya contracción lineal, su valor absoluto debe ser menor que uno.</p></details>
  <details data-correct><summary>Alternan de signo y crecen</summary><p>Correcto. La pendiente vale −1,2. Invierte el signo y al principio multiplica la magnitud por un factor cercano a 1,2 en cada paso.</p></details>
  <details><summary>Crecen hacia un solo lado</summary><p>Revisa tu predicción. Anota las diferencias con respecto al punto fijo con su signo. Al principio, cada paso las multiplica por un número negativo.</p></details>
</div>

**Compruébalo.** Parte de 0,688 en [el diagrama de telaraña](mapas.md). Compara los ocho primeros pasos con ocho próximos a la iteración 90. ¿Por qué deja de funcionar la aproximación lineal local?

## Caos, sincronización y memoria { #advanced }

### 10. Sensibilidad y caos { #module-10 }

Dos trayectorias de Lorenz comienzan a una distancia de 0,00001. En el instante 20 la distancia es de unos 0,011.
**¿Qué se desprende de esta observación?**{ #q10 }

<div class="course-choices" role="group" aria-labelledby="q10">
  <details><summary>Se ha demostrado que hay caos</summary><p>Revisa tu predicción. Dos trayectorias pueden separarse incluso cerca de un equilibrio inestable sencillo. Hace falta más información.</p></details>
  <details data-correct><summary>La distancia es unas 1100 veces mayor</summary><p>Correcto. El cociente compara dos distancias medidas. Describe este par de trayectorias en un intervalo finito.</p></details>
  <details><summary>El integrador ha fallado</summary><p>Revisa tu predicción. Una dinámica sensible puede amplificar la diferencia inicial. Reduce el paso antes de atribuir la separación al error numérico.</p></details>
</div>

**Compruébalo.** Repite [el experimento de Lorenz](lorenz.md) con la mitad del paso. Compara las distancias en los mismos instantes. Relaciona el resultado con [el vídeo del péndulo doble](curso-en-video.md#part-1).

### 11. Sincronización { #module-11 }

En dos relojes débilmente acoplados, el desfase satisface $\dot\delta=0{,}036-2\kappa\sin\delta$. Empieza con un acoplamiento $\kappa=0{,}015$.
**¿Puede estabilizarse el desfase en un valor constante?**{ #q11 }

<div class="course-choices" role="group" aria-labelledby="q11">
  <details data-correct><summary>No, sigue variando</summary><p>Correcto. La deriva es al menos de 0,006. En esta ecuación de fase puede haber un desfase constante estable si el acoplamiento supera 0,018.</p></details>
  <details><summary>Sí, en cero</summary><p>Revisa tu predicción. En cero se anula el término de acoplamiento y queda una deriva de 0,036.</p></details>
  <details><summary>Sí, en un cuarto de vuelta</summary><p>Revisa tu predicción. Incluso con el seno en su máximo, la corrección solo alcanza 0,030. Réstala de 0,036.</p></details>
</div>

**Compruébalo.** Varía el acoplamiento en [el experimento de fase](fase.md#cuando-los-relojes-tienen-frecuencias-distintas). Compara 0,015 y 0,020 con una diferencia de frecuencias de 0,036. Distingue un desfase constante de la coincidencia de fases.

### 12. Retardo, ruido y espacio { #module-12 }

Una ecuación con retardo utiliza el valor $x(t-17)$ para calcular la tasa de cambio actual. Sabes que $x(0)=1{,}2$.
**¿Qué dato permite evaluar el término retardado durante las 17 primeras unidades de tiempo?**{ #q12 }

<div class="course-choices" role="group" aria-labelledby="q12">
  <details><summary>Solo el valor inicial</summary><p>Revisa tu predicción. Dos historias pueden coincidir en cero y diferir en −17, por lo que pueden dar tasas iniciales distintas.</p></details>
  <details><summary>Un paso de tiempo menor</summary><p>Revisa tu predicción. Reducir el paso permite tomar más muestras. Los valores del pasado siguen haciendo falta.</p></details>
  <details data-correct><summary>La historia de −17 a 0</summary><p>Correcto. Cuando el tiempo va de 0 a 17, el argumento retardado recorre el intervalo de −17 a 0. Una historia constante es una posibilidad.</p></details>
</div>

**Compruébalo.** Abre [Mackey–Glass](../../gallery/models/mackey_glass.ode){ download="mackey_glass.ode" } en la [aplicación de escritorio](instalacion.md). Localiza la historia. Compara los datos necesarios para [un proceso con ruido](../../gallery/models/ornstein_uhlenbeck.ode){ download="ornstein_uhlenbeck.ode" } y para [la difusión de calor](../../gallery/models/heat.ode){ download="heat.ode" }. ¿En qué caso necesitas repetir las simulaciones y en cuál debes especificar un perfil espacial?

## Glosario breve { #glossary }

??? question "¿Estado o parámetro?"
    El estado describe el sistema en un instante. Un parámetro interviene en la regla que determina cómo cambia.
    En el [módulo 1](#module-1), la población es el estado y la capacidad de carga es un parámetro.

??? question "¿Equilibrio o atractor?"
    En un equilibrio se anulan todas las tasas de cambio. Un atractor atrae a las trayectorias cercanas.
    Un equilibrio puede repeler, como en el [módulo 3](#module-3). En un ciclo atractor el movimiento continúa, como en el [módulo 8](#module-8).

??? question "¿Flujo o mapa?"
    En un flujo el tiempo es continuo. Un mapa avanza por pasos.
    En el [mapa](#module-9), compara el valor absoluto de la pendiente con uno.
    En el [flujo lineal](#module-4), compara las partes reales de los valores propios con cero.

Consulta otros términos en el [glosario matemático](glossary.md).

<div class="course-sheet" markdown>

## Práctica · A ambos lados de un umbral { #assignment }

<button type="button" class="md-button" data-sheet hidden>Imprimir solo la ficha</button>

**Nombre** ____________________ **Fecha** ____________ **Duración** 30 minutos

Abre [el experimento de pesca](explora.md#experiment) en XPP Lab.
Mantén la cuota en 0,21. La población sigue la ecuación $\dot x=x(1-x)-0{,}21$.
Anota la población inicial, el método, el paso y el tiempo final de cada simulación.

1. Antes de simular, calcula el signo de la tasa de cambio inicial en cada caso.
2. [Descarga fish.ode](../worked/fish/fish.ode){ download="fish.ode" } y ábrelo en el [laboratorio de simulación](laboratorio.md).
   Fija `par h=0.21`, sustituye `total=60` por `total=5` y cambia la línea `init` en cada caso.
   Inspecciona el modelo, aplica los ajustes del archivo y simula. Guarda los CSV por separado.
   Anota el valor en el instante 5 o explica por qué se detuvo antes la simulación.
3. Dibuja las dos curvas sobre los mismos ejes. Señala ambos equilibrios y explica
   cómo cambia el resultado por una diferencia de 0,02. Indica dónde pierde sentido físico el modelo.
4. Intercambia los archivos con otra persona. ¿Puede reproducir los signos y valores con tus ajustes?

| Población inicial | Signo previsto | Población en el instante 5 | Archivo CSV |
| --- | --- | --- | --- |
| 0,29 | | | |
| 0,31 | | | |

**Entrega** la tabla, ambos CSV, los ajustes del modelo y el dibujo con anotaciones.

</div>

## Guía docente { #teaching }

Dedica cinco minutos a las predicciones individuales, quince a simular en
parejas y diez a explicar y reproducir los resultados. Pide a cada pareja que intercambie los papeles en la
segunda simulación. Si una simulación se detiene antes de tiempo, valora la explicación documentada.

??? success "Solución y criterios de evaluación · 10 puntos"
    Asigna 2 puntos por las tasas iniciales, −0,0041 y +0,0039.
    Asigna 3 por los ajustes reproducibles, los dos CSV y las lecturas próximas a 0,212 y 0,364
    en el instante 5. Asigna 3 por el dibujo y el análisis de signos a ambos lados de
    0,30, que repele, y 0,70, que atrae. Asigna 2 por identificar el cero
    como límite físico y explicar el resultado de la comprobación independiente.

    Quien predice que ambas poblaciones se recuperan quizá esté comparando la cuota
    con el crecimiento máximo de 0,25. Pídele que calcule el crecimiento en cada estado inicial.
    Para ampliar la práctica, fija la población en 0,30 y varía la cuota.

Continúa con [la secuencia para el aula](practicas.md#una-secuencia-para-el-aula)
o con [los cuatro experimentos en vídeo](curso-en-video.md).

<script type="module" src="../../files/course.mjs"></script>
