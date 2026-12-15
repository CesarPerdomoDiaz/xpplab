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

Elige el archivo para tu sistema en la [última versión pública](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest).
Para practicar en un ordenador compartido, puedes usar el ZIP de Windows
o el paquete comprimido de Linux y guardar los resultados en tu propia carpeta.

| Sistema | Descarga |
|---|---|
| Windows 10 u 11 de 64 bits | [Instalador por usuario](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/XPPLab-Windows-x64.exe) o [ZIP portátil](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/XPPLab-Windows-x64.zip) |
| macOS 11 o posterior, Intel o Apple silicon | [XPPLab-macOS.dmg](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/XPPLab-macOS.dmg) |
| Linux x86-64 | [AppImage](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/XPPLab-Linux-x86_64.AppImage) o [archivo tar.gz](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/XPPLab-Linux-x86_64.tar.gz) |

### Comprueba la descarga

Cada versión incluye un archivo [SHA256SUMS](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/SHA256SUMS).
Si has elegido una [versión anterior](https://github.com/CesarPerdomoDiaz/xpplab/releases), usa el archivo de esa versión.
Ejecuta el comando en la carpeta de descarga con el nombre exacto de tu archivo.
Compara el resultado completo con la línea correspondiente. Si difieren,
descarta esa copia y comprueba la versión y el origen de la descarga.

| Sistema | Ejemplo |
|---|---|
| Windows, PowerShell | `Get-FileHash XPPLab-Windows-x64.zip` |
| macOS | `shasum -a 256 XPPLab-macOS.dmg` |
| Linux | `sha256sum XPPLab-Linux-x86_64.tar.gz` |

## Windows

### Con el instalador

1. Abre `XPPLab-Windows-x64.exe`. El instalador aún no tiene firma Authenticode. Si Windows pide confirmación, comprueba el origen de la descarga antes de continuar.
2. El instalador añade XPP Lab al menú Inicio. Puedes marcar **Desktop shortcut** para crear un acceso directo y **Add XPP Lab to Open with for .ode files** para incluirlo en **Abrir con**.
3. Pulsa **Install** y abre **XPP Lab** desde el menú Inicio.

La instalación es para tu usuario y no requiere permisos de administrador.
La carpeta predeterminada es `%LOCALAPPDATA%\Programs\XPP Lab`.
Puedes seleccionar otra carpeta vacía. Guarda tus modelos y resultados fuera
de ella, en especial si vas a editar los ejemplos que incluye el programa.

Para desinstalarlo, abre **Configuración > Aplicaciones > Aplicaciones instaladas**,
busca **XPP Lab** y pulsa **Desinstalar**. Se eliminan los archivos instalados,
los accesos directos y la entrada del menú **Abrir con**.

Para instalar en varios equipos sin ventanas, usa `XPPLab-Windows-x64.exe /S`.
Las opciones `/ASSOC=1` y `/DESKTOP=1` activan los dos elementos opcionales.
Si eliges la carpeta con `/D=C:\Users\usuario\XPP Lab`, escribe ese argumento
al final y sin comillas. La desinstalación equivalente es `Uninstall.exe /S`
desde la carpeta de instalación.

### Con el ZIP portátil

Extrae **toda la carpeta** de `XPPLab-Windows-x64.zip` y abre `xpplab.exe`.
Conserva junto al programa el motor `libxppe.dll`, las bibliotecas `SDL3.dll` y
`libiconv-2.dll`, la carpeta `examples` y las licencias. Para retirar esta copia,
guarda tus modelos aparte y elimina solo la carpeta extraída.

Puedes arrastrar un archivo `.ode` sobre el programa, usar **Abrir con**
o ejecutar `xpplab.exe modelo.ode`. Si has elegido XPP Lab como aplicación
predeterminada para ese formato, basta con hacer doble clic en el archivo.

## macOS

Abre `XPPLab-macOS.dmg`, arrastra la aplicación a **Aplicaciones** y ábrela
desde allí. La misma descarga funciona en equipos Intel y Apple silicon.
La aplicación aún no está notarizada por Apple. Si aparece un aviso al abrirla
por primera vez, verifica que has descargado la versión prevista antes de confirmar.

- En macOS 15 o posterior, consulta el aviso en **Ajustes del Sistema > Privacidad y seguridad**.
- En macOS 14 o anterior, pulsa Control mientras haces clic en la aplicación y elige **Abrir**.

Si el sistema indica que la aplicación está dañada, vuelve a comprobar la
descarga antes de intentar abrirla. Si el problema continúa, indica el mensaje
exacto al [comunicar la incidencia](#si-algo-falla).

## Linux

Los dos formatos incluyen el motor `libxppe.so`, SDL y los ejemplos.
Necesitas un escritorio con X11 o Wayland y OpenGL. Si la ventana no aparece,
ejecuta el programa desde una terminal y consulta el mensaje de error.

### Archivo comprimido

```bash
tar xzf XPPLab-Linux-x86_64.tar.gz
XPPLab-Linux-x86_64/xpplab
```

### AppImage

La imagen requiere glibc 2.35 o posterior. Dale permiso de ejecución y ábrela.

```bash
chmod +x XPPLab-Linux-x86_64.AppImage
./XPPLab-Linux-x86_64.AppImage
```

Si el sistema no puede montar la imagen con FUSE, ejecuta
`./XPPLab-Linux-x86_64.AppImage --appimage-extract-and-run`.
También puedes extraerla una vez con `--appimage-extract` y abrir
`squashfs-root/AppRun`. La ayuda está integrada en el programa.
El comando `python fetch` utiliza tu carpeta de usuario o `XPPLAB_RUNTIME_DIR`.

## Python

El paquete de [PyPI](https://pypi.org/project/xpplab/) incluye el mismo motor
y AUTO. Desde una terminal con Python 3.9 o posterior, ejecuta el siguiente comando.

```sh
python -m pip install xpplab
```

Si tu sistema llama al intérprete `python3`, usa ese nombre también al ejecutar
el script. Para añadir gráficos y tablas, instala `python -m pip install "xpplab[all]"`.
La [práctica de escritorio y Python](escritorio-python.md) comprueba la instalación
calculando el tamaño de una población y exportando sus valores.

## Actualización

En **Help > Check for updates**, revisa la versión instalada y el historial.
**Check the latest stable release** muestra las descargas actuales.
Antes de sustituir el programa, termina las simulaciones en curso y cierra
la aplicación. En Windows, usa el instalador nuevo con la misma carpeta.
Si el instalador indica que un archivo está en uso, resuelve el problema
y vuelve a ejecutar el instalador. Para los paquetes portátiles, extrae
la copia nueva en otra carpeta y abre los modelos desde tu espacio de trabajo.

En [Versiones de la documentación](../../versions.md) puedes elegir el manual
que corresponde a la versión que has descargado. Esta lista está en inglés.

## Compilación y asistencia

La [guía de compilación](https://github.com/CesarPerdomoDiaz/xpplab#building-from-source)
está en inglés. Necesitas un compilador de C y CMake 3.20 o posterior. La aplicación
de escritorio también necesita SDL 3.

### Si algo falla

Al [abrir una incidencia](https://github.com/CesarPerdomoDiaz/xpplab/issues/new/choose),
indica tu sistema operativo, la versión que figura en **Help > About XPP Lab**,
los pasos que seguiste y el mensaje completo.

</div>
