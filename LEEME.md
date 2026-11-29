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

- **Biblioteca:** detectar juegos de EmuDeck, ports instalados e instancias de Prism Launcher, con carátulas verticales y filtros por plataforma.
- **Ports:** explorar, instalar y actualizar los proyectos compatibles. Consultar los originales necesarios y elegir los archivos que falten al preparar el juego.
- **Compatibilidad de Windows:** revisar componentes, preparar dependencias en el prefijo del juego y usar recomendaciones de Proton de perfiles comprobados. [Detalles](docs/COMPATIBILITY.md).
- **Ajustes por juego:** comparar perfiles compactos, desplegar sus detalles y aplicar cambios con respaldo.
- **Comunidad:** compartir ajustes, valoraciones y comentarios desde la app.
- **Juegos validados:** pruebas vinculadas al repositorio y la versión, con sus limitaciones. Comparar variantes desde el catálogo y consultar si la instalada fue probada.
- **Ayuda:** guía de primer uso y preparación de reportes de errores.
- **Steam:** agregar juegos o Deck Library, con carátulas y navegación con mando en modo Juego.

Las pruebas están en **Más (•••) → Verificados**. La guía y los reportes están en **Más → Ayuda**. **Comunidad** aparece dentro de cada juego; el registro y el inicio de sesión están en **Cuenta**. Las reparaciones disponibles se muestran en la ficha del juego.

![Biblioteca con juegos ficticios de ejemplo](assets/screenshots/es/library.png)

<details>
<summary>Ver la pantalla de ajustes de un juego</summary>

![Ajustes de juego con arte ficticio de ejemplo](assets/screenshots/es/game.png)


![Novedades de actualizaciones con datos ficticios de ejemplo](assets/screenshots/es/updates.png)

</details>

## 🚀 Instalar

1. Pasar la Deck a **modo Escritorio** y descargar el paquete de [la última versión](https://github.com/GonzaCass/deck-library/releases/latest).
2. Extraerlo, abrir la carpeta y hacer doble clic en **Instalar.sh**. Elegir **Ejecutar**.
3. Completar el asistente y revisar los juegos detectados.
4. Al abrirla por primera vez, Deck Library pregunta si se quiere un acceso directo en el escritorio, anclarla a la barra de tareas y agregarla a Steam. Se puede cambiar después en **Ajustes → Accesos a Deck Library**.

Si el archivo se abre como texto, ejecutar `python3 install.py` en esa carpeta. Requiere Python 3.11+ y GTK 3/PyGObject. No necesita sudo ni pip en la Steam Deck utilizada para las pruebas.

## 🎬 Video tutorial

[![Video tutorial de Deck Library de MG TUTORIALES](https://i.ytimg.com/vi/Yh_-cPddPZA/hqdefault.jpg)](https://www.youtube.com/watch?v=Yh_-cPddPZA)

[**Cómo instalar juegos compilados en la Steam Deck con Deck Library**](https://www.youtube.com/watch?v=Yh_-cPddPZA), video en español de [MG TUTORIALES](https://www.youtube.com/@moisesgb7753). Gracias a Moises por el tutorial.

## 🕹️ Abrir desde Steam

1. En modo Escritorio, abrir **Más (•••) → Agregar a Steam**. La acción aparece mientras Deck Library no tenga un acceso ni esté pendiente de agregar.
2. Si Steam está abierto, los cambios quedan en el aviso de pendientes. Cerrar Steam una vez para guardarlos.
3. Volver al **modo Juego**, buscar **Deck Library** en Steam y pulsar **Jugar**.

Para agregar un juego, abrir su carátula y elegir **Agregar a Steam**. Después se puede ejecutar directamente desde Steam.

**Controles:** palanca izquierda/cruceta para moverse · derecha para desplazar · gatillos superiores para cambiar pestañas. La barra inferior indica los botones de confirmar, volver y teclado según el mando elegido. También funcionan la pantalla táctil y el trackpad.

## 🔄 ¿Ya está instalado?

Abrir Deck Library en **modo Escritorio**. Las actualizaciones se comprueban automáticamente; **Actualizaciones** muestra el estado y las novedades desplegables. Las preferencias están en **Ajustes → Actualizaciones automáticas**. La instalación automática de la app está activada por defecto en modo Escritorio; volver a abrirla después de instalar. También se puede ejecutar el instalador nuevo: conserva la biblioteca, los perfiles y la configuración.

El icono de la app y del escritorio se actualiza con la instalación. El arte oficial antiguo de Steam se renueva automáticamente; las imágenes personalizadas y las elecciones manuales pendientes se conservan. Los cambios de Steam se guardan al cerrar Steam, con respaldo.

<details>
<summary>Originales, compatibilidad y cuentas</summary>

Un port puede necesitar una ROM, revisión de disco, BIOS o carpeta extraída específica. La app detecta los originales compatibles o permite elegir su ubicación. No incluye archivos de juegos.

El porcentaje de compatibilidad es un índice basado en metadatos; no mide el rendimiento del juego. **Ports → Guía de compatibilidad** explica los colores y el cálculo.

Hace falta una cuenta para publicar o valorar ajustes comunitarios. La biblioteca y los perfiles locales se pueden usar sin iniciar sesión. Algunos proyectos necesitan preparación manual; [requisitos y rutas admitidas](docs/PORTS.md) detalla esos casos.

</details>

## 📖 Más información

[Documentación](docs/README.md) · [Imágenes para compartir](https://github.com/GonzaCass/deck-library/tree/main/promo) · [Ports y requisitos](docs/PORTS.md) · [Perfiles](docs/PRESETS.md) · [Novedades](docs/CHANGELOG.md) · [Validación](docs/VALIDATION.md)

**Más → Ayuda → Reportar un problema** permite revisar un diagnóstico y exportar un ZIP para adjuntar a un [issue de GitHub](https://github.com/GonzaCass/deck-library/issues). El envío al proyecto es opcional. Revisar su contenido antes de compartirlo.

[Licencia MIT](LICENSE). Proyecto independiente, sin afiliación con Valve ni con los emuladores o ports integrados.
