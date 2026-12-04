---
title: Instalar XPP Lab
description: Elige la aplicación de escritorio o el paquete de Python para ejecutar un modelo en tu equipo.
---

<div lang="es" markdown>

# Instalar XPP Lab

Para una primera práctica desde un ordenador o un móvil, abre
[Tu primera simulación](primera-simulacion.md) en el navegador. Si quieres
guardar modelos en tu equipo o repetir la simulación con un script, elige
una de las opciones siguientes.

## Aplicación de escritorio

Descarga el archivo correspondiente desde la
[última versión pública](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest).

| Sistema | Archivo | Cómo abrirlo |
|---|---|---|
| Windows de 64 bits | `XPPLab-Windows-x64.zip` | Extrae la carpeta completa y abre `xpplab.exe`. |
| macOS, Intel o Apple silicon | `XPPLab-macOS.dmg` | Abre la imagen, arrastra la aplicación a **Aplicaciones** y ábrela desde allí. |
| Linux x86-64 | `XPPLab-Linux-x86_64.tar.gz` | Extrae la carpeta y ejecuta el programa `xpplab` que contiene. |

La [guía de instalación en inglés](../../install.md) incluye el instalador
de Windows, el formato AppImage de Linux y los avisos que pueden aparecer
al abrir por primera vez la aplicación en macOS o Windows. En
[Versiones de la documentación](../../versions.md) puedes elegir el manual
que corresponde a la versión que has descargado.

## Python

Desde una terminal con Python 3.9 o posterior, ejecuta:

```sh
python -m pip install xpplab
```

En un sistema donde el intérprete se llama `python3`, usa ese nombre
también para ejecutar tu script. La
[práctica de escritorio y Python](escritorio-python.md) comprueba la instalación
calculando el tamaño de una población y exportando sus valores.

</div>
