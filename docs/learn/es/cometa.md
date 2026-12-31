# El vuelo de una cometa sujeta por un cable

¿Basta con que exista un equilibrio para que la cometa se mantenga en
vuelo? Una cometa plana sujeta por un único cable permite investigar esa
pregunta con dos ecuaciones. Para que haya vuelo estacionario, el viento
debe alcanzar una velocidad mínima. La estabilidad local exige superar otro
umbral, donde se produce una bifurcación de Hopf. Las órbitas periódicas
que nacen allí son inestables y delimitan las perturbaciones que el vuelo
puede tolerar.
También hay límites físicos. La cometa debe permanecer por encima del
suelo y el cable puede tirar, pero no empujar.

En nueve etapas vas a seguir los equilibrios, sus autovalores, las
órbitas y los multiplicadores de Floquet. Medirás la tensión, trazarás
variedades invariantes y estudiarás en qué condiciones la cometa recupera
el vuelo. También verás cómo cambia la velocidad mínima del viento al
variar el tamaño de la cometa. Al final se
explica cómo guardar las [figuras para un informe](#figuras-para-un-informe).

La teoría sigue *Mecánica analítica* de F. J. Sanz Recio y G. Sánchez
Arriaga [MA]. Consulta los recuadros 1.10 (modelo de Lagrange, págs.
14–20), 6.5 (forma adimensional, pág. 120), 8.11 (volumen en el espacio
de estados, págs. 203–204), 8.15 (equilibrios, págs. 209–210), 8.16
(estabilidad, págs. 211–217) y 9.6 (cuenca de atracción, pág. 241).
Los ejemplos 5, 6 y 8 del capítulo 9 tratan la bifurcación de Hopf y las
órbitas periódicas (págs. 226–230). Los coeficientes aerodinámicos del
libro son algo distintos. Las cifras de esta práctica corresponden al
modelo de abajo. Repasa antes la [teoría de los sistemas mecánicos](mecanica.md#teoria-de-los-sistemas-mecanicos).

## El modelo

<!-- worked comparison: kite -->

Descarga `kite.ode` y el cuaderno desde la comparación. Ejecuta los
fragmentos de Python en orden, en la carpeta del modelo. El cuaderno
lleva instrucciones en español y genera las mismas figuras que el
original en inglés. En sus ejes, *wind velocity* es la velocidad del
viento, *elevation* la elevación y *tether tension* la tensión del cable.

**Geometría.** La cometa se mueve en el plano vertical que contiene
la dirección del viento. Un cable recto de longitud fija $L$ anclado al
suelo obliga a la cometa a describir una circunferencia. El ángulo de
elevación $\Gamma$ se mide desde la horizontal. La brida mantiene la
cuerda aerodinámica de la cometa perpendicular al cable. El ángulo
$\Gamma$ determina también la orientación y solo queda un grado de
libertad [MA, recuadro 1.10 (1/5), pág. 14]. La ligadura $R=L$ es
holónoma. Al tomar $\Gamma$ como coordenada generalizada, la tensión
no realiza trabajo virtual y desaparece de la ecuación de Lagrange
[MA, recuadro 1.10, págs. 17 y 19].

**Lagrangiano.** Con la masa $m$ concentrada en la cometa, la energía
cinética es $mL^2\dot\Gamma^2/2$ y el potencial gravitatorio es
$mgL\sin\Gamma$. La fuerza aerodinámica entra en la ecuación mediante
la fuerza generalizada
$Q_\Gamma=L(\mathbf F_A\cdot\mathbf u_\Gamma)$, la proyección en la
dirección de aumento de $\Gamma$ multiplicada por el brazo $L$
[MA, recuadro 1.10 (3/5), pág. 18]. Para
$\mathcal L=mL^2\dot\Gamma^2/2-mgL\sin\Gamma$, la ecuación
$d(\partial\mathcal L/\partial\dot\Gamma)/dt-\partial\mathcal L/\partial\Gamma=Q_\Gamma$
da

$$
mL^2\ddot\Gamma=-mgL\cos\Gamma+LF_{A,\Gamma}.
$$

**Aerodinámica.** La velocidad relativa del aire se obtiene restando a
la del viento la de la cometa. Con la convención del modelo, usa
$u=L\dot\Gamma+V_W\sin\Gamma$ y $w=V_W\cos\Gamma$. El ángulo de ataque
es $\alpha=\operatorname{atan2}(w,u)$ y la presión dinámica
$q=\rho(u^2+w^2)/2$. Para una cometa plana tomamos
$C_L=C_{L,\max}\sin2\alpha$ y la polar de resistencia
$C_D=C_{D0}+kC_L^2$. La sustentación es perpendicular al viento relativo
y la resistencia es paralela a él. Las componentes que usa el modelo son

$$
\begin{aligned}
F_{A,\Gamma}&=qS(C_L\sin\alpha-C_D\cos\alpha),\\
F_{A,R}&=-qS(C_L\cos\alpha+C_D\sin\alpha).
\end{aligned}
$$

**Tensión.** Al relajar la ligadura y tomar $R$ como segunda coordenada,
la ecuación radial permite calcular la tensión $T$ como multiplicador de
la ligadura [MA, recuadro 1.10 (5/5), pág. 20]. Con longitud fija,

$$
T=mL\dot\Gamma^2-mg\sin\Gamma-F_{A,R}.
$$

La hipótesis de cable tenso requiere $T>0$.

**Variables adimensionales.** Mide el tiempo en unidades de
$\sqrt{L/g}$, unos 3.19 s para un cable de 100 m [MA, recuadro 6.5,
pág. 120]. Define $\tau=t\sqrt{g/L}$,
$\tilde V_W=V_W/\sqrt{gL}$ y $\Lambda=\rho SL/(2m)$. Con
$'=d/d\tau$ resulta

$$
\begin{aligned}
\Gamma''&=-\cos\Gamma+\Lambda\tilde V_A(C_Lw_A-C_Du_A),\\
\frac{T}{mg}&=(\Gamma')^2-\sin\Gamma+\Lambda\tilde V_A(C_Lu_A+C_Dw_A),\\
u_A&=\Gamma'+\tilde V_W\sin\Gamma,\qquad
w_A=\tilde V_W\cos\Gamma,\\
\tilde V_A&=\sqrt{u_A^2+w_A^2}.
\end{aligned}
$$

El estado es $(\Gamma,\Gamma')$. Toma $L=100\ \mathrm m$,
$m=1\ \mathrm{kg}$, $S=4\ \mathrm{m^2}$, $\rho=1.225\ \mathrm{kg/m^3}$,
$C_{L,\max}=1.2$, $C_{D0}=0.06$ y $k=0.12$. Así, $\Lambda=245$.

Si $\Gamma''=f(\Gamma,\Gamma')$, la divergencia del flujo es
$\partial f/\partial\Gamma'$. Las fuerzas aerodinámicas dependen de la
velocidad, por lo que la divergencia no es idénticamente nula. Las áreas
del plano de fases pueden crecer o contraerse [MA, recuadro 8.11,
págs. 203–204]. Esta dinámica permite equilibrios atractores y ciclos
límite.

En el archivo, `gam` es $\Gamma$ en radianes y `om` es $\Gamma'$.
El viento `VW` se introduce en m/s. La conversión a unidades
adimensionales se hace en el modelo. Las columnas auxiliares `deg` y
`tens` guardan la elevación en grados y $T/(mg)$. Con `stop=1`, tres
eventos detienen la simulación al llegar al suelo, pasar por la
vertical o destensarse el cable. Con el valor predeterminado `stop=0`,
las ecuaciones siguen integrándose más allá de esos límites. Distingue
la prolongación matemática del vuelo físicamente admisible.

<!-- lesson block: kite.ode -->

XPPAUT trata igual las mayúsculas y las minúsculas. La letra `g` ya
representa la gravedad, así que no uses `G` para la elevación. La letra
`T` está reservada al tiempo.

<!-- lesson block: python -->

Con `m.evaluate` puedes obtener todas las columnas, incluida la tensión,
en un estado concreto sin integrar la trayectoria.

## 1. Vuelo estacionario

Un equilibrio satisface $\Gamma'=\Gamma''=0$. En reposo,
$\alpha=\pi/2-\Gamma$ y $C_L=C_{L,\max}\sin2\Gamma$. Busca los ceros
del residuo

$$
F(\Gamma)=-\cos\Gamma+\Lambda\tilde V_W^2
(C_L\cos\Gamma-C_D\sin\Gamma).
$$

Con viento fuerte hay dos ceros positivos, uno de vuelo bajo y otro de
vuelo alto. Al debilitarse el viento se acercan y desaparecen juntos.
Por debajo de ese umbral no hay vuelo estacionario [MA, recuadro 8.15,
págs. 209–210]. Existe también una solución bajo el horizonte. Representa
la cometa colgante en la prolongación matemática de las ecuaciones.

**Estabilidad.** Calcula la matriz jacobiana en el equilibrio

$$
J=\begin{pmatrix}0&1\\\Psi&\Delta\end{pmatrix},
\qquad \Delta=\frac{\partial f}{\partial\Gamma'},
\qquad \Psi=\frac{\partial f}{\partial\Gamma}.
$$

El término $\Delta$ recoge el efecto del amortiguamiento aerodinámico.
El término $\Psi$ es el opuesto del coeficiente restaurador. Los autovalores
satisfacen $\lambda^2-\Delta\lambda-\Psi=0$. Para $\Psi>0$ hay un
punto de silla. Para $\Psi<0$ el signo de $\Delta$ determina la
estabilidad y el de $\Delta^2+4\Psi$ distingue nodos de focos
[MA, recuadro 8.16, págs. 211–214 y recuadro 8.6, pág. 197].

**En el escritorio.** Abre `kite.ode`. En **Workspace > Parameters**
fija `VW=2.5`. En **Workspace > Initial values** prueba `gam=0.3`
y después `gam=1.1` con `om=0`. Pulsa **Equilibrium** en cada caso.
La ventana de comandos indica el equilibrio, sus autovalores y su tipo.
El plano de fases lo marca con un punto relleno si es estable.
**All equilibria** busca los equilibrios en la ventana visible.

El residuo es el lado derecho de `om'` en función de `gam` con `om=0`.
Abre **View > Figure** y elige **Add to this panel > Model function of
a variable**. Asigna `OM'` a la ordenada y `GAM` a la abscisa entre
−1.5708 y 1.5708. Cambia `VW` y repite para cada viento. Fija
**x scale** en 57.2958 para convertir los radianes a grados.

**En Python**, prueba varias estimaciones iniciales y dibuja el residuo.

<!-- lesson block: python -->

![El residuo se anula en los equilibrios para cuatro velocidades del viento](../../images/kite/kite-residual.png)

A 1.5 m/s, el único cero entre −90° y 90° es la solución colgante de
−88.13°. A 2.05 m/s hay dos vuelos inestables. El bajo es una silla
y el alto es un nodo inestable. A 2.5 m/s el alto es un foco estable y
a 5 y 8 m/s es un nodo estable. El bajo sigue siendo una silla. Con
viento cada vez mayor, el alto tiende a 79.28°. En ese límite se cumple
$C_L\cos\Gamma=C_D\sin\Gamma$, pues el peso se vuelve despreciable
frente a las fuerzas aerodinámicas.

## 2. Sigue los vuelos en el diagrama de bifurcaciones

Al variar un parámetro se traza una rama de equilibrios. En el pliegue
o bifurcación de silla-nodo (LP) se anula un autovalor real y se unen
las ramas de vuelo alto y bajo. En el punto de Hopf (HB) un par complejo
conjugado cruza el eje imaginario, cambia la estabilidad y nace una rama
de órbitas periódicas [MA, apartado 9.1.1, págs. 223–224]. El pliegue
determina el umbral de existencia y el punto de Hopf el de estabilidad
[MA, cap. 9, ejemplo 5, pág. 226].

**En el escritorio.** Fija `VW=8` y `gam=1.364`, cerca del vuelo alto.
En **Bifurcation**, elige `VW` como parámetro y pulsa **Follow steady
states**. El paso predeterminado del modelo es negativo, de modo que
disminuye el viento. La rama superior desciende desde 8 m/s, cruza
el punto de Hopf y llega al pliegue. La inferior vuelve hacia vientos
mayores. Selecciona cada punto especial en la tabla para ver sus valores.

<!-- lesson block: python -->

El pliegue aparece a 2.0098 m/s y 39.15°. El vuelo de elevación positiva
es localmente estable en la rama alta por encima del punto de Hopf,
a 2.2207 m/s y 55.59°. Allí los autovalores son aproximadamente
$\pm0.908i$. Las pequeñas oscilaciones duran $2\pi/0.908$ unidades
adimensionales, unos 22.08 s.

**Barrido descendente.** ¿Qué ocurre si el viento baja en pasos finitos?
Parte de 8 m/s y 75°. Integra durante 150 s (unas 47 unidades de tiempo)
por valor de viento, disminúyelo en 0.1 m/s y empieza cada simulación
donde terminó la anterior. En **Workspace > Range**, elige `VW` de
8 a 2 con 61 valores. En **Max / min of a variable**, selecciona
`GAM` y descarta el primer tercio. Marca **Start each run where the
last ended** y pulsa **Run range**. Superpón el barrido al diagrama.

<!-- lesson block: python -->

![Ramas de equilibrio y salto del barrido descendente entre 2.5 y 2.4 m/s](../../images/kite/kite-diagram.png)

El vuelo sigue la rama alta hasta 2.5 m/s y cae al bajar a 2.4 m/s,
aunque a esa velocidad todavía hay un vuelo alto estable. El nuevo
ensayo parte del equilibrio anterior, a 62.66°, y el nuevo equilibrio
está cerca de 60.6°. Esa perturbación ya es demasiado grande para
recuperarse. La etapa 5 explica por qué.

## 3. Fuerza restauradora y amortiguamiento en las ramas

Las partes reales de los autovalores determinan el crecimiento o
decaimiento de una perturbación. Las imaginarias dan la frecuencia
angular de la oscilación. Al aumentar el viento en la rama alta, el
equilibrio pasa de nodo inestable a foco inestable. El par cruza el eje
imaginario en el punto de Hopf. Aparecen después un foco estable y un
nodo estable [MA, recuadro 8.16 (4/4), pág. 217, fig. 8.C16c y fig. 9.2,
pág. 225].

**En el escritorio.** En **Figure** elige **Add to this panel >
Bifurcation diagram**. Añade `re1`, `im1`, `re2` e `im2` como
ordenadas. Los autovalores se ordenan de mayor a menor parte real.
Desmarca **XPPAUT's styles** y elige solo los equilibrios. En
**from label** y **to label** indica 1 y 34, desde el inicio de
la rama alta hasta el pliegue en esta ejecución. Comprueba las etiquetas
en la tabla de puntos especiales. Los extremos del cálculo son EP.

<!-- lesson block: python -->

![Partes reales e imaginarias en la rama alta y módulos en la rama baja](../../images/kite/kite-eigenvalues.png)

El vuelo alto es un foco entre unos 2.1 y 3.2 m/s. Los puntos calculados
más próximos a las transiciones están en 2.11 y 3.16 m/s. Una pequeña
perturbación produce oscilaciones que crecen por debajo del punto de
Hopf y se amortiguan por encima. A más de 3.2 m/s, la respuesta vuelve
al equilibrio sin sobrepasarlo en este ensayo. En la rama baja un
autovalor positivo grande indica una fuerte repulsión en una dirección.

## 4. Cerca del punto de Hopf

Comprueba la predicción de los autovalores. Parte de una elevación 0.12°
mayor que la del vuelo alto y velocidad angular cero, primero por debajo
del viento de Hopf y después por encima.

En el escritorio fija `VW=2.2006` y busca el equilibrio alto con
`gam=0.97` y **Equilibrium**. En **Initial values**, suma 0.0021 rad
(0.12°) al ángulo obtenido y fija `om=0`. Elige un tiempo total de 150
unidades adimensionales, pulsa **Run** y representa `DEG` en
**Time Series**. Repite a 2.2306 m/s.

<!-- lesson block: python -->

![La perturbación crece por debajo del punto de Hopf y decae por encima](../../images/kite/kite-hopf-runs.png)

Con `stop=0`, en el primer ensayo las oscilaciones crecen y la solución
matemática llega a −86.33°. La cometa ya habría llegado al suelo. En
el segundo se amortiguan las oscilaciones y la elevación final es 55.94°.

## 5. Las órbitas periódicas

La estabilidad de una órbita periódica se obtiene de sus multiplicadores
de Floquet, los autovalores del mapa que transporta una perturbación
pequeña durante una vuelta. En un sistema autónomo hay un multiplicador
trivial igual a uno. La órbita es asintóticamente estable en sentido
orbital si los demás quedan dentro del círculo unidad [MA, apartado
9.1.2, págs. 226–227].

En una bifurcación de Hopf supercrítica nacen ciclos estables en el lado
del equilibrio inestable. En una subcrítica nacen ciclos inestables en el
lado del equilibrio estable. En esta cometa la bifurcación es
**subcrítica**. La rama periódica aparece hacia vientos más fuertes y el
periodo crece al aproximarse a una órbita homoclínica de periodo infinito
que pasa por la silla inferior [MA, cap. 9, ejemplos 6 y 8, págs. 227–230].
Una órbita inestable que rodea al foco estable delimita su cuenca de
atracción. Si una perturbación la atraviesa, el vuelo no se recupera
[MA, recuadro 9.6, pág. 241].

**En el escritorio.** Selecciona HB en la tabla de puntos especiales.
Fija **Step DS** y **DS max** en 0.002, **Max steps** en 200 y
**Label every** en 1 para conservar cada órbita. Elige **Periodic
orbits from this Hopf point**. El diagrama muestra los máximos y
mínimos de elevación. Cerca del extremo homoclínico, donde el periodo
crece sin límite, pueden aparecer etiquetas BP espurias. Evita
interpretarlas como bifurcaciones adicionales.

En **Add to this panel > Bifurcation diagram** elige `period` o bien
`GAM` con **XPPAUT's styles** para el diagrama de Hopf. Para los
multiplicadores, selecciona `mu1_abs`, `mu1_re` y `mu1_im`.
Representa `mu1_re` en abscisas y `mu1_im` en ordenadas para verlos
en el plano complejo.

<!-- lesson block: python -->

![Máximos y mínimos de las órbitas inestables cerca del punto de Hopf](../../images/kite/kite-hopf.png)

![Multiplicadores de Floquet de las órbitas próximas al punto de Hopf y círculo unidad](../../images/kite/kite-floquet.png)

La primera órbita, a 2.2209 m/s, tiene un periodo de 22.14 s, próximo a
los 22.08 s que predicen los autovalores en el punto de Hopf. Las órbitas
nacen en el lado estable del vuelo alto. En las órbitas calculadas
aparece un multiplicador de módulo superior a uno. Cerca de 2.2207 m/s
el ciclo inestable es pequeño y el vuelo estable se recupera solo de
perturbaciones pequeñas. Al aumentar el viento crece la región encerrada
por el ciclo.

## 6. La tensión en el cable

En un equilibrio la tensión tiene un único valor. Durante un ciclo varía
entre un mínimo y un máximo. Cuando el mínimo es negativo, la solución
matemática requeriría que el cable empujara a la cometa. La órbita deja
de ser un vuelo físicamente posible bajo la hipótesis de cable tenso.

**En el escritorio.** La fuente **Bifurcation diagram** de la ventana
**Figure** acepta cantidades `aux`. Elige `TENS` como ordenada para
representar la tensión en cada equilibrio y el máximo o mínimo a lo largo
de cada órbita. Filtra con `where`. Por ejemplo, el comando
`figure diagram period orbits where TENS min 0 inf` dibuja los periodos
de los ciclos con tensión mínima no negativa.

**En Python**, `m.auto.along("tens", D)` calcula la tensión a lo largo
del diagrama. Al indicar `model=m` la figura puede hacerlo directamente.

<!-- lesson block: python -->

![Periodo según el viento para ciclos con cable tenso y ciclos que requieren perder tensión](../../images/kite/kite-period.png)

![Tensión normalizada en los equilibrios y extremos de tensión en las órbitas](../../images/kite/kite-tension.png)

En las primeras órbitas la tensión oscila entre 4.02 y 4.99 N.
La diferencia crece con la amplitud hasta que el mínimo llega a cero
cerca de 2.246 m/s. Las órbitas calculadas a 2.2458 y 2.2462 m/s acotan
el cruce. A partir de ahí el cable tendría que empujar durante parte del
ciclo. En el vuelo estacionario estable el cable permanece tenso y a
8 m/s soporta 67.16 N.

## 7. Las variedades invariantes del punto de silla

El vuelo bajo es un punto de silla con un autovalor positivo y otro
negativo. Las dos ramas de su variedad inestable salen en la dirección
del autovector inestable y muestran hacia dónde se desvía la cometa.
Una trayectoria que conecta dos equilibrios distintos es
*heteroclínica*. Si regresa al mismo equilibrio, es *homoclínica*
[MA, apartado 9.1.3, págs. 228–229].

**En el escritorio.** Abre **Workspace > Many runs > Shoot from an
equilibrium**. A 2.5 m/s, introduce `gam=0.3` cerca del punto de silla,
una separación inicial de `1e-5` y un tiempo de 55. Elige las direcciones
inestables y pulsa **Shoot**. En el plano de fases, los colores distinguen
las direcciones. A 2.05 m/s, repite también desde el vuelo alto con
`gam=0.8`. Es un nodo inestable y se siguen sus dos direcciones reales.

<!-- lesson block: python -->

![Dos ramas de la variedad inestable del vuelo bajo a 2.5 m/s](../../images/kite/kite-manifolds.png)

A 2.5 y 5 m/s, una rama sube al vuelo alto. Es una conexión heteroclínica
desde la silla hasta el vuelo estable. A 2.5 m/s hay un pequeño sobrepaso
al acercarse al foco. A 5 m/s se llega al nodo sin sobrepasarlo. La otra
rama cruza el suelo en el modelo matemático y tiende al estado colgante.
A 2.05 m/s, las trayectorias que salen de ambos vuelos caen. No hay un
vuelo estable al que puedan acercarse.

## 8. Qué vuelos se recuperan

La estabilidad local describe perturbaciones pequeñas. Para estudiar
perturbaciones grandes, toma muchas condiciones iniciales y registra
cómo termina cada integración. El vuelo deja de ser admisible al llegar
al suelo, atravesar la vertical o perder tensión. El muestreo permite
estimar qué parte del conjunto inicial se mantiene en vuelo durante
el intervalo observado.

**En el escritorio.** Fija `stop=1` y un tiempo total de $150/\sqrt{L/g}$
unidades adimensionales, equivalente a 150 s. En **Workspace > Many
runs** elige 100 simulaciones y semilla 1. Usa `gam` de 0 a 1.5708 y
`om` de −1.277 a 1.277, equivalentes a ±0.4 rad/s. En **keep where**,
limita `TENS` de 0 a `inf` para partir con tensión no negativa. Pulsa
**Run them**. La barra de estado muestra los recuentos y los colores
del plano de fases indican cómo terminó cada trayectoria.

<!-- lesson block: python -->

![Cien condiciones iniciales con tensión no negativa a 8 m/s, clasificadas por el evento final](../../images/kite/kite-starts.png)

| Viento (m/s) | Sin evento (0) | Suelo (1) | Vertical (2) | Cable sin tensión (3) |
| ---: | ---: | ---: | ---: | ---: |
| 2.1 | 0 | 51 | 0 | 49 |
| 2.23 | 0 | 50 | 0 | 50 |
| 8 | 51 | 47 | 0 | 2 |

A 2.1 m/s no hay vuelo estable. A 2.23 m/s sí lo hay, pero la órbita
inestable que lo rodea es tan pequeña que ninguno de los cien estados
muestreados cae dentro. A 8 m/s, cerca de la mitad se mantienen en
vuelo y se acercan al equilibrio superior. El código 0 indica que se
alcanzó el final solicitado sin los tres eventos. Para comprobar la
convergencia al equilibrio, examina además la trayectoria.

## 9. El viento mínimo para el vuelo estable

Continúa el propio punto de Hopf en dos parámetros. Al elegir el viento
y $\Lambda=\rho SL/(2m)$, AUTO traza la curva que delimita el vuelo
localmente estable.

En **Bifurcation**, elige `lam` en **2nd param.**, selecciona HB y pulsa
**Two-parameter curve of Hopf points**. En la pestaña **Two parameters**
aparece la curva. En **Figure**, añade el diagrama con `VW` en ordenadas
y `lam` en abscisas. Fija **y scale** en
$0.0319275\approx1/\sqrt{gL}$ para obtener el viento adimensional y
añade la función `1.109724/sqrt(x)`.

<!-- lesson block: python -->

![El viento mínimo adimensional disminuye como el inverso de la raíz cuadrada de Lambda](../../images/kite/kite-scaling.png)

Para $\Lambda=245$ resulta $\tilde V_{W,H}\approx0.07090$. En la
curva, $\tilde V_{W,H}\approx1.11/\sqrt{\Lambda}$. Al volver a las
unidades físicas se obtiene

$$
V_{W,H}\approx1.11\sqrt{\frac{2mg}{\rho S}}.
$$

En este modelo, reducir la masa o aumentar la superficie permite un
vuelo estable con menos viento. La longitud del cable se cancela al
combinar $\Lambda$ con la escala de velocidad.

## Figuras para un informe

En una gráfica, pulsa **Export... > Add to the Figure window** para
empezar una página de paneles. Añade las series descritas en cada etapa.
Las etiquetas admiten expresiones matemáticas, por ejemplo
`Elevación $\Gamma$ [grados]`. Ajusta color, trazo, marcador y escala de
cada serie. Exporta al tamaño de la página en **PDF...**, **SVG...**,
**EPS...** o **PNG...**. Al guardar la sesión con **File > Save session
as Python script**, se registran las llamadas a `xs.Figure` que
reproducen las figuras. Para ajustar los ejes o exportar los resultados,
consulta la [guía de figuras](manual/figures.md).

!!! note "Ejercicios"
    1. Duplica el área de la cometa y fija `lam=490`. ¿Dónde quedan
       el pliegue y el punto de Hopf? Compáralos con la ley
       $1/\sqrt{\Lambda}$.
    2. Vuelve al modelo original y aumenta la resistencia con
       `CD0=0.12`. ¿Sube o baja el ángulo límite con viento fuerte?
    3. A 2.5 m/s, desde la elevación del vuelo estable, busca la mayor
       velocidad inicial positiva `om` de la que se recupera. ¿Es mayor
       a 3 m/s?
    4. A 8 m/s, repite el ensayo de cien condiciones iniciales con
       `seed=2`. ¿Cuánto varían los recuentos?

??? success "Soluciones"
    1. Tras `m.set(lam=490)` y la misma continuación, el pliegue pasa
       a 1.4211 m/s. El factor es exactamente $1/\sqrt2$ porque
       $\Lambda$ y $\tilde V_W$ solo intervienen en el equilibrio como
       $\Lambda\tilde V_W^2$. El punto de Hopf pasa a 1.5702 m/s, de
       acuerdo con $1.109724\sqrt{gL}/\sqrt{490}$.
    2. Baja a 74.85°. En el límite de viento fuerte,
       $C_L\cos\Gamma=C_D\sin\Gamma$. Al crecer la resistencia se
       reduce $\tan\Gamma=C_L/C_D$.
    3. Con los parámetros originales y `stop=1`, usa
       `m.run(gam=eq["gam"], om=w)` y aumenta `w` en pasos de 0.01.
       Busca `eq` para el vuelo alto a cada velocidad de viento.
       Se recupera hasta `om=0.14` a 2.5 m/s y hasta `om=0.46` a
       3 m/s. Al alejarse del punto de Hopf tolera una perturbación
       mayor.
    4. Con semilla 2, 49 simulaciones llegan al final sin evento, 48
       terminan en el suelo y 3 pierden tensión. Con cien muestras
       cabe esperar variaciones de varios puntos porcentuales.

## Referencias

- **[MA]** Sanz Recio, F. J. y Sánchez Arriaga, G. (2019). *Mecánica
  analítica: lagrangiana, hamiltoniana y sistemas dinámicos*. McGraw-Hill/
  Interamericana de España. ISBN 978-84-486-1539-0 (papel),
  978-84-486-1541-3 (electrónico). El problema de la cometa se desarrolla
  en los recuadros 1.10, 6.5, 8.11, 8.15 y 8.16 y en los ejemplos 5 a 8
  del capítulo 9. Los capítulos 8 y 9 exponen la teoría de estabilidad,
  bifurcaciones y órbitas periódicas.
- Strogatz, S. H. (2024). *Nonlinear Dynamics and Chaos: With Applications
  to Physics, Biology, Chemistry, and Engineering*, 3.ª edición. CRC Press.
  ISBN 978-0-367-02650-9. Capítulo 8 sobre bifurcaciones de Hopf, incluido
  el caso subcrítico, y bifurcaciones homoclínicas de ciclos.
