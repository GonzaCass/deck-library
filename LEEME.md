<h1 align="center">Deck Library</h1>

<p align="center">
  <img src="assets/steam/banner.png" alt="Deck Library" width="720">
</p>

<p align="center">Ports, juegos emulados e instancias de Minecraft. Una biblioteca para Steam Deck.</p>

<p align="center">
  <a href="https://github.com/GonzaCass/deck-library/releases/latest"><img src="https://img.shields.io/github/v/release/GonzaCass/deck-library?style=flat-square&amp;color=7764d8" alt="Última versión"></a>
  <a href="https://github.com/GonzaCass/deck-library/actions/workflows/test.yml"><img src="https://github.com/GonzaCass/deck-library/actions/workflows/test.yml/badge.svg" alt="Pruebas"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licencia-MIT-4b9f82?style=flat-square" alt="Licencia MIT"></a>
</p>

<p align="center">
  <a href="https://github.com/GonzaCass/deck-library/releases/latest"><strong>Descargar</strong></a> ·
  <a href="README.md">English</a> ·
  <a href="docs/README.md">Documentación</a> ·
  <a href="https://github.com/GonzaCass/deck-library/issues">Informar un problema</a>
</p>

## 🎮 Una biblioteca para los juegos

- **Mis juegos:** juegos de EmuDeck, ports instalados e instancias de Prism Launcher, con carátulas y filtros por consola.
- **Conseguir ports:** explorar, instalar y actualizar los proyectos compatibles. Cada port indica qué archivos necesita, dónde van y qué falta.
- **PC:** recibir juegos y partidas por la red de casa con [Deckstop para Windows](docs/DECKSTOP.md).
- **PS5:** pasar los juegos, BIOS, claves y firmware propios [directo a una PS5](docs/PS5.md#español) con emuladores o ports homebrew, instalar o actualizar sus homebrews y guardar copias de las partidas de cada usuario.
- **Solicitudes:** pedir un juego o un port y avisar de problemas desde la app.
- **Ficha del juego:** perfiles, carátulas, acceso de Steam, mando, archivos y reparaciones de cada juego. [Compatibilidad de Windows](docs/COMPATIBILITY.md).
- **Herramientas:** extraer ISO y NUP, convertir XCI o NSP, encontrar duplicados y administrar carpetas y accesos de Steam.

![Inicio con juegos ficticios de ejemplo](assets/screenshots/es/home.png)

<details>
<summary>Más capturas</summary>

![Mis juegos](assets/screenshots/es/library.png)

![Conseguir ports](assets/screenshots/es/ports.png)

![Ficha del juego](assets/screenshots/es/game.png)

![Pasar juegos a una PS5](assets/screenshots/es/ps5-games.png)

![Copias de las partidas de cada usuario de una PS5](assets/screenshots/es/ps5-saves.png)

![Instalar homebrews en una PS5](assets/screenshots/es/ps5-install.png)

![Solicitudes](assets/screenshots/es/requests.png)

![Herramientas](assets/screenshots/es/tools.png)

</details>

## 🚀 Instalar

1. Pasar la Deck a **modo Escritorio** y descargar el paquete de [la última versión](https://github.com/GonzaCass/deck-library/releases/latest).
2. Extraerlo, abrir la carpeta y hacer doble clic en **Instalar.sh**. Elegir **Ejecutar**.
3. Abrir **Deck Library** y elegir **Buscar mis juegos**.
4. Para cambiar los accesos del escritorio, la barra de tareas y Steam, entrar en **Ajustes → Herramientas → Accesos a Deck Library**.

Si el archivo se abre como texto, ejecutar `python3 install.py` en esa carpeta. Requiere Python 3.11+, incluido en SteamOS, y 600 MB libres. No necesita sudo ni pip en la Steam Deck utilizada para las pruebas.

## 🎬 Video tutorial

[![Video tutorial de Deck Library de MG TUTORIALES](https://i.ytimg.com/vi/Yh_-cPddPZA/hqdefault.jpg)](https://www.youtube.com/watch?v=Yh_-cPddPZA)

[**Cómo instalar juegos compilados en la Steam Deck con Deck Library**](https://www.youtube.com/watch?v=Yh_-cPddPZA), video en español de [MG TUTORIALES](https://www.youtube.com/@moisesgb7753). Gracias a Moises por el tutorial.

## 🕹️ Abrir desde Steam

1. En modo Escritorio, abrir **Ajustes → Herramientas → Accesos a Deck Library** y agregarla a Steam.
2. Si Steam está abierto, el cambio espera a que se cierre.
3. Volver al **modo Juego**, buscar **Deck Library** en Steam y pulsar **Jugar**.

Para agregar un juego, abrir su carátula y elegir **Agregar a Steam**. Después se puede ejecutar directamente desde Steam.

**Controles:** palanca izquierda o cruceta para moverse · A para elegir · B para volver · X para buscar · Y para favoritos · L1/R1 para cambiar de sección · SELECT para plegar el menú. La barra inferior muestra los botones de Xbox, PlayStation o Nintendo. También funcionan la pantalla táctil y el trackpad.

## 🔄 ¿Ya está instalado?

Abrir Deck Library en **modo Escritorio** y mirar **Actualizaciones**. Con las actualizaciones automáticas activadas, la versión nueva se instala sola; cerrar la app y volver a abrirla. También se puede ejecutar el instalador de la última versión. Se conservan la biblioteca, los perfiles, los ajustes y la cuenta.

El icono de la app y del escritorio se actualiza con la instalación. El arte oficial antiguo de Steam se renueva automáticamente; las imágenes personalizadas y las elecciones manuales pendientes se conservan. Los cambios de Steam se guardan al cerrar Steam, con respaldo.

<details>
<summary>Originales, compatibilidad y cuentas</summary>

Un port puede necesitar una ROM, revisión de disco, BIOS o carpeta extraída específica. La app detecta los originales compatibles o permite elegir su ubicación. No incluye archivos de juegos.

El porcentaje de compatibilidad es un índice basado en metadatos; no mide el rendimiento del juego. **Ports → Guía de compatibilidad** explica los colores y el cálculo.

Hace falta una cuenta para publicar o valorar ajustes comunitarios. La biblioteca y los perfiles locales se pueden usar sin iniciar sesión. Algunos proyectos necesitan preparación manual; [requisitos y rutas admitidas](docs/PORTS.md) detalla esos casos.

</details>

## 📖 Más información

[Documentación](docs/README.md) · [Imágenes para compartir](https://github.com/GonzaCass/deck-library/tree/main/promo) · [Ports y requisitos](docs/PORTS.md) · [Perfiles](docs/PRESETS.md) · [Novedades](docs/CHANGELOG.md) · [Validación](docs/VALIDATION.md)

¿Hay un problema? **Solicitudes → Avisar de un problema** lo envía desde la app. También se puede abrir un [reporte en GitHub](https://github.com/GonzaCass/deck-library/issues).

[Licencia MIT](LICENSE). Proyecto independiente, sin afiliación con Valve ni con los emuladores o ports integrados.
