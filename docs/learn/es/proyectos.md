# Compara y comparte simulaciones

<span class="xl-availability">Escritorio y Python en desarrollo</span> Unos 15 minutos

**¿Cruza la masa la posición de equilibrio antes de detenerse?** Compara dos
simulaciones, estudia el efecto del paso de integración y comparte los datos
necesarios para reproducir el resultado. Los nuevos controles requieren la
[versión de desarrollo](instalacion.md) y el paquete de Python correspondiente
con NumPy. Si tienes la versión 0.2.0, puedes hacer el [estudio del resorte](investiga.md#replay)
o probar el [laboratorio en el navegador](metodos.md).

[Descargar project-spring.ode](../files/project-spring.ode){ .md-button .md-button--primary download="project-spring.ode" }

## Guarda la primera curva { #pin }

Abre el modelo y pulsa **Run**. La masa parte de $x=1$ con $v=0$.
La ecuación es $x''+2\zeta x'+x=0$. El parámetro `damping` representa $\zeta$.

1. Abre **File > Projects and checks…** o **Workspace > Projects**.
   Ponle el nombre **light** a la primera simulación y pulsa **Pin run**.
   Se conservan los valores con los que se obtuvo la curva, aunque
   después hayas escrito otros.
2. En **Parameters**, cambia `damping` a 1 y vuelve a simular.
   ¿Cuál de las dos trayectorias cruzará $x=0$ antes de $t=4$?
3. En **Projects**, pulsa **Compare inputs** junto a **light**. Solo
   debería cambiar el amortiguamiento, de 0,25 a 1. Si aparecen más
   diferencias, revisa las condiciones iniciales y los ajustes del integrador.

Para repetir los pasos desde la ventana de comandos, empieza sin curvas
guardadas y desactiva la opción de conservar las curvas automáticamente.

```text
run
study pin light
set damping=1
run
study diff 1
```

## Lee las dos gráficas en un mismo instante { #cursor }

Selecciona $x$ en **Time Series**. En **Phase Plane**, coloca $x$ en el eje
horizontal y $v$ en el vertical. Activa **Link samples** en cualquiera de
los dos paneles. Mueve el puntero sobre una curva. Los círculos señalan
la misma fila de datos. Con la gráfica activa, pulsa **Ctrl + Espacio**
para fijar la fila. Avanza o retrocede con **Ctrl + Derecha** o **Ctrl + Izquierda**.

Pulsa **Compare...** y elige la curva **light**. Ve a $t=4$ y abre
**Values...**. El cuadrado señala la simulación anterior. La diferencia es
el **valor actual menos el anterior**. ¿Qué masa ha cruzado ya el equilibrio?

??? success "Comprueba tu predicción"
    Con poco amortiguamiento, el desplazamiento es negativo. Con
    amortiguamiento crítico, $x(t)=(1+t)e^{-t}$, de modo que
    $x(4)=5e^{-4}\approx0{,}09158$. Ambos sistemas tienden al reposo.
    El signo de la posición en un instante aislado no determina la estabilidad.

El cursor solo usa las muestras guardadas. Si falta un instante o se repite,
si las secciones difieren o si se registran intervalos de retorno, la aplicación
explica por qué no puede emparejar las filas. No interpola. Si una trayectoria
se cruza consigo misma, avanza fila a fila para distinguir las visitas al mismo punto.

## Comprueba el efecto del paso { #check }

Pulsa **Restore and run** junto a **light**. Se sustituyen los valores actuales.
Pulsa **Check step** o escribe `study check`. Un proceso independiente comprueba
que se reproduce el resultado, reduce el paso de RK4 de 0,125 a 0,0625 y guarda
una muestra cada dos pasos. La gráfica original se conserva.

Deberías obtener 33 instantes comunes y dos variables de estado. En una
simulación de referencia, el mayor cambio absoluto fue de unos
$2{,}98\times10^{-6}$ en $x$ para $t=3{,}875$. Ese cambio mide la sensibilidad
al paso. Por sí solo no garantiza la precisión. Compara los métodos en el
[experimento de enfriamiento](metodos.md#experiment) o
[mide la convergencia con una solución exacta](convergencia-numerica.md).

## Guarda un resultado { #share }

Pulsa **Save project...** y elige un nombre nuevo, por ejemplo `light.xpplab`.
La aplicación comprueba el modelo local y repite la simulación antes de guardar
el código fuente, los archivos locales compatibles de los que depende, los
parámetros, las condiciones iniciales, los ajustes del integrador, las versiones,
el diagnóstico y el CSV. Revisa si hay datos privados antes de compartirlos.
Cada archivo contiene una simulación. Las curvas que fijas se borran al eliminar
las curvas guardadas o cambiar de modelo. Para conservar la secuencia de acciones,
usa **Save session as Python script**.

```text
study restore 1
study check
study save light.xpplab
study inspect light.xpplab
```

**Inspect project...** verifica el archivo y muestra un resumen sin ejecutar
el modelo. Una suma de comprobación permite detectar cambios, pero no identifica
al autor. Desde la terminal puedes inspeccionar el proyecto o extraerlo en una
carpeta nueva para revisarlo.

```sh
python -m xpplab.project inspect light.xpplab
python -m xpplab.project export light.xpplab reviewed
```

Repite la simulación solo si confías en el modelo. Al hacerlo se ejecuta su
código y se comprueba que coincidan los datos de entrada, las muestras y el
diagnóstico.

```python
from xpplab.project import read_project

project = read_project("light.xpplab")
print(project.manifest["settings"])
print(project.trajectory.columns)
# Solo si confías en el proyecto
run = project.replay(trusted=True)
```

## Si se interrumpe la comprobación { #limits }

- Guarda los cambios y vuelve a simular. Usa una única integración completa
  hacia delante de una EDO con Euler, Euler modificado o RK4 y salida temporal
  ordinaria. La duración debe ser múltiplo del paso por el número de pasos
  entre muestras. Si los instantes de salida no coinciden, la comprobación se detiene.
- Cada simulación admite hasta dos millones de pasos de integración y un millón
  de valores almacenados. Al reducir el paso a la mitad se duplica el número de
  pasos. Pulsa **Cancel task** para detener el proceso.
- Para modelos con azar, retardos, secciones, integradores adaptativos o
  trayectorias parciales o concatenadas, sigue usando el CSV y el guion de sesión.
  Para barridos de dos parámetros y estudios de cuencas de atracción,
  usa [Workspace > Studies](reference/study.md).
