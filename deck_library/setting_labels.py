"""Names and explanations of the emulator and port settings that can be edited by hand."""
SECTION_LABELS={'duckstation':{'GPU':'Video','Display':'Pantalla y FPS','CPU':'Procesador','CDROM':'Disco'},'dolphin':{'Video_Settings':'Video','Video_Hacks':'Correcciones de video'},'prism':{'General':'Memoria y ventana'}}
SETTING_LABELS={
 'duckstation':{
  'ResolutionScale':('Resolución interna (×)','Multiplicador sobre la resolución original de PS1. En la Deck, 3 a 5 es lo habitual.'),
  'Multisamples':('Antialiasing (MSAA)','1 desactiva el suavizado.'),
  'TextureFilter':('Filtro de texturas','Nearest conserva el aspecto original.'),
  'TrueColor':('Color verdadero (24 bits)','Elimina el degradado por bandas del color original.'),
  'ScaledDithering':('Dithering escalado','Ajusta el patrón de puntos a la resolución interna.'),
  'WidescreenHack':('Pantalla ancha','Amplía la imagen en 3D; puede recortar o deformar algunos juegos.'),
  'DisableInterlacing':('Quitar entrelazado','Evita el parpadeo en juegos que usan modo entrelazado.'),
  'ForceNTSCTimings':('Forzar velocidad NTSC','Corrige la velocidad de juegos PAL a 60 Hz; puede afectar la música.'),
  'ChromaSmoothing24Bit':('Suavizar color en videos de 24 bits',''),
  'PGXPEnable':('PGXP (geometría precisa)','Corrige vértices que tiemblan. Es la base de las demás opciones PGXP.'),
  'PGXPCulling':('PGXP: descarte de caras','Reduce huecos en la geometría.'),
  'PGXPTextureCorrection':('PGXP: texturas en perspectiva','Quita la deformación de texturas.'),
  'PGXPColorCorrection':('PGXP: corrección de color',''),
  'PGXPDepthBuffer':('PGXP: búfer de profundidad','Mejora el orden de dibujo; algunos juegos fallan.'),
  'PGXPCPU':('PGXP: modo CPU','Más preciso y más lento. Útil si hay geometría rota.'),
  'PGXPPreserveProjFP':('PGXP: conservar proyección','Arregla ciertos juegos con cámara inestable.'),
  'PGXPVertexCache':('PGXP: caché de vértices','Puede corregir polígonos que desaparecen.'),
  'MaxFPS':('Límite de FPS','0 usa la velocidad del juego.'),
  'VSync':('Sincronización vertical',''),
  'IntegerScaling':('Escalado entero','Sin bordes borrosos; deja franjas negras.'),
  'LinearFiltering':('Filtro lineal de pantalla',''),
  'ShowFPS':('Mostrar FPS',''),
  'OverclockEnable':('Overclock del procesador','Quita ralentizaciones en juegos pesados.'),
  'OverclockNumerator':('Overclock: numerador','Porcentaje = numerador / denominador × 100.'),
  'OverclockDenominator':('Overclock: denominador',''),
  'ReadSpeedup':('Velocidad de lectura del disco (×)','Acorta las pantallas de carga; algunos juegos fallan por encima de 1.'),
  'LoadImageToRAM':('Cargar el disco en RAM','Evita tirones de lectura.'),
  'LoadImagePatches':('Aplicar parches del disco','Activa los parches de la base de datos de DuckStation.')},
 'dolphin':{'InternalResolution':('Resolución interna (×)','1 es nativa de Wii.'),'MSAA':('Antialiasing (MSAA)','0 lo desactiva.'),'SSAA':('Supermuestreo (SSAA)','Más costoso que MSAA.'),'MaxAnisotropy':('Filtrado anisotrópico','Exponente: 0 desactivado, 4 equivale a 16×.'),'EFBScaledCopy':('Copia de EFB escalada','Desactivar corrige efectos borrosos.'),'EFBAccessEnable':('Acceso a EFB desde CPU','Necesario para algunos efectos; reduce rendimiento.'),'EFBToTextureEnable':('EFB a textura','Desactivar mejora precisión y reduce velocidad.')},
}

SECTION_LABELS.update({'eden':{'Core':'Núcleo','Cpu':'Procesador','System':'Sistema','Renderer':'Gráficos'},'wiicompiled':{'video':'Video','audio':'Audio'},'prism':{'General':'Memoria y ventana'},'project2099':{'runtime':'Ejecución'}})
SETTING_LABELS.setdefault('eden',{}).update({
 'language_index':('Idioma del juego','5 español de España; 14 español latinoamericano. La ROM debe incluirlo.'),'use_multi_core':('Varios núcleos de CPU',''),'use_speed_limit':('Limitar la velocidad',''),'speed_limit':('Límite de velocidad (%)','100 es la velocidad original'),'sync_core_speed':('Sincronizar la velocidad de los núcleos',''),
 'cpu_accuracy':('Precisión de la CPU','0 automática, 1 precisa, 2 insegura'),'use_custom_cpu_ticks':('Ciclos de CPU personalizados',''),'use_docked_mode':('Modo base (TV)','Desactivado equivale al modo portátil'),
 'backend':('API gráfica','0 OpenGL, 1 Vulkan'),'resolution_setup':('Resolución interna','Escala sobre la resolución original de la consola'),'aspect_ratio':('Relación de aspecto',''),'anti_aliasing':('Suavizado de bordes','0 sin suavizado'),
 'scaling_filter':('Filtro de escalado','5 es FSR'),'gpu_accuracy':('Precisión de la GPU','0 normal, 1 alta, 2 extrema'),'dma_accuracy':('Precisión de DMA',''),'vram_usage_mode':('Uso de memoria de video',''),
 'use_disk_shader_cache':('Caché de shaders en disco',''),'use_vulkan_driver_pipeline_cache':('Caché de pipelines del controlador Vulkan',''),'use_asynchronous_gpu_emulation':('Emulación de GPU asíncrona',''),
 'use_asynchronous_shaders':('Compilar shaders en segundo plano','Evita tirones al compilar'),'async_presentation':('Presentación asíncrona',''),'use_vsync':('Sincronización vertical',''),'force_max_clock':('Forzar el reloj máximo de la GPU',''),'max_anisotropy':('Filtro anisotrópico','0 automático, 4 es 16×')})
SETTING_LABELS.setdefault('wiicompiled',{}).update({'resolution_multiplier':('Multiplicador de resolución',''),'disable_copy_filter':('Desactivar el filtro de copia',''),'frame_interpolation_fps':('Interpolación de cuadros (FPS)',''),'graphics_api':('API gráfica',''),'display_mode':('Modo de pantalla',''),'skip_unready_pipelines':('Omitir pipelines no listos',''),'show_fps':('Mostrar FPS',''),'mix_worker':('Mezcla de audio en otro hilo','')})
SETTING_LABELS.setdefault('prism',{}).update({'OverrideMemory':('Personalizar la memoria',''),'MinMemAlloc':('Memoria mínima (MiB)',''),'MaxMemAlloc':('Memoria máxima (MiB)',''),'OverrideWindow':('Personalizar la ventana',''),'MinecraftWinWidth':('Ancho de ventana',''),'MinecraftWinHeight':('Alto de ventana',''),'LaunchMaximized':('Iniciar maximizada','')})

SECTION_LABELS['narutorise']={'runtime':'Gráficos de Naruto'}
SETTING_LABELS['narutorise']={'renderer': ('Motor gráfico', 'Nativo, sin emulación de GPU.'), 'native_backend': ('API gráfica', 'Vulkan es la opción compatible con este port bajo Proton.'), 'resolution_scale': ('Resolución base (×)', '1× corresponde a 720p.'), 'internal_resolution_scale': ('Resolución interna (×)', '0 usa la resolución base; 1,5 equivale a 1080p.'), 'fullscreen': ('Pantalla completa', ''), 'frame_rate': ('Objetivo de FPS', 'Usar 30 o 60 en la Deck; no garantiza una tasa fija.'), 'vsync': ('Sincronización vertical', ''), 'd3d12_host_vsync': ('Sincronización de presentación', 'Se guarda junto con VSync.'), 'msaa_samples': ('Suavizado MSAA', '0 desactiva MSAA; aumenta el trabajo gráfico.'), 'swap_post_effect': ('Suavizado de bordes', 'FXAA suaviza la imagen; none lo desactiva.'), 'present_effect': ('Filtro de presentación', 'CAS mantiene la nitidez.'), 'anisotropic_override': ('Filtrado de texturas', '-1 automático, 0 desactivado, 1 = 1×, 2 = 2×, 3 = 4×, 4 = 8×, 5 = 16×.'), 'transparency_antialiasing': ('Suavizado de transparencias', ''), 'max_frame_latency': ('Cuadros en espera', 'Vulkan limita la presentación a un cuadro.'), 'triple_buffering': ('Triple búfer', '')}
