"""Community port catalog (Quiver's public lists) and installation of GitHub release assets.

The catalog is only metadata: a repository name per port. Installing downloads the latest release
asset for Linux x86_64 over HTTPS, verifies the digest GitHub publishes when there is one, extracts
with path checks and records what was installed so updates can be detected.
"""
import hashlib,json,os,pathlib,re,shutil,stat,subprocess,tarfile,tempfile,time,urllib.error,urllib.parse,urllib.request,zipfile
from . import __version__
from .models import Store,atomic_json
from .updates import fetch,fetch_json,RateLimited
from .presets import ps1_serial

INDEX='https://raw.githubusercontent.com/tgeorgiadis/quiver-community-app-catalog/main/index.json'
GHL_LIST='https://raw.githubusercontent.com/SirDiabo/GHLAppList/main/apps.json'
SOURCE_NAMES={INDEX:'Quiver',GHL_LIST:'GithubLauncher'}
CACHE_SECONDS=15*60
MAX_DOWNLOAD=2*1024**3
REPOSITORY=re.compile(r'[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}')
FOLDER=re.compile(r'[A-Za-z0-9][A-Za-z0-9 ._()-]{0,79}')
SKIP_NAMES=re.compile(r'setup|install|uninstall|updater|crashpad|crashhandler|\.so(\.|$)',re.I)
LAUNCHERS=('launch.sh','run.sh','start.sh')

def display_root(home=None):
    from . import layout
    return layout.display_ports(home)

def ports_root(home=None):
    from . import layout
    return layout.ports_folder(home)

def folder_for(record,home=None,root=None):
    from .port_locations import folder_for as locate
    return locate(record,home,root)

SETUP_KIT='Kit de instalación: requiere el disco y la BIOS propios y compila el juego en el primer inicio. En la Deck corre dentro del SDK de KDE de Flatpak, que la app instala una vez (sin root).'
WEB_HOSTS=('dl.openpete.com','ctr.cmzi.uk','codeload.github.com','git.magicbean.dev')
LONGSHOT_API='https://git.magicbean.dev/api/v1/repos/MagicBeanDev/Longshot'
ZELDA3_COMMIT='45a149d8b4bb8098f53d1009f76e76e7d8b79bbf'
COMMON_KEY_COMMENT='wii u common key'
BUILTIN=[
 {'name':'Spider-Man (PS1 recompilado)','repository':'alexbeavs-ps1-ports/spider-man-recomp','folderName':'SpiderManPSX','category':'PlayStation','kit':True,'setup':'kit','cover_title':'Spider-Man','bios':{'name':'SCPH-1001 (EE. UU.)','sha256':['71af94d1e47a68c11e8fdb9f8368040601514a42a5a399cda48c7d3bff1e99d3']},'disc':{'serial':'SLUS-00875','match':'spiderman','exclude':'spiderman2'},'note':'Necesita el disco SLUS-00875 (EE. UU.) y la BIOS SCPH-1001 (EE. UU.). '+SETUP_KIT},
 {'name':'Spider-Man 2: Enter Electro (PS1 recompilado)','repository':'alexbeavs-ps1-ports/spider-man-2-enter-electro-recomp','folderName':'SpiderMan2PSX','category':'PlayStation','kit':True,'setup':'kit','cover_title':'Spider-Man 2 - Enter - Electro','bios':{'name':'SCPH-1001 (EE. UU.)','sha256':['71af94d1e47a68c11e8fdb9f8368040601514a42a5a399cda48c7d3bff1e99d3']},'disc':{'serial':'SLUS-01378','match':'spiderman2enterelectro','exclude':''},'note':'Necesita el disco SLUS-01378 (EE. UU., Rev 1) y la BIOS SCPH-1001 (EE. UU.). Una copia europea no sirve. '+SETUP_KIT},
 {'name':'Spyro the Dragon (OpenPete)','repository':'web/openpete','folderName':'OpenPete','category':'PlayStation','kit':True,'setup':'openpete','web':{'kind':'openpete'},'cover_title':'Spyro the Dragon','disc':{'serial':'SCUS-94228','match':'spyrothedragon','exclude':''},'note':'Descarga de openpete.com (se verifica el SHA-256 publicado). Necesita el disco NTSC-U SCUS-94228. Compila el juego desde el disco en el primer inicio, dentro del SDK de KDE de Flatpak.'},
 {'name':'Crash Team Racing: Turbocharged','repository':'web/ctr-turbocharged','folderName':'CTRTurbocharged','category':'PlayStation','setup':'ctr','web':{'kind':'ctr'},'cover_title':'CTR - Crash Team Racing','disc':{'serial':'SCUS-94426','match':'crashteamracing','exclude':''},'note':'Descarga de ctr.cmzi.uk (el sitio no publica hash; se comprueba el tamaño). Necesita el BIN crudo MODE2/2352 del disco NTSC-U SCUS-94426, que se copia como ctr-u.bin en ~/.local/share/ctr-turbocharged.'},
]
BUILTIN+=[
 {'name':'Naruto: The Broken Bond (PC Port)','repository':'Auremana666/Naruto-The-Broken-Bond-PC-Port','folderName':'NarutoBrokenBond-PCPort','category':'Xbox 360','cover_title':'Naruto - The Broken Bond','note':'Windows con Proton. Permite elegir la ISO de Xbox 360 desde Deck Library. Ejecución en Steam Deck experimental; consultar los requisitos y las incidencias del proyecto.'},
 {'name':'Naruto: The Broken Bond (Recomp)','repository':'jorjbarbosa/broken-bond-recomp','folderName':'NarutoBrokenBond-Recomp','category':'Xbox 360','cover_title':'Naruto - The Broken Bond','note':'Windows con Proton. Requiere archivos extraídos con default.xex de la revisión admitida; Deck Library comprueba Title ID y SHA-256 y abre el lanzador correcto.'},
 {'name':'Time Crisis','repository':'spacestate1/namco22-decompile','folderName':'TimeCrisis','category':'Arcade','cover_title':'Time Crisis','game_title':'Time Crisis','note':'Instala el AppImage de Time Crisis. Usa timecris.zip de MAME 0.271 o posterior.'},
 {'name':'Spider-Man: Edge of Time (Project 2099)','repository':'GenryTheFox0/Project-2099','folderName':'project2099','category':'Xbox 360','setup':'project2099','cover_title':'Spider-Man - Edge of Time','note':'Instala o actualiza con el instalador y los datos oficiales. Requiere una copia propia de Xbox 360. La versión PS3 no es compatible.'},
 {'name':'The Legend of Zelda: The Minish Cap','repository':'999sian/tmc','folderName':'TheLegendOfZeldaTheMinishCap-ProjectPicori','category':'Game Boy Advance','setup':'rom','cover_title':'Legend of Zelda, The - The Minish Cap',
  'rom':{'systems':['gba'],'sizes':[16777216],'sha1':{'cff199b36ff173fb6faf152653d1bccf87c26fb7':'baserom_eu.gba','b4bd50e4131b027c334547b4524e2dbbd4227130':'baserom.gba','6c5404a1effb17f481f352181d0f1c61a2765c5d':'baserom_jp.gba'},'name':'Minish Cap (USA, Europa o Japón)'},
  'note':'Project Picori, port nativo. Necesita la ROM de GBA (se reconoce por SHA-1, sea cual sea el nombre del archivo); la edición europea incluye el texto en español.'},
 {'name':'The Legend of Zelda: A Link to the Past','repository':'snesrev/zelda3','folderName':'Zelda3-LinkToThePast','category':'Super Nintendo','kit':True,'setup':'zelda3','executable':'zelda3','web':{'kind':'zelda3'},'cover_title':'Legend of Zelda, The - A Link to the Past',
  'rom':{'systems':['snes','sfc'],'sizes':[1048576,1049088],'sha1':{'6d4f10a8b10e10dbe624cb23cf03b88bb8252973':'zelda3.sfc'},'strip_header':True,'name':'A Link to the Past (USA, versión 1.0)'},
  'note':'Reimplementación nativa en C (snesrev/zelda3). Se compila en la Deck dentro del SDK de KDE y necesita la ROM USA: se acepta con o sin el encabezado de 512 bytes. No existe versión oficial en español.'},
 {'name':'The Legend of Zelda: The Wind Waker HD','repository':'ZeldaWWHDRecomp/ZeldaWWHDRecomp','folderName':'WindWakerHD','category':'Wii U','setup':'wwhd','cover_title':'Legend of Zelda, The - The Wind Waker HD',
  'wiiu':{'title':'wind waker hd','exts':['.wux','.wud','.wua'],'name':'Wind Waker HD (disco de Wii U)'},
  'note':'Port nativo por recompilación. Necesita el disco de Wii U (.wux/.wud/.wua) y, para .wux/.wud, la clave del disco y la clave común, que se leen de keys.txt de EmuDeck y solo se usan en archivos temporales. La versión USA incluye español.'},
 {'name':'The Legend of Zelda: Ocarina of Time (Longshot, Switch 2)','repository':'web/longshot','folderName':'Longshot','category':'Nintendo Switch 2','setup':'longshot','web':{'kind':'longshot'},'cover_title':'Legend of Zelda, The - Ocarina of Time','game_title':'The Legend of Zelda: Ocarina of Time',
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación nativa de la versión de Switch 2, publicada en git.magicbean.dev (se verifica el SHA-256 de la publicación estable). Necesita el .nup o los archivos extraídos de la copia propia del juego; el constructor la convierte en la Deck y tarda más de una hora.'},
 {'name':'Super Smash Bros. Ultimate (OpenSmash)','repository':'OpenSmash-Ultimate/OpenSmash-Ultimate','folderName':'OpenSmash-Ultimate','category':'Switch','cover_title':'Super Smash Bros. Ultimate','game_title':'Super Smash Bros. Ultimate','supported_os':['linux','windows'],
  'note':'Experimental en Linux. El lanzador arma el juego con una copia propia de la versión 13.0.5; puede tardar horas.'},
 # Verified Nintendo Switch 2 static recompilations and native ports (BYOC: require user's own dump / .nup)
 {'name':'Donkey Kong Bananza (DKB Recomp)','repository':'Lucas-blip-png/dkb-pc-recomp','folderName':'DonkeyKongBananza-DKBRecomp','category':'Nintendo Switch 2','cover_title':'Donkey Kong Bananza','game_title':'Donkey Kong Bananza','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática nativa de Donkey Kong Bananza (Switch 2) con renderizador Vulkan y soporte para Windows y Linux. Requiere volcado propio (.nup o exefs/romfs).'},
 {'name':'Mario Kart World (mkw-recomp)','repository':'adriadam10/mkw-recomp','folderName':'MarioKartWorld-Recomp','category':'Nintendo Switch 2','cover_title':'Mario Kart World','game_title':'Mario Kart World','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática de Mario Kart World (Switch 2) a programa nativo con traducción NVN2 a Vulkan/SPIR-V. Requiere copia propia.'},
 {'name':'Mario Kart World (MKW-THWOMP)','repository':'STS78721/MKW-THWOMP','folderName':'MarioKartWorld-THWOMP','category':'Nintendo Switch 2','cover_title':'Mario Kart World','game_title':'Mario Kart World','supported_os':['windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática alternativa de Mario Kart World (Switch 2) con Vulkan para Windows (ejecutable en Deck vía Proton). Requiere copia propia.'},
 {'name':'Pokémon Pokopia (Recompia)','repository':'Dittobyte/Recompia','folderName':'PokemonPokopia-Recompia','category':'Nintendo Switch 2','cover_title':'Pokemon Pokopia','game_title':'Pokémon Pokopia','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación nativa de Pokémon Pokopia (Switch 2) con soporte para Windows, Linux y Steam Deck. Requiere volcado propio.'},
 {'name':'Pokémon Pokopia (switch2-recomp)','repository':'drakolordx7/switch2-recomp','folderName':'PokemonPokopia-Switch2Recomp','category':'Nintendo Switch 2','cover_title':'Pokemon Pokopia','game_title':'Pokémon Pokopia','supported_os':['windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Pipeline y lanzador de recompilación estática de títulos Switch 2 (incluye Pokémon Pokopia) con Vulkan 1.3. Requiere copia propia.'},
 {'name':'Orbitals (Liftoff)','repository':'Dimi-Sama/OrbitalsPCRecomp','folderName':'Orbitals-Liftoff','category':'Nintendo Switch 2','cover_title':'Orbitals','game_title':'Orbitals','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Port nativo no oficial de Orbitals (Switch 2) para Windows, Linux y Steam Deck (AppImage) mediante recompilación estática. Requiere copia propia (.nup).'},
 {'name':'Orbitals (SteelTemple ORBIT)','repository':'STS78721/ORBIT','folderName':'Orbitals-ORBIT','category':'Nintendo Switch 2','cover_title':'Orbitals','game_title':'Orbitals','supported_os':['windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática en Rust de Orbitals (Switch 2) para Windows (Proton en Deck). Requiere copia propia.'},
 {'name':'Metroid Prime 4: Beyond (mp4-recomp)','repository':'linuxopt/mp4-recomp','folderName':'MetroidPrime4-Recomp','category':'Nintendo Switch 2','cover_title':'Metroid Prime 4: Beyond','game_title':'Metroid Prime 4: Beyond','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática de Metroid Prime 4: Beyond con AppImage autocontenido para Linux y Steam Deck. Requiere copia propia.'},
 {'name':'Metroid Prime 4: Beyond (PC Recomp)','repository':'jaigner-hub/metroid-prime-4-recomp','folderName':'MetroidPrime4-PCRecomp','category':'Nintendo Switch 2','cover_title':'Metroid Prime 4: Beyond','game_title':'Metroid Prime 4: Beyond','supported_os':['windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática alternativa de Metroid Prime 4: Beyond para Windows (Proton en Deck). Requiere copia propia.'},
 {'name':'The Legend of Zelda: Ocarina of Time (NX2navi)','repository':'tangerineturtle1/NX2navi','folderName':'OcarinaOfTime-NX2navi','category':'Nintendo Switch 2','cover_title':'Legend of Zelda, The - Ocarina of Time','game_title':'The Legend of Zelda: Ocarina of Time','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Port nativo de Ocarina of Time (Switch 2) con soporte para PC y Steam Deck. Requiere volcado propio.'},
 {'name':'The Legend of Zelda: Ocarina of Time (Hookshot)','repository':'ItsNotRexed/Hookshot','folderName':'OcarinaOfTime-Hookshot','category':'Nintendo Switch 2','cover_title':'Legend of Zelda, The - Ocarina of Time','game_title':'The Legend of Zelda: Ocarina of Time','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación nativa de Ocarina of Time (Switch 2) para Windows y Linux. Requiere volcado propio.'},
 {'name':'The Legend of Zelda: Ocarina of Time (Echora)','repository':'Mars7x/echora','folderName':'OcarinaOfTime-Echora','category':'Nintendo Switch 2','cover_title':'Legend of Zelda, The - Ocarina of Time','game_title':'The Legend of Zelda: Ocarina of Time','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación experimental nativa de Ocarina of Time (Switch 2) para Windows y Linux. Requiere volcado propio.'},
 {'name':'Fire Emblem: Fortune’s Weave (EmblemWeave)','repository':'XiONDiGiTaL/EmblemWeave','folderName':'FireEmblemFortunesWeave-EmblemWeave','category':'Nintendo Switch 2','cover_title':"Fire Emblem: Fortune's Weave",'game_title':"Fire Emblem: Fortune's Weave",'supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Lanzador y recompilación nativa de Fire Emblem: Fortune’s Weave (Switch 2). Requiere copia propia.'},
 {'name':'Hyrule Warriors: Age of Imprisonment (Age of Decomp)','repository':'iCosiSenpai/age-of-decomp','folderName':'HyruleWarriorsAgeOfImprisonment','category':'Nintendo Switch 2','cover_title':'Hyrule Warriors: Age of Imprisonment','game_title':'Hyrule Warriors: Age of Imprisonment','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Compilación nativa para Windows y Linux de Hyrule Warriors: Age of Imprisonment (Switch 2). Requiere volcado propio.'},
 {'name':'Kirby Air Riders (kar-ns2-recomp)','repository':'Duck912/kar-ns2-recomp','folderName':'KirbyAirRiders-Recomp','category':'Nintendo Switch 2','cover_title':'Kirby Air Riders','game_title':'Kirby Air Riders','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática de Kirby Air Riders (Switch 2) con NVN-HLE. Requiere volcado propio.'},
 {'name':'Kirby and the Forgotten Land (Inhale)','repository':'mario-ttide/Inhale','folderName':'KirbyForgottenLand-Inhale','category':'Nintendo Switch 2','cover_title':'Kirby and the Forgotten Land','game_title':'Kirby and the Forgotten Land','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Port nativo de Kirby and the Forgotten Land (Switch 2 Edition). Requiere copia propia.'},
 {'name':'Yoshi and the Mysterious Book (YATMB)','repository':'STS78721/YATMB','folderName':'YoshiMysteriousBook-YATMB','category':'Nintendo Switch 2','cover_title':'Yoshi and the Mysterious Book','game_title':'Yoshi and the Mysterious Book','supported_os':['windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática en Rust de Yoshi and the Mysterious Book (Switch 2). Requiere copia propia.'},
 {'name':'Splatoon Raiders (SPR Recomp)','repository':'Elie-0066/SPR-Recomp-Project','folderName':'SplatoonRaiders-Recomp','category':'Nintendo Switch 2','cover_title':'Splatoon Raiders','game_title':'Splatoon Raiders','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática no oficial de Splatoon Raiders (Switch 2). Requiere copia propia.'},
 {'name':'Star Fox (SpaceAnimalsRecomp)','repository':'SerenityG4K/SpaceAnimalsRecomp','folderName':'StarFox-Switch2-Recomp','category':'Nintendo Switch 2','cover_title':'Star Fox','game_title':'Star Fox (Switch 2)','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática nativa de Star Fox (Switch 2). Requiere volcado propio.'},
 {'name':'The Legend of Zelda: Tears of the Kingdom (NS2E)','repository':'conongnang/totk-sw2-recomp','folderName':'ZeldaTotK-NS2E','category':'Nintendo Switch 2','cover_title':'Legend of Zelda, The - Tears of the Kingdom','game_title':'The Legend of Zelda: Tears of the Kingdom','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática de The Legend of Zelda: Tears of the Kingdom (Switch 2 Edition). Requiere copia propia.'},
 {'name':'Xenoblade Chronicles: Definitive Edition (NS2)','repository':'Duck912/xcde-ns2-recomp','folderName':'XenobladeDE-NS2','category':'Nintendo Switch 2','cover_title':'Xenoblade Chronicles: Definitive Edition','game_title':'Xenoblade Chronicles: Definitive Edition','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática de Xenoblade Chronicles: Definitive Edition (Switch 2). Requiere copia propia.'},
 {'name':'Xenoblade Chronicles 2 (NS2)','repository':'weile10000/xc2-ns2-recomp','folderName':'Xenoblade2-NS2','category':'Nintendo Switch 2','cover_title':'Xenoblade Chronicles 2','game_title':'Xenoblade Chronicles 2','supported_os':['linux','windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática de Xenoblade Chronicles 2 (Switch 2 Edition). Requiere copia propia.'},
 {'name':'Xenoblade Chronicles 3 (xc3-ns2-recomp)','repository':'MorpheusCode117/xc3-ns2-recomp','added_at':1797940800,'folderName':'Xenoblade3-NS2Recomp','category':'Nintendo Switch 2','cover_title':'Xenoblade Chronicles 3','game_title':'Xenoblade Chronicles 3','supported_os':['windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática de Xenoblade Chronicles 3 (Switch 2 Edition) para Windows con Vulkan (en la Deck, con Proton). Requiere volcado propio.'},
 {'name':'Xenoblade Chronicles 3 (XC3-PC-PORT)','repository':'leitoga/XC3-PC-PORT','added_at':1797940800,'folderName':'Xenoblade3-PCPort','category':'Nintendo Switch 2','cover_title':'Xenoblade Chronicles 3','game_title':'Xenoblade Chronicles 3','supported_os':['linux'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Herramientas de port nativo para Linux de Xenoblade Chronicles 3 (Switch 2 Edition), en AppImage. Requiere volcado propio.'},
 {'name':'Xenoblade Chronicles: Definitive Edition (xc1de-ns2-recomp)','repository':'MorpheusCode117/xc1de-ns2-recomp','added_at':1797940800,'folderName':'Xenoblade1DE-NS2Recomp','category':'Nintendo Switch 2','cover_title':'Xenoblade Chronicles: Definitive Edition','game_title':'Xenoblade Chronicles: Definitive Edition','supported_os':['windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática de Xenoblade Chronicles: Definitive Edition (Switch 2 Edition) para Windows con Vulkan (en la Deck, con Proton). Requiere volcado propio.'},
 {'name':'Xenoblade Chronicles: Definitive Edition (XC1-PC-PORT)','repository':'leitoga/XC1-PC-PORT','added_at':1797940800,'folderName':'Xenoblade1DE-PCPort','category':'Nintendo Switch 2','cover_title':'Xenoblade Chronicles: Definitive Edition','game_title':'Xenoblade Chronicles: Definitive Edition','supported_os':['linux'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Herramientas de port nativo para Linux de Xenoblade Chronicles: Definitive Edition (Switch 2 Edition), en AppImage. Requiere volcado propio.'},
 {'name':'Xenoblade Chronicles 2 (XC2Recomp)','repository':'nyx2sw/XC2Recomp','added_at':1797940800,'folderName':'Xenoblade2-XC2Recomp','category':'Nintendo Switch 2','cover_title':'Xenoblade Chronicles 2','game_title':'Xenoblade Chronicles 2','supported_os':['linux', 'windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Port comunitario de Xenoblade Chronicles 2 (Switch 2 Edition) para Linux y Windows, con ajustes de PC. Requiere volcado propio.'},
 {'name':'Xenoblade Chronicles 2 (xc2-ns2-recomp, NVN-HLE)','repository':'Duck912/xc2-ns2-recomp','added_at':1797940800,'folderName':'Xenoblade2-NS2Recomp-NVNHLE','category':'Nintendo Switch 2','cover_title':'Xenoblade Chronicles 2','game_title':'Xenoblade Chronicles 2','supported_os':['windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática de Xenoblade Chronicles 2 (Switch 2 Edition) para Windows con NVN-HLE (en la Deck, con Proton). Requiere volcado propio.'},
 {'name':'Xenoblade Chronicles 2 (XC2-PC-PORT)','repository':'leitoga/XC2-PC-PORT','added_at':1797940800,'folderName':'Xenoblade2-PCPort','category':'Nintendo Switch 2','cover_title':'Xenoblade Chronicles 2','game_title':'Xenoblade Chronicles 2','supported_os':['linux'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Herramientas de port nativo para Linux de Xenoblade Chronicles 2 (Switch 2 Edition), en AppImage. Requiere volcado propio.'},
 {'name':'Xenoblade Chronicles X: Definitive Edition (XCX-PC-PORT)','repository':'leitoga/XCX-PC-PORT','added_at':1797940800,'folderName':'XenobladeXDE-PCPort','category':'Nintendo Switch 2','cover_title':'Xenoblade Chronicles X: Definitive Edition','game_title':'Xenoblade Chronicles X: Definitive Edition','supported_os':['linux'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Herramientas de port nativo para Linux de Xenoblade Chronicles X: Definitive Edition (Switch 2 Edition), en AppImage. Requiere volcado propio.'},
 {'name':'Lanzador de recompilaciones de Xenoblade (UNBURGER)','repository':'rsc-pl/UNBURGER-Xenoblade-Recomp-Launcher','added_at':1797940800,'folderName':'Xenoblade-Recomp-Launcher','category':'Nintendo Switch 2','cover_title':'Xenoblade Chronicles','game_title':'Xenoblade Chronicles','supported_os':['linux'],
  'note':'Lanzador nativo para Linux de las recompilaciones de Xenoblade (varios juegos de Switch 2 Edition): recompila, prepara shaders y aplica mejoras gráficas. Requiere volcados propios.'},
 {'name':'The Legend of Zelda: Ocarina of Time (TOoT-R)','repository':'Unkn0wnAli4n/TOoT-R','added_at':1797940800,'folderName':'OcarinaOfTime-TOoTR','category':'Nintendo Switch 2','cover_title':'The Legend of Zelda: Ocarina of Time','game_title':'The Legend of Zelda: Ocarina of Time','supported_os':['linux', 'windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Port nativo de Ocarina of Time (Switch 2) por recompilación estática, con instalador para Linux y Windows; su proyecto indica soporte para Steam Deck. Se arma con el juego propio.'},
 {'name':'The Legend of Zelda: Ocarina of Time (NX2navi, fork)','repository':'ZuanCrisp/NX2Navi-Zelda-OOT-Port','added_at':1797940800,'folderName':'OcarinaOfTime-NX2naviFork','category':'Nintendo Switch 2','cover_title':'The Legend of Zelda: Ocarina of Time','game_title':'The Legend of Zelda: Ocarina of Time','supported_os':['windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Variante comunitaria de NX2navi (Ocarina of Time de Switch 2, versión 1.1.1) para Windows (en la Deck, con Proton). Requiere volcado propio.'},
 {'name':'Orbitals (Starfall)','repository':'asomimlrxd/Starfall','added_at':1797940800,'folderName':'Orbitals-Starfall','category':'Nintendo Switch 2','cover_title':'Orbitals','game_title':'Orbitals','supported_os':['linux', 'windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Fork de Liftoff, el port nativo para PC de Orbitals (Switch 2) por recompilación estática. Requiere copia propia; no incluye archivos del juego.'},
 {'name':'The Legend of Zelda: Breath of the Wild (WildWinds)','repository':'STS78721/WildWinds','added_at':1797940800,'folderName':'BreathOfTheWild-WildWinds','category':'Nintendo Switch 2','cover_title':'The Legend of Zelda: Breath of the Wild','game_title':'The Legend of Zelda: Breath of the Wild','supported_os':['linux', 'windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática de Breath of the Wild (Switch 2 Edition, v1.9.0) con Vulkan 1.3, en AppImage para Linux y versión para Windows; su proyecto menciona Steam Deck. Requiere volcado propio.'},
 {'name':'Mario Tennis Fever (mtf-recomp)','repository':'AngeloAscheri/mario-tennis-fever-recomp','added_at':1797940800,'folderName':'MarioTennisFever-Recomp','category':'Nintendo Switch 2','cover_title':'Mario Tennis Fever','game_title':'Mario Tennis Fever','supported_os':['linux'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Recompilación estática de Mario Tennis Fever (Switch 2) a programa nativo, en AppImage para Linux. Requiere volcado propio.'},
 {'name':'Star Fox (Gyroship)','repository':'Gelules/Gyroship','added_at':1797940800,'folderName':'StarFox-Gyroship','category':'Nintendo Switch 2','cover_title':'Star Fox','game_title':'Star Fox','supported_os':['windows'],
  'original_data':{'kind':'nup','destination':'game'},
  'note':'Port para PC de Star Fox (Switch 2) pensado para speedrun, para Windows (en la Deck, con Proton). Requiere volcado propio.'},
 {'name':'Switch2RECOMP (MZ Labs)','repository':'SwitchRECOMP-Dev/Switch2RECOMP','folderName':'Switch2RECOMP','category':'Nintendo Switch 2','cover_title':'Switch2RECOMP','game_title':'Switch2RECOMP','supported_os':['linux','windows'],
  'note':'Recompilador estático base para títulos de Switch y Switch 2 (Windows y Linux, OpenGL/Vulkan). Herramienta BYOC: requiere archivos propios.'},
 {'name':'Switch2RECOMP-turbo','repository':'ChrisColeTech/Switch2RECOMP-turbo','folderName':'Switch2RECOMP-turbo','category':'Nintendo Switch 2','cover_title':'Switch2RECOMP-turbo','game_title':'Switch2RECOMP-turbo','supported_os':['linux','windows'],
  'note':'Fork comunitario optimizado de Switch2RECOMP con soporte ampliado de formatos y Vulkan para Linux y Windows.'},
 # Grand Theft Auto VI / Xbox Series X|S experimental compatibility runner (public GitHub repo; direct DMCA'd forks excluded)
 {'name':'Grand Theft Auto VI · XSEmu (Xbox Series GDK Runner)','repository':'zortos293/XSEmu','folderName':'GTAVI-XSEmu','category':'Xbox Series','cover_title':'Grand Theft Auto VI','game_title':'Grand Theft Auto VI','supported_os':['windows'],
  'note':'Lanzador experimental de código abierto (zortos293/XSEmu) para capas de compatibilidad GDK de Xbox Series X|S usadas por la comunidad con GTA VI (gestión de carpetas, caché de shaders y partidas; Proton en Steam Deck). Los repositorios directos de ports fueron retirados por DMCA; requiere archivos propios.'},
 # GTA VI launchers with a Linux build or documented handheld support (Steam Deck, Gamescope, Proton)
 {'name':'Grand Theft Auto VI · ViceLauncher','repository':'LuckyHead11/ViceLauncher','added_at':1797940800,'folderName':'GTAVI-ViceLauncher','category':'Xbox Series','cover_title':'Grand Theft Auto VI','game_title':'Grand Theft Auto VI','supported_os':['linux', 'windows'],
  'note':'Lanzador de ports de GTA VI para PC con versión nativa para Linux en AppImage; su proyecto documenta Steam Deck, Gamescope y Proton. Instala, compila y ejecuta los ports con la copia propia del juego.'},
 {'name':'Grand Theft Auto VI · DVR Launcher','repository':'godfathermurphy/DVR-Launcher','added_at':1797940800,'folderName':'GTAVI-DVRLauncher','category':'Xbox Series','cover_title':'Grand Theft Auto VI','game_title':'Grand Theft Auto VI','supported_os':['linux', 'windows'],
  'note':'Lanzador de ports de GTA VI con versión para Linux en AppImage y selección de Proton: lista de ports, instalación, mods y progreso entre ports. Requiere la copia propia del juego.'},
 {'name':'Grand Theft Auto VI · VI-Launcher','repository':'Benflex1/VI-Launcher','added_at':1797940800,'folderName':'GTAVI-VILauncher','category':'Xbox Series','cover_title':'Grand Theft Auto VI','game_title':'Grand Theft Auto VI','supported_os':['linux'],
  'note':'Lanzador y gestor de runtimes de compatibilidad de Xbox Series para Linux, en AppImage. No incluye archivos del juego ni runtimes: se importan.'},
 {'name':'Grand Theft Auto VI · leek launcher','repository':'iSkuffed/leek-launcher','added_at':1797940800,'folderName':'GTAVI-LeekLauncher','category':'Xbox Series','cover_title':'Grand Theft Auto VI','game_title':'Grand Theft Auto VI','supported_os':['linux'],
  'note':'Lanzador de GTA VI para Linux (AppImage o Flatpak) con menús estilo consola, selector de Proton y opciones DLSS/FSR/XeSS. Requiere la copia propia del juego.'},
 {'name':'Grand Theft Auto VI · Lucid','repository':'Cryptorial0/Lucid','added_at':1797940800,'folderName':'GTAVI-Lucid','category':'Xbox Series','cover_title':'Grand Theft Auto VI','game_title':'Grand Theft Auto VI','supported_os':['linux', 'windows'],
  'note':'Lanzador, gestor de mods y de partidas compartidas para las versiones de compatibilidad de GTA VI, con versión para Linux en AppImage. Requiere la copia propia del juego.'},
 {'name':'Grand Theft Auto VI · Paddock','repository':'AismelMult/paddock','added_at':1797940800,'folderName':'GTAVI-Paddock','category':'Xbox Series','cover_title':'Grand Theft Auto VI','game_title':'Grand Theft Auto VI','supported_os':['windows'],
  'note':'Lanzador de ports de GTA VI para Windows y Linux, con soporte de Gamescope y Proton según su proyecto; en la Deck se usa con Proton. Requiere la copia propia del juego.'},
]

PLATFORMS={'nintendo switch 2':'Switch 2','switch 2':'Switch 2','switch2':'Switch 2','xbox series':'Xbox Series','xbox series x|s':'Xbox Series','playstation 3':'PlayStation 3','ps3':'PlayStation 3','playstation 2':'PlayStation 2','ps2':'PlayStation 2','playstation portable':'PSP','psp':'PSP','playstation':'PlayStation','ps1':'PlayStation','psx':'PlayStation','switch':'Switch','gamecube':'GameCube','gcn':'GameCube','wii u':'Wii U','wiiu':'Wii U','wii':'Wii','nintendo 64':'Nintendo 64','n64':'Nintendo 64','game boy advance':'Game Boy Advance','gba':'Game Boy Advance','super nintendo':'Super Nintendo','snes':'Super Nintendo','nintendo ds':'Nintendo DS','nds':'Nintendo DS','nintendo':'Nintendo','xbox 360':'Xbox 360','x360':'Xbox 360','og xbox':'Xbox','xbox':'Xbox','rexglue':'Xbox 360'}

def platform_for(category):
    low=str(category).lower()
    for key in sorted(PLATFORMS,key=len,reverse=True):
        if key in low:return PLATFORMS[key]
    return ''

def parse_repository(text):
    """owner/repo from `owner/repo` or any github.com URL; None when it is something else."""
    text=str(text).strip()
    match=re.fullmatch(r'(?:https://github\.com/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?(?:/.*)?',text)
    repo=match[1]+'/'+match[2] if match else ''
    return repo if valid_repository(repo) else None

BIOS_SIZE=524288

def find_bios(sha256,home=None,paths=()):
    """First BIOS file whose SHA-256 matches, searching the usual EmuDeck folders; '' when none."""
    home=pathlib.Path(home or pathlib.Path.home());wanted={h.lower() for h in sha256}
    for file in map(pathlib.Path,filter(None,paths)):
        try:
            if file.is_file() and file.stat().st_size==BIOS_SIZE and sha256_file(file) in wanted:return str(file)
        except OSError:pass
    roots=[home/'Emulation/bios',home/'.config/EmuDeck/bios']
    try:
        from .installations import emudeck_paths
        roots.insert(0,pathlib.Path(emudeck_paths(home)['root'])/'bios')
    except (OSError,KeyError):pass
    for root in dict.fromkeys(roots):
        try:files=[f for f in sorted(root.glob('*'))+sorted(root.glob('*/*')) if f.is_file() and f.stat().st_size==BIOS_SIZE]
        except OSError:continue
        for file in files:
            try:
                if sha256_file(file) in wanted:return str(file)
            except OSError:continue
    return ''

KNOWN_BIOS={'71af94d1e47a68c11e8fdb9f8368040601514a42a5a399cda48c7d3bff1e99d3':'SCPH-1001 (EE. UU.)','1faaa18fa820a0225e488d9f086296b8e6c46df739666093987ff7d8fd352c09':'SCPH-5502 o 5552 (Europa)'}

def kit_bios(folder):
    """The BIOS this version of a kit is built from, as its own files declare it, or None. It can change from one release to the next."""
    import tomllib
    folder=pathlib.Path(folder)
    def read(relative):
        path=(folder/str(relative)).resolve()
        if not path.is_relative_to(folder.resolve()):return {}
        try:return tomllib.loads(path.read_text(encoding='utf-8'))
        except (OSError,ValueError):return {}
    def table(value,*names):
        for name in names:value=value.get(name) if isinstance(value,dict) else None
        return value if isinstance(value,dict) else {}
    chosen=table(read('game.toml'),'recompiler').get('bios_config');label=pathlib.PurePosixPath(str(chosen or '')).stem
    digest=table(read(chosen),'program','image').get('sha256') if chosen else ''
    if not digest:
        declared=table(read('project-manifest.toml'),'bios');digest=declared.get('sha256');label=str(declared.get('profile') or label)
    digest=str(digest or '').lower()
    return {'name':KNOWN_BIOS.get(digest,label or 'PlayStation'),'sha256':[digest]} if re.fullmatch(r'[0-9a-f]{64}',digest) else None

def refresh_kit(store,repository,home=None):
    """Bring the receipt of an installed kit up to date with the BIOS its files ask for. Returns the record."""
    saved=records(store);record=saved.get(repository)
    if not record or record.get('setup')!='kit':return record
    try:bios=kit_bios(folder_for(record,home))
    except ValueError:return record
    if bios and bios['sha256']!=(record.get('bios') or {}).get('sha256'):
        record['bios']=bios;atomic_json(store.root/'ports.json',saved)
    return record

def find_disc(spec,games):
    """A library disc whose SYSTEM.CNF serial equals spec['serial'] (BIN, ISO or CUE only). Returns {name, source, cue, bin} or None."""
    for game in games:
        name,source=(game,'') if isinstance(game,str) else game
        path=pathlib.Path(source) if source else None
        if path is None or path.suffix.lower() not in ('.cue','.bin','.iso','.img'):continue
        if ps1_serial(path)!=spec.get('serial'):continue
        cue=path if path.suffix.lower()=='.cue' else next((c for c in (path.with_suffix('.cue'),path.with_suffix('.CUE')) if c.is_file()),None)
        binary=path
        if path.suffix.lower()=='.cue':
            match=re.search(r'FILE\s+"([^"]+)"',path.read_text(errors='replace'));binary=path.parent/match[1] if match else None
        return {'name':name,'source':str(path),'cue':str(cue) if cue else '','bin':str(binary) if binary else ''}
    return None

def match_rom(spec,path):
    path=pathlib.Path(path)
    try:
        sizes=set(spec.get('sizes',[]))
        if not path.is_file() or path.stat().st_size>max(sizes or {64*1024*1024}) or sizes and path.stat().st_size not in sizes:return None
        data=path.read_bytes();header=len(data)%1024==512 and spec.get('strip_header',False)
        digest=hashlib.sha1(data[512:] if header else data).hexdigest()
        target={k.lower():v for k,v in spec.get('sha1',{}).items()}.get(digest)
        if target:return {'path':str(path),'target':target,'header':header}
    except OSError:pass
    return None

def find_rom(spec,home=None,paths=()):
    """A ROM by SHA-1 in the EmuDeck system folders, whatever its name. Returns {path, target, header} or None.

    `sha1` maps hash -> the file name the port expects; with `strip_header` a 512-byte copier header is ignored for the hash.
    """
    home=pathlib.Path(home or pathlib.Path.home());roots=[home/'Emulation/roms'/system for system in spec.get('systems',[])]
    for path in filter(None,paths):
        found=match_rom(spec,path)
        if found:return found
    try:
        from .installations import emudeck_paths
        roots.extend(pathlib.Path(emudeck_paths(home)['roms'])/system for system in spec.get('systems',[]))
    except (OSError,KeyError):pass
    for root in dict.fromkeys(roots):
        if not root.is_dir():continue
        for path in sorted(root.rglob('*')):
            found=match_rom(spec,path)
            if found:return found
    return None

def keys_file(home=None):
    home=pathlib.Path(home or pathlib.Path.home())
    return next((f for f in (home/'Emulation/bios/sysdata/keys.txt',home/'Emulation/bios/keys.txt',home/'.local/share/Cemu/keys.txt') if f.is_file()),None)

def wiiu_keys(title,region,home=None):
    """(disc key, common key) as hex strings from Cemu's keys.txt, matched by the comment next to each key; None when missing."""
    path=keys_file(home);disc=common=None
    if path is None:return None,None
    for line in path.read_text(errors='replace').splitlines():
        match=re.match(r'\s*([0-9a-fA-F]{32})\s*#\s*(.*)',line)
        if not match:continue
        key,comment=match[1],match[2].strip().lower()
        if title in comment and '['+region.lower()+',' in comment and 'wud' in comment and not disc:disc=key
        if comment.startswith(COMMON_KEY_COMMENT) and not common:common=key
    return disc,common

def find_wiiu_image(spec,games):
    for game in games:
        name,source=(game,'') if isinstance(game,str) else game
        low=(name+' '+source).lower()
        if spec['title'] in low and pathlib.Path(source).suffix.lower() in spec['exts'] and pathlib.Path(source).is_file():return source
    return ''

def requirements(item,games,home=None):
    """Lines (ok, text) describing what a port still needs, from what the library already has.

    `games` holds names or (name, source) pairs. A disc is matched by its serial when the source is a readable image;
    otherwise by Redump-style name, in which case ok is None (only a name check was possible).
    """
    lines=[];inputs=item.get('inputs') or {};games=[*games,*[(pathlib.Path(p).name,p) for k,p in inputs.items() if k in ('disc','wiiu') and p]]
    if item.get('repository','').casefold()=='revivedx/savagewindrecomp':
        from .switch_port import prepared,data_root
        if prepared(item,home):return [(True,'Juego compilado encontrado: '+str(data_root(item,home))) ]
    built=folder_for(item,home)/'game/longshot_options.ini' if item.get('setup')=='longshot' else None
    if built and built.is_file():lines.append((True,'Juego de Longshot ya compilado en '+str(built.parent)))
    elif item.get('original_data'):
        from .original_data import validate,find_source
        try:
            if item['original_data'].get('kind')=='xbox360-dante':
                from .dante import find_source
                original=validate(find_source(item,games,home),item['original_data'])
            else:original=validate(find_source(item,games,home),item['original_data'])
            lines.append((True,('Juego identificado · Title ID '+item['original_data']['title_id']+' · ') + str(original) if item['original_data'].get('extract_iso') and pathlib.Path(original).is_file() else 'Archivos originales: '+str(original)))
        except (ValueError,OSError):
            message='Archivos originales pendientes: elegir el .nup del juego o la carpeta con exefs y romfs.' if item['original_data'].get('kind')=='nup' else 'Archivos originales pendientes: elegir la carpeta con exefs y romfs o convertir un XCI/NSP.' if item['original_data'].get('kind')=='switch-dump' else 'Archivos originales de Dante’s Inferno pendientes: elegir una ISO de Xbox 360 o una carpeta extraída con default.xex.' if item['original_data'].get('kind')=='xbox360-dante' else 'Archivos originales de Xbox pendientes: elegir la carpeta extraída'+(' o ISO/XISO.' if item['original_data'].get('iso') else '.')
            if item['original_data'].get('kind')=='xbox360':message='Archivos originales de Xbox 360 pendientes: elegir la ISO.' if item['original_data'].get('iso_only') else 'Archivos originales de Xbox 360 pendientes: elegir la ISO o una carpeta extraída con default.xex.' if item['original_data'].get('extract_iso') else 'Archivos originales de Xbox 360 pendientes: elegir la carpeta extraída con default.xex de la revisión admitida.'
            lines.append((False,message))
    if item.get('bios'):
        found=find_bios(item['bios'].get('sha256',[]),home,[inputs.get('bios')])
        lines.append((True,'BIOS '+item['bios'].get('name','')+': encontrada en '+found) if found else (False,'BIOS '+item['bios'].get('name','')+': no se encontró un archivo con el hash exacto.'))
    if item.get('rom'):
        found=find_rom(item['rom'],home,[inputs.get('rom')])
        lines.append((True,'ROM '+item['rom'].get('name','')+': encontrada en '+found['path']) if found else (False,'ROM '+item['rom'].get('name','')+': no se encontró un archivo con el SHA-1 exacto en las carpetas de EmuDeck.'))
    if item.get('wiiu'):
        image=find_wiiu_image(item['wiiu'],games)
        lines.append((True,'Disco '+item['wiiu']['name']+': encontrado en '+image) if image else (False,'Disco '+item['wiiu']['name']+': no está en la biblioteca.'))
        if image and not image.lower().endswith('.wua'):
            region='USA' if '(usa' in image.lower() else 'EUR';disc,common=wiiu_keys(item['wiiu']['title'],region,home)
            lines.append((bool(disc and common),'Claves de Wii U ('+region+'): '+('encontradas en keys.txt.' if disc and common else 'faltan en keys.txt (clave del disco y clave común).')))
    disc=item.get('disc')
    if disc:
        exact=find_disc(disc,games)
        if exact:lines.append((True,'Disco '+disc['serial']+': encontrado «'+exact['name']+'» (serial verificado en el disco).'));return lines
        names=[g if isinstance(g,str) else g[0] for g in games]
        def key(name):return re.sub(r'[^a-z0-9]','',re.sub(r'\([^)]*\)|\[[^]]*\]','',name.lower()))
        match=[n for n in names if key(n).startswith(disc.get('match','\0')) and not (disc.get('exclude') and key(n).startswith(disc['exclude']))]
        usa=[n for n in match if '(USA' in n]
        if usa:lines.append((None,'Disco '+disc['serial']+': posible copia USA «'+usa[0]+'». Se confirma en el asistente, que exige el hash exacto de Redump.'))
        elif match:lines.append((False,'Disco '+disc['serial']+': la biblioteca solo tiene «'+match[0]+'», de otra región o en un formato que no se puede leer. El port exige la edición NTSC-U.'))
        else:lines.append((False,'Disco '+disc['serial']+': no hay una copia en la biblioteca; se necesita la edición NTSC-U.'))
    return lines

def valid_repository(repo):
    return isinstance(repo,str) and bool(REPOSITORY.fullmatch(repo)) and not any(part.strip('.')=='' for part in repo.split('/'))

def clean(item,category='',source=''):
    """A catalog entry reduced to the fields used here, or None when it is malformed."""
    if not isinstance(item,dict):return None
    repo=item.get('repository');folder=item.get('folderName') or item.get('folder') or ''
    if not valid_repository(repo):return None
    from .port_recipes import RECIPES
    item={**item,**RECIPES.get(repo.lower(),{})}
    if not isinstance(folder,str) or not FOLDER.fullmatch(folder):folder=re.sub(r'[^A-Za-z0-9._-]','',repo.split('/')[1]) or 'port'
    name=item.get('name');icon=item.get('appIconUrl') or item.get('icon');category=str(item.get('category') or item.get('list') or category)[:80];note=item.get('note')
    ai=item.get('ai') is True or bool(re.match(r'AI\b',category));category=re.sub(r'^AI\s*-?\s*','',category) if ai else category
    result={'name':name if isinstance(name,str) and 0<len(name)<=120 else repo,'repository':repo,'folder':folder,'icon':icon if isinstance(icon,str) and icon.startswith('https://') else '','list':category,'source':source,'ai':ai,'note':note[:400] if isinstance(note,str) else '','kit':item.get('kit') is True,'setup':item.get('setup') if item.get('setup') in ('kit','openpete','ctr','ctr_native','rom','zelda3','wwhd','project2099','original_data','b2recomp','dante','switch_launcher','longshot') else '','rom':item.get('rom') if isinstance(item.get('rom'),dict) else None,'wiiu':item.get('wiiu') if isinstance(item.get('wiiu'),dict) else None,'exe':next((v for v in (item.get('executable'),item.get('exe')) if isinstance(v,str) and v),''),'web':item.get('web') if isinstance(item.get('web'),dict) and item['web'].get('kind') in ('openpete','ctr','zelda3','longshot') else None,'cover_title':str(item.get('cover_title') or '')[:120],'bios':item.get('bios') if isinstance(item.get('bios'),dict) else None,'disc':item.get('disc') if isinstance(item.get('disc'),dict) else None}
    for field in ('preparation','source_note','asset_prefix','windows_exe','package_role','original_data','preserve','multi_appimage','runtime_status'):
        if field in RECIPES.get(repo.lower(),{}):result[field]=RECIPES[repo.lower()][field]
    for key in ('added_at','release_at','first_seen'):
        if type(item.get(key)) in (int,float) and item[key]>=0:result[key]=item[key]
    for key in ('game_title','catalog_slug','release_version','source_status'):
        if isinstance(item.get(key),str):result[key]=item[key][:160]
    if isinstance(item.get('description'),str):result['description']=item['description'][:600]
    fallback=item.get('icon_fallback')
    if isinstance(fallback,str) and fallback.startswith('https://'):result['icon_fallback']=fallback
    if isinstance(item.get('supported_os'),list):result['supported_os']=[v[:30] for v in item['supported_os'][:10] if isinstance(v,str)]
    return result

def parse_source(document,source=''):
    """Entries of a Quiver list file ({apps:[...]}) or a GithubLauncher list ({category:[...]})."""
    if not isinstance(document,dict):return []
    rows=[]
    if isinstance(document.get('apps'),list):
        rows=[clean(a,document.get('name',''),source) for a in document['apps'][:2000]]
    else:
        for category,apps in list(document.items())[:60]:
            if isinstance(apps,list):rows+=[clean(a,category,source) for a in apps[:2000]]
    return [r for r in rows if r]

def fetch_catalog(get=fetch_json,extra=()):
    """Quiver's community lists, GithubLauncher's list and any extra raw-GitHub sources, merged by repository."""
    found={}
    def add(rows):
        for item in rows:
            key=item['repository'].lower();previous=found.get(key)
            if previous is None:found[key]=item
            else:
                if item['source']=='PortIntegration':
                    # Preserve curated identities and finer platform categories from other sources.
                    for field in ('game_title','icon','source_status'):
                        if not previous.get(field) and item.get(field):previous[field]=item[field]
                    previous['source']=', '.join(dict.fromkeys([*previous['source'].split(', '),'PortIntegration']))
                    continue
                # GithubLauncher's categories are finer than Quiver's; its AI-assisted flag is kept.
                if item['source']=='GithubLauncher' and item['list']:previous['list']=item['list']

                for k in ('added_at','release_at','game_title','supported_os','catalog_slug','description','icon_fallback','release_version'):
                    if item.get(k):previous[k]=item[k]
                if item.get('source')=='Quiver actual':
                    previous['name']=item['name']
                    if item.get('icon'):previous['icon']=item['icon']
                previous['ai']=previous['ai'] or item['ai'];previous['source']=', '.join(dict.fromkeys(filter(None,[*previous['source'].split(', '),item['source']])))
    failures=0
    for url in (INDEX,GHL_LIST,*extra):
        if not url.startswith('https://raw.githubusercontent.com/'):continue
        try:document=get(url)
        except (OSError,ValueError):failures+=1;continue
        source=SOURCE_NAMES.get(url,'Personalizada')
        if isinstance(document,dict) and isinstance(document.get('lists'),list):
            for entry in document['lists'][:40]:
                location=entry.get('remoteLocation','') if isinstance(entry,dict) else ''
                if not location.startswith('https://raw.githubusercontent.com/'):continue
                try:add(parse_source(get(location),source))
                except (OSError,ValueError):continue
        else:add(parse_source(document,source))
    from . import catalog_sources
    try:add(catalog_sources.quiver(get,clean))
    except (OSError,ValueError,KeyError,TypeError):pass
    if get is fetch_json:
        try:add(catalog_sources.independent(fetch(catalog_sources.INDEPENDENT).decode(),clean))
        except (OSError,ValueError,UnicodeError):pass
        try:add(catalog_sources.portintegration(fetch(catalog_sources.PORTINTEGRATION).decode(),clean))
        except (OSError,ValueError,UnicodeError):pass
    try:catalog_sources.enrich_games(found.values(),get)
    except (OSError,ValueError,KeyError,TypeError):pass
    if not found and failures:raise OSError('No se pudo descargar ninguna fuente del catálogo.')
    return sorted(found.values(),key=lambda i:i['name'].casefold())

def merged(apps,preferences=None):
    """Remote catalog plus the built-in recommendations and the user's own repositories; the latter two win on conflicts."""
    # Cached catalog rows predate app upgrades. Reapply our current recipes so
    # new preparation flows appear immediately without waiting for a network refresh.
    current=[{**a,**clean(a,source=a.get('source',''))} for a in apps if clean(a)]
    result={a['repository'].lower():a for a in current}
    for raw,source in [(b,'Recomendado') for b in BUILTIN]+[(c,'Agregado') for c in (preferences or {}).get('custom_ports',[])]:
        item=clean(raw,'',source)
        if item:
            previous=result.get(item['repository'].lower(),{});result[item['repository'].lower()]={**previous,**{k:v for k,v in item.items() if v or k not in previous}}
    return sorted(result.values(),key=lambda i:i['name'].casefold())

ICON_LIMIT=12*1024*1024
ICON_RETRY_SECONDS=3600

def icon_path(store,item,get=None,force=False):
    """Cached icon or box art for a catalog entry, or '' when none is available. Network work: call off the GTK thread."""
    import hashlib
    from . import cover_provider
    from .port_patterns import CODENAME_REPOS,strip_port_noise
    folder=store.root/'catalog-icons';url=item.get('icon') or ''
    mapped=CODENAME_REPOS.get(str(item.get('repository','')).strip().lower())
    if not url:
        platform=(mapped[1] if mapped else '') or platform_for(item.get('list',''))
        if not platform:return ''
        resolved_title=item.get('cover_title') or item.get('game_title') or (mapped[0] if mapped else strip_port_noise(item['name']))
        key='cover:'+platform+':'+resolved_title
    else:key=url
    base=folder/hashlib.sha256(key.encode()).hexdigest()
    for suffix in ('.png','.jpg','.webp','.ico'):
        if (base.with_suffix(suffix)).exists():return str(base.with_suffix(suffix))
    missing=base.with_suffix('.none')
    if not force and missing.exists() and missing.read_bytes()==b'retry-v2' and time.time()-missing.stat().st_mtime<ICON_RETRY_SECONDS:return ''
    folder.mkdir(parents=True,exist_ok=True)
    def save(data):
        suffix='.png' if data.startswith(b'\x89PNG') else '.jpg' if data.startswith(b'\xff\xd8') else '.webp' if data[:4]==b'RIFF' else '.ico' if data[:4]==b'\x00\x00\x01\x00' else ''
        if not suffix:raise ValueError('imagen no reconocida')
        target=base.with_suffix(suffix);target.write_bytes(data);missing.unlink(missing_ok=True);return str(target)
    for candidate in dict.fromkeys(filter(None,(url,item.get('icon_fallback')))):
        try:return save(cover_provider.request(candidate,limit=ICON_LIMIT))
        except (OSError,ValueError):pass
    try:
        platform=(mapped[1] if mapped else '') or platform_for(item.get('list',''))
        if not platform:raise ValueError('sin plataforma para buscar portada')
        title=item.get('cover_title') or item.get('game_title') or (mapped[0] if mapped else strip_port_noise(re.sub(r'\s*\((?:PSX|PS1|PS2|N64)(?: recompilado)?\)\s*$','',item['name'])))
        rows=cover_provider.search(title,{'artwork_provider':'automatic','_artwork_platform':platform})
        row=next((r for r in rows if cover_provider.normalized(r['title'])==cover_provider.normalized(title)),None) or cover_provider.best_match(rows,title)
        if not row:raise ValueError('sin portada')
        return save(cover_provider.request(row['url'],limit=ICON_LIMIT))
    except (OSError,ValueError):
        missing.write_bytes(b'retry-v2');return ''

def catalog(store,force=False,get=fetch_json,extra=()):
    """Cached list; a failed refresh falls back to the previous copy."""
    path=store.root/'catalog-ports.json'
    try:cached=json.loads(path.read_text())
    except (OSError,ValueError):cached={}
    if not force and cached.get('schema')==5 and cached.get('apps') and time.time()-cached.get('time',0)<CACHE_SECONDS:return cached['apps']
    try:apps=fetch_catalog(get,extra)
    except (OSError,ValueError,KeyError):
        if cached.get('apps'):
            cached['offline']=True;atomic_json(path,cached);return cached['apps']
        bundled=pathlib.Path(__file__).resolve().parent.parent/'catalog/ports.json'
        if bundled.is_file():
            apps=parse_source(json.loads(bundled.read_text()),'Deck Library');atomic_json(path,{'schema':5,'time':0,'apps':apps,'offline':True});return apps
        raise
    if apps:
        seen=cached.get('first_seen',{});now=time.time()
        old={a['repository'].lower() for a in cached.get('apps',[])}
        for a in apps:
            key=a['repository'].lower();seen.setdefault(key,now if old and key not in old else 0);a['first_seen']=seen[key]
        atomic_json(path,{'schema':5,'time':now,'apps':apps,'first_seen':seen,'last_added':len({a['repository'].lower() for a in apps}-old) if old else 0,'offline':False})
    return apps

def pick_asset(assets):
    """Best Linux x86_64 asset: AppImage, then tar, then zip. None when the release has no Linux build."""
    best=None;best_score=0
    for asset in assets:
        name=str(asset.get('name',''));low=name.lower()
        if re.search(r'\.(sha256|sig|txt|md5|json|asc|exe|msi|dmg|apk|deb|rpm|pkg)$|source|src\b|symbols|debug|flatpak',low):continue
        # 'win' and 'mac' only as whole words: "WindWakerHD" and "machine" are not Windows or macOS.
        if re.search(r'(?<![a-z])(?:win|windows|win32|win64|mac|macos)(?![a-z])|osx|darwin|android|arm64|aarch64|armv|(?<![a-z])arm(?![a-z])|ppc64|riscv|i386|(?<![a-z0-9])x86(?![_-]?64)|32-?bit',low):continue
        linux=bool(re.search(r'linux|steamos|steamdeck|steam-deck|deck',low))
        if not linux and not low.endswith('.appimage'):continue
        if not low.endswith(('.appimage','.tar.gz','.tgz','.tar.xz','.tar.bz2','.tbz2','.tar.zst','.tar','.zip','.7z','.rar')) and '.' in name:continue
        score=1
        if re.search(r'steamos|steamdeck|steam-deck',low):score+=3
        if re.search(r'x86[_-]64|amd64|x64',low):score+=2
        if re.search(r'(?<![a-z])(?:jp|japan|japanese)(?![a-z])',low):score-=1
        bare='.' not in low.rsplit('-',1)[-1]
        score+={'.appimage':4,'.tar.gz':3,'.tgz':3,'.tar.xz':3,'.tar.bz2':3,'.tbz2':3,'.tar.zst':3,'.tar':3,'.zip':2,'.7z':2,'.rar':1}.get(next((e for e in ('.appimage','.tar.gz','.tgz','.tar.xz','.tar.bz2','.tbz2','.tar.zst','.tar','.zip','.7z','.rar') if low.endswith(e)),''),3 if bare and linux else 0)
        if score>best_score and score>2:best,best_score=asset,score
    return best

def resolve_web(web,page=None):
    """Current download of a port published on its own website: {tag, name, url, sha256, size, page}."""
    kind=web.get('kind')
    if kind=='openpete':
        home='https://www.openpete.com/';text=(page or fetch(home,limit=4*1024*1024).decode('utf-8','replace'))
        link=re.search(r'https://dl\.openpete\.com/(OpenPete-v([0-9.]+)-x86_64\.AppImage)',text)
        if not link:raise ValueError('No se encontró el AppImage de Linux en openpete.com.')
        plain=re.sub(r'\s+',' ',re.sub(r'<[^>]+>',' ',text));digest=re.search(r'Linux AppImage has the SHA-256 hash ([0-9a-f]{64})',plain)
        return {'tag':'v'+link[2],'name':link[1],'url':link[0],'sha256':digest[1] if digest else '','size':0,'page':home}
    if kind=='ctr':
        home='https://ctr.cmzi.uk/';text=(page or fetch(home,limit=4*1024*1024).decode('utf-8','replace'))
        start=text.find('window.__BUILDS__=')
        if start<0:raise ValueError('No se encontró la lista de builds en ctr.cmzi.uk.')
        data,_=json.JSONDecoder().raw_decode(text[start+len('window.__BUILDS__='):])
        build=next((b for b in data.get('builds',[]) if b.get('key')=='appimage' and b.get('platform')=='linux'),None)
        if not build or not str(build.get('downloadUrl','')).startswith('/api/download/'):raise ValueError('No hay un AppImage de Linux en la lista de builds.')
        return {'tag':str(build.get('commit','')),'name':build['name'],'url':home.rstrip('/')+build['downloadUrl'],'sha256':'','size':int(build.get('size') or 0),'page':home}
    if kind=='longshot':
        rows=json.loads(fetch(LONGSHOT_API+'/releases?limit=20',limit=2*1024*1024))
        release=next((r for r in rows if isinstance(r,dict) and not r.get('draft') and not r.get('prerelease') and re.fullmatch(r'v\d+\.\d+\.\d+',str(r.get('tag_name','')))),None)
        if not release:raise ValueError('Longshot no tiene una versión estable publicada.')
        assets={a.get('name'):a for a in release.get('assets',[]) if isinstance(a,dict)}
        name='Longshot-'+release['tag_name']+'-x86_64.AppImage';image=assets.get(name)
        if not image or not str(image.get('browser_download_url','')).startswith('https://git.magicbean.dev/'):raise ValueError('La versión estable de Longshot no incluye el AppImage de Linux.')
        digest=''
        if 'SHA256SUMS' in assets:
            sums=fetch(assets['SHA256SUMS']['browser_download_url'],limit=64*1024).decode('utf-8','replace')
            found=re.search(r'^([0-9a-f]{64})\s+\*?'+re.escape(name)+r'\s*$',sums,re.M);digest=found[1] if found else ''
        if not digest:raise ValueError('La publicación de Longshot no trae el SHA-256 del AppImage; no se instaló.')
        return {'tag':release['tag_name'],'name':name,'url':image['browser_download_url'],'sha256':digest,'size':int(image.get('size') or 0),'page':release.get('html_url') or 'https://git.magicbean.dev/MagicBeanDev/Longshot/releases'}
    if kind=='zelda3':
        return {'tag':ZELDA3_COMMIT[:7],'name':'zelda3-'+ZELDA3_COMMIT[:7]+'.tar.gz','url':'https://codeload.github.com/snesrev/zelda3/tar.gz/'+ZELDA3_COMMIT,'sha256':'','size':0,'page':'https://github.com/snesrev/zelda3'}
    raise ValueError('Fuente web desconocida.')

def _prefers_previews(repo):
    from .port_recipes import RECIPES
    recipe=RECIPES.get(repo.lower(),{})
    return bool(recipe.get('prefer_native_preview') or recipe.get('prefer_native_release'))

class NoPackage(ValueError):
    """The project publishes nothing this app can install: a fact about the project, not a failure to report."""

def release_for(repo,get=fetch_json,*,runtime='auto'):
    """Latest release, or the newest pre-release when the project has no stable one."""
    from .port_recipes import RECIPES
    recipe=RECIPES.get(repo.lower(),{})
    if runtime!='proton' and (recipe.get('prefer_native_preview') or recipe.get('prefer_native_release')):
        rows=get(f'https://api.github.com/repos/{repo}/releases?per_page=20')
        native=next((r for r in rows if not r.get('draft') and pick_asset(r.get('assets',[]))),None)
        if native:return native
    try:return get(f'https://api.github.com/repos/{repo}/releases/latest')
    except urllib.error.HTTPError as error:
        if error.code!=404:raise
    rows=get(f'https://api.github.com/repos/{repo}/releases?per_page=1')
    if not rows:raise NoPackage('El proyecto no tiene versiones publicadas.')
    return rows[0]

def _runtime_for(repo,previous):
    """A port installed with Proton stays with it, unless its project now has a native package."""
    from .port_recipes import RECIPES
    return 'proton' if (previous or {}).get('runtime')=='proton' and not RECIPES.get(repo.lower(),{}).get('prefer_native_release') else 'auto'

def versions(item,store=None,get=fetch_json):
    """The published versions of a port that can be installed here, newest first: {tag, date, preview, proton, latest}.

    Ports that come from their own website only publish the current one, so theirs is an empty list."""
    item=clean(item)
    if not item or item['web']:return []
    repo=item['repository'];previous=records(store or Store()).get(repo,{});runtime=_runtime_for(repo,previous)
    rows=get(f'https://api.github.com/repos/{repo}/releases?per_page=30');found=[]
    for release in rows if isinstance(rows,list) else []:
        tag=release.get('tag_name') if isinstance(release,dict) and not release.get('draft') else None
        plan=package_plan(item,release.get('assets',[]),runtime) if tag else None
        if plan:found.append({'tag':str(tag),'date':str(release.get('published_at') or '')[:10],'preview':bool(release.get('prerelease')),'proton':plan['runtime']=='proton','latest':False})
    if found:
        # GitHub's own redirect says which one is the latest without using the hourly limit.
        latest=(web_latest_tag(repo) if get is fetch_json and not _prefers_previews(repo) else '') or str(release_for(repo,get,runtime=runtime).get('tag_name',''))
        for row in found:row['latest']=row['tag']==latest
    return found

def is_reviewed(item):
    """True for entries Deck Library itself reviewed: built-in recommendations and ports with a reviewed recipe."""
    from .port_recipes import RECIPES
    repository=str(item.get('repository','')).lower()
    return repository in RECIPES or 'Recomendado' in str(item.get('source','')) or any(b['repository'].lower()==repository for b in BUILTIN)

def compatibility(item,now=None):
    """Heuristic index from catalog metadata, not a measured probability (no download or play test).
    Returns {'score': 0-100, 'level': 'alta'|'media'|'baja'|'muy baja', 'reasons': [...]}."""
    import time
    now=now or time.time();item=clean(item) or {};reasons=[]
    role=item.get('package_role');systems={s.lower() for s in item.get('supported_os',[])}
    if role in ('source-only','build-tool'):return {'score':8,'level':'muy baja','reasons':['Solo código fuente: no hay paquete listo para instalar.']}
    if role=='builder':score=25;reasons.append('Herramienta que construye el juego a partir de archivos propios.')
    elif is_reviewed(item):score=88;reasons.append('Revisado por Deck Library.')
    elif systems&{'linux','steamos'}:score=72;reasons.append('Declara versión para Linux.')
    elif 'windows' in systems:score=50;reasons.append('Solo Windows: se instala con Proton, sin comprobar.')
    elif systems:score=8;reasons.append('Sus sistemas declarados no incluyen Linux ni Windows.')
    else:score=40;reasons.append('Sistemas sin declarar: se comprobará el paquete al instalar.')
    status=str(item.get('source_status','')).casefold()
    if 'totalmente' in status or 'nativo' in status:score+=8;reasons.append('La fuente lo marca como totalmente jugable.')
    elif 'jog' in status:score+=3
    elif 'desenvolvimento' in status:score-=8;reasons.append('La fuente lo marca en desarrollo.')
    when=item.get('release_at')
    if not item.get('release_version') and not when and not is_reviewed(item):score-=15;reasons.append('Sin versión publicada conocida.')
    elif when and now-when>2*365*86400:score-=8;reasons.append('Última versión de hace más de dos años.')
    elif when and now-when<180*86400:score+=3
    if item.get('setup') or item.get('preparation') or item.get('original_data') or item.get('bios') or item.get('disc') or item.get('rom'):score-=5;reasons.append('Requiere archivos originales del juego.')
    if item.get('runtime_status')=='experimental':score=min(score,50);reasons.append('Instalación integrada; ejecución en Steam Deck todavía experimental.')
    score=max(0,min(100,score))
    return {'score':score,'level':'alta' if score>=80 else 'media' if score>=55 else 'baja' if score>=30 else 'muy baja','reasons':reasons}

def records(store):
    try:data=json.loads((store.root/'ports.json').read_text())
    except (OSError,ValueError):return {}
    if not isinstance(data,dict):return {}
    from .port_recipes import RECIPES
    for repo,record in data.items():
        if not isinstance(record,dict):continue
        recipe=RECIPES.get(repo.lower(),{})
        if recipe.get('setup')=='switch_launcher' and not record.get('setup'):
            from .switch_port import prepared
            record.update(setup=recipe['setup'],original_data=dict(recipe['original_data']),source_note=recipe['source_note'],configured=prepared(record))
        if (recipe.get('original_data') or {}).get('extract_iso') or (recipe.get('original_data') or {}).get('iso_destination'):
            record.update(original_data=dict(recipe['original_data']),source_note=recipe['source_note'])
    return data

def package_plan(item,assets,runtime='auto'):
    from .port_packages import select
    item=clean(item)
    if not item or item.get('package_role') in ('build-tool','source-only'):return None
    return select(assets,runtime=runtime,platforms=item.get('supported_os',[]),asset_prefix=item.get('asset_prefix',''))

def set_input(repository,key,path,store=None):
    """Remember a manually selected original only after checking the adapter's identity."""
    store=store or Store();saved=records(store);record=saved.get(repository)
    if not record or key not in ('rom','disc','bios','wiiu','original_data') or not record.get(key):raise ValueError('Este instalador no admite ese tipo de archivo.')
    path=pathlib.Path(path).expanduser().resolve()
    if key=='original_data':
        from .original_data import validate
        validate(path,record[key])
    elif not path.is_file():raise ValueError('El archivo elegido no está disponible.')
    spec=record[key]
    if key=='rom' and not match_rom(spec,path):raise ValueError('La ROM no coincide con el tamaño y el SHA-1 requeridos por este port.')
    if key=='bios' and not (path.stat().st_size==BIOS_SIZE and sha256_file(path) in spec.get('sha256',[])):raise ValueError('La BIOS no coincide con el hash requerido por este port.')
    if key=='disc' and not find_disc(spec,[(path.name,str(path))]):raise ValueError('El disco no tiene el serial requerido: '+spec['serial']+'. Elegir un CUE, BIN o ISO compatible.')
    if key=='wiiu' and not find_wiiu_image(spec,[(path.name,str(path))]):raise ValueError('Elegir la imagen WUD, WUX o WUA de '+spec['name']+'.')
    record['inputs']={**record.get('inputs',{}),key:str(path)}
    if key=='original_data' and repository.casefold()=='revivedx/savagewindrecomp':record.pop('game_data_dir',None)
    atomic_json(store.root/'ports.json',saved)
    return record

class Cancelled(Exception):pass

def check_cancel(cancel):
    if cancel is not None and cancel.is_set():raise Cancelled('Operación cancelada.')

def download(url,target,limit=MAX_DOWNLOAD,progress=None,cancel=None):
    if not url.startswith('https://'):raise ValueError('La descarga debe usar HTTPS.')
    request=urllib.request.Request(url,headers={'User-Agent':'DeckLibrary/'+__version__})
    with urllib.request.urlopen(request,timeout=30) as response,open(target,'wb') as out:
        if not response.url.startswith('https://'):raise ValueError('La redirección no usa HTTPS.')
        total=int(response.headers.get('Content-Length') or 0);done=0
        if total>limit:raise ValueError('El archivo supera el límite de tamaño.')
        while True:
            check_cancel(cancel)
            block=response.read(1<<20)
            if not block:break
            done+=len(block)
            if done>limit:raise ValueError('El archivo supera el límite de tamaño.')
            out.write(block)
            if progress:progress(done,total)

def sha256_file(path):
    digest=hashlib.sha256()
    with open(path,'rb') as source:
        for block in iter(lambda:source.read(1<<20),b''):digest.update(block)
    return digest.hexdigest()

from .diskspace import ensure_space

def extract(archive,destination):
    destination=pathlib.Path(destination).resolve();name=str(archive).lower()
    if name.endswith(('.7z','.rar')):
        from .archive7z import extract as unpack
        unpack(archive,destination);return
    if name.endswith('.tar.zst'):
        tool=shutil.which('zstd')
        if not tool:raise ValueError('Falta zstd para extraer este paquete de Linux.')
        with tempfile.TemporaryDirectory(prefix='port-zstd-',dir=destination.parent) as tmp:
            unpacked=pathlib.Path(tmp)/'package.tar'
            with unpacked.open('wb') as out:subprocess.run([tool,'-d','-q','-c',str(archive)],stdout=out,stderr=subprocess.PIPE,check=True,timeout=300)
            extract(unpacked,destination)
        return
    if name.endswith('.zip'):
        with zipfile.ZipFile(archive) as z:
            files=[];seen=set()
            for info in z.infolist():
                # Windows packagers sometimes store backslashes in ZIP names.
                # Normalize before validating and extracting so Proton sees
                # real directories rather than a literal backslash filename.
                filename=info.filename.replace('\\','/');relative=pathlib.PurePosixPath(filename)
                if relative.is_absolute() or '..' in relative.parts or re.match(r'^[A-Za-z]:',filename):raise ValueError('El paquete contiene rutas inseguras.')
                target=destination/filename
                if not target.resolve().is_relative_to(destination):raise ValueError('El paquete contiene rutas inseguras.')
                if stat.S_ISLNK(info.external_attr>>16):raise ValueError('El paquete contiene enlaces simbólicos.')
                if relative in seen:raise ValueError('El paquete contiene rutas duplicadas.')
                seen.add(relative);files.append((info,target,filename.endswith('/')))
            ensure_space(sum(info.file_size for info in z.infolist()),destination)
            for info,target,directory in files:
                if directory:target.mkdir(parents=True,exist_ok=True);continue
                target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(info) as source,target.open('wb') as output:shutil.copyfileobj(source,output)
                mode=info.external_attr>>16
                if mode&0o111:target.chmod(0o755)
    elif re.search(r'\.(tar|tar\.gz|tgz|tar\.xz|tar\.bz2|tbz2)$',name):
        with tarfile.open(archive) as tar:
            for member in tar.getmembers():
                if not (member.isfile() or member.isdir() or member.issym() or member.islnk()):raise ValueError('El paquete contiene archivos especiales.')
                if not (destination/member.name).resolve().is_relative_to(destination):raise ValueError('El paquete contiene rutas inseguras.')
                if member.issym() or member.islnk():
                    base=(destination/member.name).parent if member.issym() else destination
                    if pathlib.Path(member.linkname).is_absolute() or not (base/member.linkname).resolve().is_relative_to(destination):raise ValueError('El paquete contiene enlaces fuera de su carpeta.')
            ensure_space(sum(member.size for member in tar.getmembers() if member.isfile()),destination)
            tar.extractall(destination,filter='data')
    else:raise ValueError('Formato de paquete no admitido: '+pathlib.Path(archive).name)

def flatten(folder):
    """If the archive wraps everything in one directory, move its contents up."""
    items=list(pathlib.Path(folder).iterdir())
    if len(items)==1 and items[0].is_dir():
        inner=items[0];temporary=inner.with_name(inner.name+'.flatten');inner.rename(temporary)
        for child in temporary.iterdir():child.rename(pathlib.Path(folder)/child.name)
        temporary.rmdir()

def is_elf(path):
    try:
        with open(path,'rb') as source:return source.read(4)==b'\x7fELF'
    except OSError:return False

def game_label(filename,repository=''):
    """Readable game name from a per-game AppImage name, e.g. OpenRA-Red-Alert-x86_64.AppImage -> Red Alert."""
    stem=re.sub(r'\.appimage$','',str(filename),flags=re.I);stem=re.sub(r'[-_.](x86[-_]64|x64|amd64|linux)\b','',stem,flags=re.I)
    project=repository.split('/')[-1] if repository else ''
    if project and stem.lower().startswith(project.lower()):stem=stem[len(project):]
    words=[w for w in re.split(r'[-_. ]+',stem) if w]
    return ' '.join(w if any(c.isupper() for c in w) or w.isdigit() else w.capitalize() for w in words) or str(filename)

def sibling_appimages(assets,primary):
    """The other Linux AppImages of a release that ships one per game (OpenRA); only used when the recipe asks for it."""
    names={primary['name']};found=[primary]
    for asset in sorted(assets,key=lambda a:a.get('name','')):
        name=asset.get('name','')
        if name in names or not name.lower().endswith('.appimage'):continue
        if pick_asset([asset]):names.add(name);found.append(asset)
    return sorted(found,key=lambda a:a['name'].lower())

def unwrap_nested_archive(staging,progress=print):
    """Some releases publish a ZIP that only wraps the real tar.gz; open it once so the port is not left without files."""
    from . import port_packages
    staging=pathlib.Path(staging);files=[p for p in staging.iterdir() if p.is_file()]
    inner=[p for p in files if p.name.lower().endswith(port_packages.ARCHIVES)]
    if len(inner)!=1 or any(p.is_dir() for p in staging.iterdir()):return False
    if any(is_elf(p) or p.suffix.lower() in ('.exe','.appimage','.sh') for p in files):return False
    progress('Extrayendo '+inner[0].name);extract(inner[0],staging);inner[0].unlink();flatten(staging)
    return True

def find_executable(folder,repository=''):
    """Pick the file that starts the port, or '' when it is ambiguous."""
    folder=pathlib.Path(folder);files=[p for p in folder.iterdir() if p.is_file() and not SKIP_NAMES.search(p.name)]
    for name in LAUNCHERS:
        match=next((p for p in files if p.name.lower()==name),None)
        if match:return match
    images=[p for p in files if p.suffix.lower()=='.appimage']
    if len(images)==1:return images[0]
    binaries=[p for p in files if is_elf(p) or (p.suffix.lower()=='.sh')]
    if not binaries:
        binaries=[p for p in folder.glob('*/*') if p.is_file() and not SKIP_NAMES.search(p.name) and is_elf(p)]
    if len(binaries)==1:return binaries[0]
    key=re.sub(r'[^a-z0-9]','',repository.split('/')[-1].lower())
    named=[p for p in binaries if key and key in re.sub(r'[^a-z0-9]','',p.name.lower())]
    if len(named)==1:return named[0]
    # Several tools share the project name (openmw, openmw-launcher, openmw-cs…): the launcher, then the plain binary, starts the game.
    def squash(path):return re.sub(r'[^a-z0-9]','',re.sub(r'\.(x86_64|x64|amd64)$','',path.name.lower()))
    def is_script(path):
        try:
            with path.open('rb') as source:return source.read(2)==b'#!' and os.access(path,os.X_OK)
        except OSError:return False
    wrappers=[p for p in files if p not in binaries and key and key in re.sub(r'[^a-z0-9]','',p.name.lower()) and is_script(p)]
    for wanted in (key+'launcher',key):
        match=[p for p in sorted(named+wrappers,key=lambda p:('.' in p.name,p.name)) if squash(p)==wanted]
        if match:return match[0]
    return ''

def install(item,store=None,root=None,progress=print,get=fetch_json,replace=False,web=None,runner=None,transfer=None,cancel=None,runtime='auto',reinstall_missing=False,tag=''):
    """Install or update one catalog port. Returns the stored record. With `tag`, that version is installed and stays until another is chosen."""
    from . import port_packages
    check_cancel(cancel);requested_runtime=runtime;runtime='linux';chosen=tag
    store=store or Store();root=pathlib.Path(root or ports_root());item=clean(item)
    if item is None:raise ValueError('Entrada de catálogo inválida.')
    previous=records(store).get(item['repository'],{})
    external_previous=previous.get('external_install')
    custom_destination=folder_for(previous) if replace and previous.get('install_path') and not external_previous else None
    if external_previous and (root/previous['folder']).exists():raise ValueError('Ya existe una carpeta de destino. Elegir esa instalación o cambiar su nombre antes de reinstalar; no se sobrescribió.')
    if custom_destination:
        from .port_removal import owns
        if not custom_destination.is_dir() or not owns(custom_destination,item['repository']):
            if not reinstall_missing:raise ValueError('No se encuentra el port. Conectar la microSD o elegir su ubicación antes de actualizar.')
            if (root/previous['folder']).exists():raise ValueError('Ya existe una carpeta de destino. Elegir esa instalación o cambiar su nombre antes de reinstalar; no se sobrescribió.')
            custom_destination=None
        else:root=custom_destination.parent
    if replace and previous.get('folder'):
        if not isinstance(previous['folder'],str) or not FOLDER.fullmatch(previous['folder']):raise ValueError('La carpeta registrada del port no es válida.')
        item={**item,'folder':previous['folder']}
    if chosen and item['web']:raise ValueError('Este port solo publica su última versión.')
    if replace and requested_runtime=='auto':requested_runtime=_runtime_for(item['repository'],previous)
    if item['web']:
        resolved=(web or resolve_web)(item['web'])
        if urllib.parse.urlparse(resolved['url']).hostname not in WEB_HOSTS:raise ValueError('La descarga apunta a un servidor no permitido.')
        asset={'name':resolved['name'],'browser_download_url':resolved['url'],'digest':('sha256:'+resolved['sha256']) if resolved.get('sha256') else '','size':resolved.get('size') or 0};tag=resolved['tag']
    else:
        release=get('https://api.github.com/repos/'+item['repository']+'/releases/tags/'+urllib.parse.quote(chosen,safe='')) if chosen else release_for(item['repository'],get,runtime=requested_runtime);plan=package_plan(item,release.get('assets',[]),requested_runtime)
        if plan is None:raise NoPackage((item.get('source_note','')+' ' if item.get('package_role') else '')+port_packages.summary(None)+' '+release.get('html_url','GitHub'))
        asset=plan['asset'];runtime=plan['runtime']
        if runtime=='proton':
            from .project2099 import proton_path
            proton_path() # Validate the runtime before changing an existing installation.
        tag=str(release.get('tag_name',''))
    destination=custom_destination or root/item['folder']
    if destination.exists() and not replace:raise ValueError('La carpeta '+item['folder']+' ya existe en '+str(root)+'.')
    if destination.is_symlink():raise ValueError('La carpeta de destino es un enlace simbólico.')
    root.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='port-',dir=root) as temp:
        temp=pathlib.Path(temp);archive=temp/asset['name'].replace('/','_');progress('Descargando '+asset['name'])
        def downloaded(done,total):
            if transfer:transfer({'phase':'download','done':done,'total':total})
            else:progress(f'Descargando {asset["name"]}: {done//(1<<20)} de {total//(1<<20)} MB' if total else f'Descargando {asset["name"]}: {done//(1<<20)} MB')
        download(asset['browser_download_url'],archive,progress=downloaded,**({'cancel':cancel} if cancel is not None else {}))
        check_cancel(cancel)
        digest=str(asset.get('digest') or '')
        if asset.get('size') and archive.stat().st_size!=asset['size']:raise ValueError('El tamaño descargado no coincide con el publicado; no se instaló.')
        if digest.startswith('sha256:') and sha256_file(archive)!=digest[7:].lower():raise ValueError('La suma SHA-256 no coincide con la publicada; no se instaló.')
        staging=temp/'files';staging.mkdir()
        if not archive.name.lower().endswith(port_packages.ARCHIVES):
            # AppImage or a single bare executable.
            shutil.copy2(archive,staging/archive.name);(staging/archive.name).chmod(0o755)
            if item.get('multi_appimage') and not item['web'] and archive.name.lower().endswith('.appimage'):
                for other in sibling_appimages(release.get('assets',[]),asset)[0:]:
                    if other['name']==asset['name']:continue
                    check_cancel(cancel);extra=temp/other['name'].replace('/','_');progress('Descargando '+other['name'])
                    download(other['browser_download_url'],extra,progress=lambda done,total:None,**({'cancel':cancel} if cancel is not None else {}))
                    if other.get('size') and extra.stat().st_size!=other['size']:raise ValueError('El tamaño descargado no coincide con el publicado; no se instaló.')
                    other_digest=str(other.get('digest') or '')
                    if other_digest.startswith('sha256:') and sha256_file(extra)!=other_digest[7:].lower():raise ValueError('La suma SHA-256 no coincide con la publicada; no se instaló.')
                    shutil.copy2(extra,staging/extra.name);(staging/extra.name).chmod(0o755)
        else:
            progress('Extrayendo');extract(archive,staging);flatten(staging)
            unwrap_nested_archive(staging,progress)
            for path in staging.rglob('*'):
                if path.is_symlink() and not path.resolve().is_relative_to(staging.resolve()):raise ValueError('Un enlace del paquete sale de la carpeta del port.')
        from . import buildenv
        if runtime=='detect':
            try:runtime=port_packages.detect_runtime(staging)
            except ValueError:runtime='linux'  # nothing recognisable: it still installs, and the program is chosen afterwards
            if runtime=='proton':
                from .project2099 import proton_path
                proton_path()
        kit=buildenv.looks_like_kit(staging)
        declared=(item.get('windows_exe') or (item['exe'] if item.get('exe','').lower().endswith('.exe') else '')) if runtime=='proton' else item.get('exe')
        if item['setup']=='zelda3':kit=True  # built from source, runs inside the SDK
        if item['web'] and item['web']['kind']=='openpete':
            # The AppImage is unpacked once: its compiler needs the SDK's headers, and the module it builds is kept next to the unpacked files.
            progress('Desempaquetando OpenPete');(runner or subprocess.run)([str(staging/archive.name),'--appimage-extract'],cwd=str(staging),capture_output=True,timeout=300,check=True)
            (staging/archive.name).unlink();executable=staging/'squashfs-root/AppRun';kit=True
        elif runtime=='linux' and archive.name.lower().endswith('.appimage') and not item.get('multi_appimage'):
            executable=staging/archive.name
        elif declared:
            executable=(staging/declared).resolve()
            if not executable.is_relative_to(staging.resolve()):raise ValueError('La ruta del ejecutable sale del paquete.')
            if not executable.is_file():
                matches=[p for p in staging.rglob(pathlib.Path(declared).name) if p.is_file() and len(p.relative_to(staging).parts)<=3]
                if len(matches)==1:executable=matches[0]
                else:raise ValueError('El paquete no contiene el ejecutable esperado: '+executable.name+'. Se conserva la instalación anterior.')
        elif runtime=='proton':executable=port_packages.windows_executable(staging,item['repository'])
        elif item.get('multi_appimage') and len([p for p in staging.iterdir() if p.suffix.lower()=='.appimage'])>1:
            executable=sorted(p for p in staging.iterdir() if p.suffix.lower()=='.appimage')[0]
        else:executable=find_executable(staging,item['repository'])
        # Any package installs: when the strict rules cannot tell which file starts the game, the best-scored one is used and the others are kept as choices.
        guesses=[] if kit else port_packages.rank_executables(staging,(item['repository'].rsplit('/',1)[-1],item['name'],item.get('game_title'),item.get('cover_title')),'windows' if runtime=='proton' else 'linux')
        guessed=bool(guesses) and not executable and not kit
        if guessed:executable=guesses[0]
        if executable and executable.exists():executable.chmod(executable.stat().st_mode|0o111)
        record={'repository':item['repository'],'name':item['name'],'folder':item['folder'],'tag':tag,'asset':asset['name'],'runtime':runtime,'game_title':item.get('game_title') or item['cover_title'],'original_platform':platform_for(item['list']),'verified':digest.startswith('sha256:'),'executable':str(executable.relative_to(staging)) if executable else '','executable_guess':guessed,'executable_candidates':[p.relative_to(staging).as_posix() for p in guesses] if len(guesses)>1 else [],'sandbox':kit,'setup':item['setup'],'web':item['web']['kind'] if item['web'] else '','cover_title':item['cover_title'],'disc':item['disc'],'bios':item['bios'],'rom':item['rom'],'wiiu':item['wiiu'],'preparation':item.get('preparation',''),'source_note':item.get('source_note',''),'original_data':item.get('original_data'),'env':{},'args':[],'configured':False,'date':time.strftime('%Y-%m-%dT%H:%M:%S')}
        if item['repository'].lower()=='revivedx/savagewindrecomp' and runtime=='linux':record['args']=['--appimage-extract-and-run']
        if previous.get('inputs'):record['inputs']=dict(previous['inputs'])
        record['install_path']=str(destination.resolve())
        if chosen:record['held']=True
        if previous.get('game_data_dir'):record['game_data_dir']=previous['game_data_dir']
        if isinstance(previous.get('entry_id'),str) and re.fullmatch(r'[a-f0-9]{20}',previous['entry_id']):record['entry_id']=previous['entry_id']
        if previous.get('steam_deck_fix'):record['steam_deck_fix']=previous['steam_deck_fix']
        if item['setup']=='original_data' and previous.get('configured_with'):record['configured_with']=previous['configured_with']
        if item['setup']=='kit':record['bios']=kit_bios(staging) or record['bios']
        images=sorted(p.name for p in staging.iterdir() if p.suffix.lower()=='.appimage') if item.get('multi_appimage') else []
        if len(images)>1:record['games']=[{'executable':name,'title':game_label(name,item['repository'])} for name in images]
        if destination.exists():record['kept']=port_packages.preserve_saves(destination,staging,cancel,extra=item.get('preserve',()),exclude=('game/default.xexp',) if item['repository'].lower()=='florinp93/hells-gate-recomp' and (staging/'game/default.xexp').is_file() else ())
        atomic_json(staging/'.deck-library-port.json',record)
        check_cancel(cancel)
        old=None
        if destination.exists():
            old=root/'.deck-library-replaced'/(item['folder']+'-'+time.strftime('%Y%m%dT%H%M%S'));old.parent.mkdir(exist_ok=True);destination.rename(old)
        try:shutil.move(str(staging),str(destination))
        except BaseException:
            if old:old.rename(destination)
            raise
    saved=records(store);saved[item['repository']]=record;atomic_json(store.root/'ports.json',saved)
    return record

def restore(repository,previous,old,store=None):
    """Undo an update that could not be prepared: the version set aside goes back to its place and the new download is dropped."""
    store=store or Store();saved=records(store);old=pathlib.Path(old);folder=folder_for(previous)
    if old.parent!=folder.parent/'.deck-library-replaced' or not old.is_dir():raise ValueError('No se encuentra la versión anterior del port.')
    failed=old.parent/(old.name+'-incompleta')
    if folder.exists():folder.rename(failed)
    try:old.rename(folder)
    except OSError:
        if failed.exists():failed.rename(folder)
        raise
    saved[repository]=previous;atomic_json(store.root/'ports.json',saved)
    # Only what this update downloaded and built: the player's files in it are copies of the ones that just came back.
    if failed.exists():shutil.rmtree(failed,ignore_errors=True)
    return previous

def last_working(record,home=None):
    """The receipt of the newest earlier version that was ready to play, when the installed one was never prepared; or None."""
    if not record.get('setup') or record.get('configured') or record.get('external_install') or record.get('held'):return None
    try:folder=folder_for(record,home);rows=sorted((folder.parent/'.deck-library-replaced').glob(folder.name+'-*'),reverse=True)
    except (ValueError,OSError):return None
    for row in rows:
        try:receipt=json.loads((row/'.deck-library-port.json').read_text(encoding='utf-8'))
        except (OSError,ValueError):continue
        if isinstance(receipt,dict) and receipt.get('configured') and str(receipt.get('repository','')).casefold()==record['repository'].casefold():return receipt
    return None

def set_executable(repository,relative,store=None):
    """Choose which file inside an installed port starts the game. Returns the updated record."""
    store=store or Store();saved=records(store);record=saved.get(repository)
    if not record:raise ValueError('Este port no fue instalado por Deck Library.')
    folder=folder_for(record).resolve();path=(folder/str(relative)).resolve()
    if not path.is_relative_to(folder) or not path.is_file():raise ValueError('El ejecutable tiene que estar dentro de la carpeta del port.')
    runtime='proton' if path.suffix.lower()=='.exe' else 'linux'
    if runtime=='linux':path.chmod(path.stat().st_mode|0o111)
    record={**record,'executable':path.relative_to(folder).as_posix(),'runtime':runtime,'executable_guess':False};saved[repository]=record
    atomic_json(store.root/'ports.json',saved)
    try:atomic_json(folder/'.deck-library-port.json',record)
    except OSError:pass
    return record

REMOVED='.deck-library-removed'

def uninstall(repository,store=None,root=None):
    """Move an installed catalog port to a recoverable folder and forget it. Nothing is deleted."""
    store=store or Store();root=pathlib.Path(root or ports_root());saved=records(store);record=saved.get(repository)
    if not record:raise ValueError('Este port no fue instalado por Deck Library.')
    if repository.lower()=='genrythefox0/project-2099':raise ValueError('Project 2099 se administra desde su propio instalador.')
    if record.get('external_install'):raise ValueError('Esta carpeta está vinculada y se conserva. Quitar el juego de la biblioteca para dejar de mostrarlo.')
    if not record.get('folder') or not FOLDER.fullmatch(record['folder']):raise ValueError('La carpeta del port está fuera de la carpeta administrada; no se modificó.')
    folder=folder_for(record,root=root)
    if record.get('install_path'):root=folder.parent
    if not record.get('folder') or not FOLDER.fullmatch(record['folder']) or folder.parent.resolve()!=root.resolve():raise ValueError('La carpeta del port está fuera de ~/ports; no se modificó.')
    if folder.is_symlink():raise ValueError('La carpeta del port es un enlace simbólico; no se modificó.')
    ids=[e.id for e in entries_for(folder)] if folder.is_dir() else [port_id(repository)]
    destination=None
    if folder.is_dir():
        from .port_removal import owns
        if record.get('install_path') and not owns(folder,repository):raise ValueError('No se pudo comprobar que esta carpeta pertenece al port.')
        destination=root/REMOVED/(record['folder']+'-'+time.strftime('%Y%m%dT%H%M%S'));destination.parent.mkdir(parents=True,exist_ok=True);folder.rename(destination)
    saved.pop(repository,None);atomic_json(store.root/'ports.json',saved)
    kept=[e for e in store.load() if e.id not in ids and e.metadata.get('port_repository')!=repository];store.save(kept)
    return {'folder':record['folder'],'backup':str(destination) if destination else '','ids':ids,'name':record.get('name',repository)}

def web_latest_tag(repo,timeout=10):
    """Tag of the latest stable release from the public github.com redirect, which does not use the API's hourly quota.
    None when the project has no stable release or the answer is not a plain release page."""
    from . import __version__
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo or ''):return None
    request=urllib.request.Request(f'https://github.com/{repo}/releases/latest',headers={'User-Agent':'DeckLibrary/'+__version__},method='HEAD')
    try:
        with urllib.request.urlopen(request,timeout=timeout) as response:final=urllib.parse.urlparse(response.url)
    except (OSError,ValueError):return None
    match=re.fullmatch('/'+re.escape(repo)+r'/releases/tag/([^/]+)',final.path,re.I)
    return urllib.parse.unquote(match[1]) if final.scheme=='https' and final.hostname=='github.com' and match else None

def installed_updates(store,get=fetch_json,failures=None,previous=()):
    """Catalog ports with a newer release than their installed receipt.

    A port whose release cannot be read (GitHub's hourly limit, no network) is reported in `failures` and keeps the update
    found by the previous check, instead of silently disappearing from the list."""
    from .updates import is_newer
    result=[];known={p.get('repository'):p for p in previous if isinstance(p,dict)}
    for repo,record in records(store).items():
        if record.get('external_install') or record.get('held'):continue
        if record.get('web'):
            try:resolved=resolve_web({'kind':record['web']})
            except (OSError,ValueError):continue
            if resolved['tag'] and resolved['tag']!=record.get('tag'):result.append({'name':record.get('name',repo),'repository':repo,'installed':record.get('tag',''),'latest':resolved['tag'],'page':resolved['page']})
            continue
        if get is fetch_json and not _prefers_previews(repo):
            web_tag=web_latest_tag(repo)
            if web_tag and not is_newer(web_tag,record.get('tag')):continue  # already the latest: no API query needed
        try:release=release_for(repo,get)
        except (OSError,ValueError) as error:
            if failures is not None:failures.append(record.get('name',repo)+': '+str(error))
            old=known.get(repo)
            if old and old.get('installed')==record.get('tag',''):result.append(old)
            continue
        tag=str(release.get('tag_name',''))
        if tag and is_newer(tag,record.get('tag')) and package_plan({'repository':repo,**record},release.get('assets',[])):result.append({'name':record.get('name',repo),'repository':repo,'installed':record.get('tag',''),'latest':tag,'page':release.get('html_url',''),'notes':(release.get('body') or '')[:8000]})
    return result

def port_id(repository):
    """Stable library id for a catalog port, so the entry survives a change of executable."""
    import hashlib
    return hashlib.sha256(('port:'+repository.lower()).encode()).hexdigest()[:20]

def entry_for(folder,record=None):
    """Library entry for a port installed by this module, or None.

    A setup kit that has already been generated and compiled starts its built game directly
    (`--no-launcher`) instead of reopening the setup wizard.
    """
    from .models import Entry
    from . import buildenv
    folder=pathlib.Path(folder)
    try:record=record if record is not None else json.loads((folder/'.deck-library-port.json').read_text())
    except (OSError,ValueError):return None
    exe=folder/record.get('executable','') if record.get('executable') else None
    if not exe or not exe.is_file() or not exe.resolve().is_relative_to(folder.resolve()):return None
    args=list(record.get('args') or []);cwd=str(folder);built=folder/'build'/exe.name
    if record.get('sandbox') and built.is_file():
        # The built game's own launcher adopts the BIOS on first run and stores it in bios.cfg; only then can it boot directly.
        exe=built;cwd=str(built.parent)
        if (built.parent/'bios.cfg').is_file():args=[*args,'--no-launcher']
    env=[f'{k}={v}' for k,v in (record.get('env') or {}).items()]
    if record['repository'].lower()=='k0nl/b2recomp' and record.get('runtime')=='linux' and (folder/'build-linux/game_native').is_file() and (folder/'scripts/play.sh').is_file():
        exe=folder/'scripts/play.sh';cwd=str(folder);exe.chmod(exe.stat().st_mode|0o111)
    command=buildenv.wrap([str(exe),*args],record.get('env')) if record.get('sandbox') else [*(['env',*env] if env else []),str(exe),*args]
    if record.get('runtime')=='proton':
        import sys
        command=[sys.executable,'-m','deck_library.port_runtime',str(folder)];cwd=str(pathlib.Path(__file__).resolve().parent.parent)
    title=record.get('game_title') or record.get('cover_title') or next((b.get('cover_title','') for b in BUILTIN if b['repository']==record['repository']),'')
    identity=record.get('entry_id','')
    if not isinstance(identity,str) or not re.fullmatch(r'[a-f0-9]{20}',identity):identity=port_id(record['repository'])
    port_name=record.get('name',folder.name)
    return Entry(library_name(record,port_name,title),command,'port','Windows' if record.get('runtime')=='proton' else 'Linux',str(exe),cwd,id=identity,metadata={'port_repository':record['repository'],'port_name':port_name,**({'game_title':title} if title else {}),'original_platform':record.get('original_platform') or next((platform_for(b.get('category','')) for b in BUILTIN if b['repository']==record['repository']),''),'configured':bool(record.get('configured')) if record.get('setup') else True,'port_tag':record.get('tag',''),**({'sandbox':'flatpak-kde-sdk'} if record.get('sandbox') else {}),**({'built':True} if built.is_file() and record.get('sandbox') else {}),**({'configured':True} if record.get('configured') else {})})


def library_name(record,port_name,title=''):
    """The game's name when the port is called something else (Savage Wind Recomp → Breath of the Wild).

    A name that already contains the game (Spider-Man (PS1 recompilado), Ocarina of Time — Cooperativo online) is kept:
    it tells variants of the same game apart."""
    from .port_patterns import resolve_game_identity
    game,_=resolve_game_identity({'repository':record.get('repository',''),'name':port_name,'game_title':title,'list':record.get('category') or ''})
    def words(value):return ' '+re.sub(r'[^a-z0-9]+',' ',str(value).casefold()).strip()+' '
    # Compare whole words, also against the subtitle after a franchise prefix ("Ocarina of Time" in "The Legend of Zelda: Ocarina of Time").
    if not game or not words(game).strip() or any(words(part) in words(port_name) for part in {game,game.rsplit(':',1)[-1]} if words(part).strip()):return port_name
    # Titles stored as "Legend of Zelda, The - …" are not better than a clean port name.
    if ', the' in game.casefold():return port_name
    return game


def entries_for(folder,record=None):
    """Every library entry of an installed port: one, or one per game when the release ships several."""
    import copy
    folder=pathlib.Path(folder);primary=entry_for(folder,record)
    if primary is None:return []
    try:record=record if record is not None else json.loads((folder/'.deck-library-port.json').read_text())
    except (OSError,ValueError):return [primary]
    games=record.get('games') or []
    if len(games)<2:return [primary]
    result=[]
    for game in games:
        exe=folder/game['executable']
        if not exe.is_file():continue
        entry=copy.deepcopy(primary);entry.name=f"{record.get('name',folder.name)} · {game['title']}";entry.command=[str(exe),*list(record.get('args') or [])];entry.source=str(exe)
        entry.id=port_id(record['repository']+('#'+game['executable'] if game['executable']!=games[0]['executable'] else ''));entry.metadata={**entry.metadata,'port_game':game['executable'],'game_title':game['title']}
        result.append(entry)
    return result or [primary]

DATA_CTR=pathlib.Path('.local/share/ctr-turbocharged')

PATCH_LEVEL=4
SPU_MARKER='spu_get_ctrl'
SPU_PATCHES=[
 ('psxrecomp/runtime/src/spu.c',[("void spu_get_global_state(SpuGlobalState* out) {","/* Cheap read of SPUCNT for the per-sample event scheduler (spu_get_global_state builds the whole state). */\nuint16_t spu_get_ctrl(void) {\n    return (uint16_t)spu_regs[reg_index(0x1F801DAAu)];\n}\n\nvoid spu_get_global_state(SpuGlobalState* out) {")]),
 ('psxrecomp/runtime/include/spu.h',[("void spu_get_global_state(SpuGlobalState* out);","void spu_get_global_state(SpuGlobalState* out);\nuint16_t spu_get_ctrl(void);")]),
 ('psxrecomp/runtime/src/interrupts.c',[
  ("    SpuGlobalState state;\n    g_spu_sample_deadline_queries++;","    g_spu_sample_deadline_queries++;"),
  ("    spu_get_global_state(&state);\n    if ((state.ctrl & 0x0040u) == 0) {","    const uint16_t spu_ctrl = spu_get_ctrl();\n    if ((spu_ctrl & 0x0040u) == 0) {"),
  ("    SpuGlobalState state;\n    spu_get_global_state(&state);\n    if ((state.ctrl & 0x0040u) != 0) {","    const uint16_t spu_ctrl = spu_get_ctrl();\n    if ((spu_ctrl & 0x0040u) != 0) {"),
  ("    if ((state.ctrl & 0x0040u) != 0 &&\n        (psx_get_cycle_count() % 768u) == 0) {","    if ((spu_ctrl & 0x0040u) != 0 &&\n        (psx_get_cycle_count() % 768u) == 0) {")]),
]

def apply_spu_patch(folder):
    """Local performance patch for recompilation kits: the SPU sample scheduler asked for the complete SPU state (about a fifth of the
    CPU time during video) when it only needs the control register. The behaviour is identical.

    Edits are applied only when the original text is found exactly, so a different kit version is left alone.
    Returns 'applied', 'present', 'not-needed' or 'incompatible'.
    """
    folder=pathlib.Path(folder);texts={}
    for rel,edits in SPU_PATCHES:
        path=folder/rel
        if not path.is_file():return 'incompatible'
        texts[path]=path.read_text()
    if all(SPU_MARKER in text for text in texts.values()):return 'present'
    if not any(SPU_MARKER in text for text in texts.values()) and 'spu_get_global_state' not in texts[folder/'psxrecomp/runtime/src/interrupts.c']:return 'not-needed'  # newer runtimes no longer have the problem
    if any(SPU_MARKER in text for text in texts.values()):return 'incompatible'
    updated={}
    for rel,edits in SPU_PATCHES:
        path=folder/rel;text=texts[path]
        for old,new in edits:
            if text.count(old)!=1:return 'incompatible'
            text=text.replace(old,new,1)
        updated[path]=text
    for path,text in updated.items():
        backup=path.with_name(path.name+'.orig')
        if not backup.exists():backup.write_text(texts[path])
        path.write_text(text)
    return 'applied'

DISPLAY_PACKAGE='psx.deck.display'
DISPLAY_SOURCE=r"""/* Deck Library: display options for recompilation kits (frame interpolation at the display's refresh, widescreen). */
#include "mod_plugins.h"

static void deck_interpolation_activate(void) {
    (void)psx_mod_set_frame_interpolation_blend(PSX_MOD_FRAME_INTERPOLATION_LINEAR);
    (void)psx_mod_set_frame_interpolation(0);   /* 0 = follow the measured display refresh */
}

static void deck_widescreen_activate(void) {
    (void)psx_mod_set_fixed_display_aspect(16, 10);
}

PSX_MOD_CONSTRUCTOR(psx_register_deck_display_plugins) {
    (void)psx_mod_register_activation_plugin("psx.deck.interpolation", deck_interpolation_activate);
    (void)psx_mod_register_activation_plugin("psx.deck.widescreen", deck_widescreen_activate);
}
"""
DISPLAY_MANIFEST="""format_version = 5
id = "psx.deck.display"
version = "1.0.0"
name = "Steam Deck display"
author = "Deck Library"
description = "Frame interpolation at the display refresh and a 16:10 widescreen view, through the framework's own plugin interface."
resolver = "declarative"
save_compatibility = "shared"

[[target]]
game_id = "*"

[[feature]]
id = "interpolation"
name = "Frame interpolation"
description = "Presentation only: blends finished game frames at the display refresh. Game logic, audio and timers keep their original speed; fast movement can show ghosting."
group = "Visual"
default_enabled = false

[[plugin]]
feature = "interpolation"
id = "psx.deck.interpolation"

[[feature]]
id = "widescreen"
name = "Widescreen 16:10"
description = "Widens the 3D view to the Deck's 16:10 screen. Experimental: 2D screens and video stay 4:3."
group = "Visual"
default_enabled = false

[[plugin]]
feature = "widescreen"
id = "psx.deck.widescreen"
"""
CMAKE_ANCHOR='    ${PSXRECOMP_ROOT}/runtime/src/mod_builtin_bezel.c\n'

def apply_display_mod(folder):
    """Adds the Deck display mod (source, CMake entry, package) to a kit. Returns 'applied', 'present' or 'incompatible'."""
    folder=pathlib.Path(folder);root=folder/'psxrecomp'
    cmake=root/'runtime/runtime.cmake';source=root/'runtime/src/mod_builtin_deck.c';manifest=root/'mods/builtin/packages'/DISPLAY_PACKAGE/'1.0.0/manifest.toml'
    if not cmake.is_file() or not (root/'runtime/include/mod_plugins.h').is_file():return 'incompatible'
    text=cmake.read_text();header=(root/'runtime/include/mod_plugins.h').read_text()
    if 'psx_mod_set_fixed_display_aspect' not in header or 'psx_mod_set_frame_interpolation_blend' not in header:return 'incompatible'
    if 'mod_builtin_deck.c' in text and source.is_file() and manifest.is_file() and source.read_text()==DISPLAY_SOURCE and manifest.read_text()==DISPLAY_MANIFEST:return 'present'
    if 'mod_builtin_deck.c' not in text:
        if text.count(CMAKE_ANCHOR)!=1:return 'incompatible'
        backup=cmake.with_name(cmake.name+'.orig')
        if not backup.exists():backup.write_text(text)
        cmake.write_text(text.replace(CMAKE_ANCHOR,CMAKE_ANCHOR+'    ${PSXRECOMP_ROOT}/runtime/src/mod_builtin_deck.c\n',1))
    source.write_text(DISPLAY_SOURCE);manifest.parent.mkdir(parents=True,exist_ok=True);manifest.write_text(DISPLAY_MANIFEST)
    return 'applied'

def apply_runtime_patches(folder):
    """SPU speed-up plus the Deck display mod. 'applied' when anything changed, 'incompatible' when neither fits this kit,
    otherwise 'present' (or 'not-needed')."""
    spu=apply_spu_patch(folder);display=apply_display_mod(folder);smooth=apply_smooth60_patch(folder)
    outcomes=(spu,display,smooth)
    if 'applied' in outcomes:return 'applied'
    if all(o=='incompatible' for o in outcomes):return 'incompatible'
    return 'present' if 'present' in outcomes else 'not-needed'


# Smooth 60: the recompiled Spider-Man engine scales its logic by the vblank counter, but its main loop always waits one extra
# vblank before flipping, which caps it at 30 fps whatever the speed of the machine. The runtime is patched to (a) zero that one
# wait at the main loop's call site and (b) optionally run the guest CPU N times faster against the fixed-rate GPU and video so a
# frame fits in one vblank. Both are driven by environment variables, so a kit without them behaves exactly as before.
SMOOTH60_MARKER='DECK_WAITVB_FUNC'
SMOOTH60_PATCHES=[
 ('psxrecomp/runtime/include/psx_cyc.h',[("""static inline void psx_cyc_base(CPUState* cpu) {
    uint8_t w = cpu->read_absorb_which;
    if (cpu->read_absorb[w]) cpu->read_absorb[w]--;
    else                     psx_cyc_charge(1u);
}""","""/* Deck Library: CPU overclock. With g_psx_oc_div = N > 1 an instruction's base cost is charged once every N instructions
 * (the CPU runs N times faster against the fixed-rate GPU, timers and video). 0 or 1 = authentic. */
extern uint32_t g_psx_oc_div;
extern uint32_t g_psx_oc_ctr;
static inline void psx_cyc_base(CPUState* cpu) {
    uint8_t w = cpu->read_absorb_which;
    if (cpu->read_absorb[w]) cpu->read_absorb[w]--;
    else if (g_psx_oc_div > 1u) { if (++g_psx_oc_ctr >= g_psx_oc_div) { g_psx_oc_ctr = 0u; psx_cyc_charge(1u); } }
    else                     psx_cyc_charge(1u);
}""")]),
 ('psxrecomp/runtime/src/psx_cycles.c',[("void psx_advance_cycles_slow(uint32_t cycles) {","""/* Deck Library: CPU overclock divisor (see psx_cyc.h); DECK_CPU_OC=N sets it at start-up. */
uint32_t g_psx_oc_div = 0u;
uint32_t g_psx_oc_ctr = 0u;
void psx_set_cpu_overclock(uint32_t divisor) { g_psx_oc_div = divisor > 64u ? 64u : divisor; g_psx_oc_ctr = 0u; }
__attribute__((constructor)) static void psx_oc_from_env(void) {
    const char *e = getenv("DECK_CPU_OC");
    if (e && *e) psx_set_cpu_overclock((uint32_t)atoi(e));
}

void psx_advance_cycles_slow(uint32_t cycles) {""")]),
 ('psxrecomp/runtime/src/load_accel.c',[("int psx_vsync_query_hle_try(CPUState* cpu, uint32_t dispatch_addr) {\n","""int psx_vsync_query_hle_try(CPUState* cpu, uint32_t dispatch_addr) {
    /* Deck Library: DECK_WAITVB_FUNC is the game's wait-N-vblanks function and DECK_WAITVB_ZERO_RA a comma-separated list of
     * return addresses of calls to it that must not wait (a main loop's unconditional frame limiter). */
    {
        static int init = 0; static uint32_t wait_func = 0; static uint32_t zero_ra[8]; static int zero_n = 0;
        if (!init) {
            init = 1;
            const char *e = getenv("DECK_WAITVB_FUNC");
            wait_func = e ? (uint32_t)strtoul(e, 0, 0) : 0u;
            e = getenv("DECK_WAITVB_ZERO_RA");
            while (e && *e && zero_n < 8) {
                char *end = 0; uint32_t v = (uint32_t)strtoul(e, &end, 0);
                if (end == e) break;
                if (v) zero_ra[zero_n++] = v;
                e = (*end == ',') ? end + 1 : end;
                if (*end != ',') break;
            }
        }
        if (wait_func && dispatch_addr == wait_func) {
            for (int i = 0; i < zero_n; i++) if (cpu->gpr[31] == zero_ra[i]) { cpu->gpr[4] = 0u; break; }
        }
    }
""")]),
]
# Medido en la Deck: con el 60 real el juego se siente acelerado y los sticks son incontrolables; queda disponible pero apagado.
SMOOTH60_DEFAULT=False
SMOOTH60={'SLUS-00875':{'wait':'0x8005E748','zero':'0x8002C294','oc':8},'SLUS-01378':{'wait':'0x80069124','zero':'0x80031E88','oc':10}}

def apply_smooth60_patch(folder):
    """Add the frame-limiter and CPU-overclock hooks to a kit's runtime. 'applied', 'present' or 'incompatible' (different framework layout)."""
    folder=pathlib.Path(folder);texts={}
    for rel,edits in SMOOTH60_PATCHES:
        path=folder/rel
        if not path.is_file():return 'incompatible'
        texts[path]=path.read_text()
    if all(('g_psx_oc_div' in t or SMOOTH60_MARKER in t) for t in texts.values()):return 'present'
    updated={}
    for rel,edits in SMOOTH60_PATCHES:
        path=folder/rel;text=texts[path]
        if 'g_psx_oc_div' in text or SMOOTH60_MARKER in text:return 'incompatible'
        for old,new in edits:
            if text.count(old)!=1:return 'incompatible'
            text=text.replace(old,new,1)
        if 'getenv' in text and '#include <stdlib.h>' not in text:text='#include <stdlib.h>\n'+text
        updated[path]=text
    for path,text in updated.items():
        backup=path.with_name(path.name+'.orig-deck60')
        if not backup.exists():backup.write_text(texts[path])
        path.write_text(text)
    return 'applied'

def smooth60_env(serial):
    """Environment for a kit whose game is known to scale its logic by the vblank counter; {} for any other game."""
    known=SMOOTH60.get(serial)
    if not known:return {}
    return {'DECK_WAITVB_FUNC':known['wait'],'DECK_WAITVB_ZERO_RA':known['zero'],'DECK_CPU_OC':str(known['oc'])}

def overlay_command(folder):
    """Command the runtime runs to compile newly seen code overlays to native code with gcc (available inside the SDK)."""
    import shlex
    root=str(folder);q=shlex.quote
    return ' '.join(['python3',q(root+'/psxrecomp/tools/compile_overlays.py'),'--game-toml',q(root+'/build/game.toml'),'--recompiler',q(root+'/psxrecomp/recompiler/build/psxrecomp-game'),'--runtime-include',q(root+'/psxrecomp/runtime/include'),'--project-root',q(root),'--out-dir',q(root+'/build/cache'),'--compiler gcc'])

def ensure_overlay_compiler(folder):
    """Without `overlay_autocompile_cmd` the runtime never compiles the code a game loads on demand and interprets it forever."""
    import tomllib
    from .presets import patch_toml
    folder=pathlib.Path(folder);wanted=overlay_command(folder);changed=[]
    for path in (folder/'game.toml',folder/'build'/'game.toml'):
        if not path.is_file():continue
        text=path.read_text()
        try:data=tomllib.loads(text)
        except tomllib.TOMLDecodeError:continue
        runtime=data.get('runtime',{})
        if runtime.get('overlay_cache') is not True or runtime.get('overlay_autocompile_cmd')==wanted:continue
        path.write_text(patch_toml(text,{'runtime':{'overlay_autocompile_cmd':wanted}}));changed.append(str(path))
    return changed

VIDEO_TARGET={'supersampling':4,'geometry_correction':True,'perspective_texturing':True}
KIT_MODS=(('psx.enhancement.pgxp','pgxp',{}),('psx.deck.display','interpolation',{}),('psx.deck.display','widescreen',{}))
# Enabled by earlier versions and removed: Fast Loading speeds the whole game up for as long as it detects a load, and
# CD-streaming games (Spider-Man) are always loading; CD Speed can expose timing bugs. A state listing only these and the
# current features is ours to rewrite.
RETIRED_MODS=(('psx.enhancement.fast-loading','fast-loading'),('psx.enhancement.cd-speed','cd-speed'))

def mods_state_is_ours(state):
    """True when a kit's mod state is missing, empty or only lists features this module enables, so it may be rewritten."""
    import tomllib
    state=pathlib.Path(state)
    if not state.is_file():return True
    try:data=tomllib.loads(state.read_text())
    except tomllib.TOMLDecodeError:return False
    known={(pid,feature) for pid,feature,_ in KIT_MODS}|set(RETIRED_MODS)
    return all((f.get('package_id'),f.get('id')) in known and f.get('enabled') for f in data.get('feature',[]))

def enhance_kit(folder):
    """Highest picture the Deck screen supports for a recompilation kit, plus the kit's own safe mods.

    `[video]`: 4x supersampling (about 1280x960, the height of the 1280x800 panel), PGXP geometry/texture correction.
    The kit's runtime has no frame interpolation (its `frame_interpolation` key is ignored: it is mod-owned and no such mod ships). Mods: PGXP, fast loading (host pacing, cannot desync) and a 2x CD drive.
    Only keys the kit documents are written; a value the player already changed in `[video]` is left alone.
    Returns the files changed.
    """
    import tomllib
    from .presets import patch_toml
    folder=pathlib.Path(folder);changed=[]
    for path in (folder/'game.toml',folder/'build'/'game.toml'):
        if not path.is_file():continue
        text=path.read_text()
        try:current=tomllib.loads(text).get('video',{})
        except tomllib.TOMLDecodeError:continue
        missing={k:v for k,v in VIDEO_TARGET.items() if k not in current}
        if missing:path.write_text(patch_toml(text,{'video':missing}));changed.append(str(path))
    packages=next((d for d in (folder/'build'/'mods'/'packages',folder/'build'/'mods'/'bundled') if d.is_dir()),folder/'build'/'mods'/'packages')
    state=folder/'build'/'mods'/'state.toml'
    if packages.is_dir() and mods_state_is_ours(state):
        usable=[(pid,feature,values) for pid,feature,values in KIT_MODS if any((packages/pid).glob('*/manifest.toml'))]
        lines=['format_version = 2','']
        for pid in dict.fromkeys(p for p,_,_ in usable):
            version=sorted(path.parent.name for path in (packages/pid).glob('*/manifest.toml'))[-1];lines+=['[[package]]',f'id = "{pid}"',f'version = "{version}"','']
        for pid,feature,values in usable:
            lines+=['[[feature]]',f'package_id = "{pid}"',f'id = "{feature}"','enabled = true','']
            if values:lines+=['[feature.values]']+[f'{k} = {v}' for k,v in values.items()]+['']
        text='\n'.join(lines)
        if not state.is_file() or state.read_text()!=text:state.write_text(text);changed.append(str(state))
    return changed

# Deck defaults for the Zelda ports: 1280x800 panel, Spanish where the game carries it.
WWHD_ENV={'WWHD_LANGUAGE':'5','WWHD_FULLSCREEN':'1','WWHD_ASPECT':'16:10','WWHD_DRC_MODE':'auto','WWHD_INTERP':'1','WWHD_INTERP_FPS':'120','WWHD_INTERP_PACED':'1','WWHD_FXAA':'1','WWHD_ANISO':'1'}
# Picori renders the GBA picture 5x (1200x800: exactly the panel height) and keeps its 90 fps clock; ROM language 4 is Spanish.
PICORI_CONFIG={'fullscreen':True,'internal_scale':5,'upscale_method':'nearest','frame_time_ns':11111111,'widescreen_enabled':True,'vsync':True}

# A Link to the Past: the fan translation F01h (ROM-hacking translation 2195) applied over the USA ROM has this SHA-1.
ZELDA3_ES={'systems':['snes','sfc'],'sizes':[1048576,1049088],'sha1':{'461fcbd700d1332009c0e85a7a136e2a8e4b111e':'zelda3_es.sfc'},'strip_header':True,'name':'A Link to the Past (español)'}

def build_spanish_zelda3(home,us_data,progress=lambda text:None):
    """Apply a fan-translation UPS patch found in Downloads or the SNES ROM folder (loose or inside a zip) to the USA ROM.

    A patch counts only when every checksum matches and the result has the SHA-1 zelda3 expects for Spanish, so the other
    patches of the same pack (extras, 25th-anniversary logo) are skipped. Returns the written ROM path or ''.
    """
    import hashlib,zipfile
    from .patching import apply_ups
    home=pathlib.Path(home);wanted=set(ZELDA3_ES['sha1']);candidates=[]
    for folder in (home/'Downloads',home/'Emulation/roms/snes'):
        try:names=sorted(folder.iterdir())
        except OSError:continue
        for path in names:
            if path.suffix.lower()=='.ups' and path.stat().st_size<8*1024*1024:candidates.append((path.name,path.read_bytes))
            elif path.suffix.lower()=='.zip' and 'zelda' in path.name.lower() and path.stat().st_size<64*1024*1024:
                try:
                    with zipfile.ZipFile(path) as archive:
                        for item in archive.infolist():
                            if item.filename.lower().endswith('.ups') and item.file_size<8*1024*1024:candidates.append((item.filename,lambda d=archive.read(item):d))
                except (zipfile.BadZipFile,OSError):continue
    for name,read in candidates:
        try:
            patched=apply_ups(us_data,read())
        except (ValueError,OSError,zipfile.BadZipFile,RuntimeError):continue
        if hashlib.sha1(patched).hexdigest() in wanted:
            progress('Aplicando la traducción '+pathlib.PurePosixPath(name).name)
            target=home/'Emulation/roms/snes'/'The Legend of Zelda - A Link to the Past (Spanish).sfc';target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(patched);return str(target)
    return ''

def wwhd_env(home):
    """Environment for Wind Waker HD's setup and shader tools: the player's real config and data folders, whatever the current
    desktop session exports (a remote session can point XDG_CONFIG_HOME somewhere else, and the game would never find the result)."""
    from .runtime import clean_environment
    env=dict(clean_environment());home=pathlib.Path(home)
    env['XDG_CONFIG_HOME']=str(home/'.config');env['XDG_DATA_HOME']=str(home/'.local/share');env['XDG_CACHE_HOME']=str(home/'.cache')
    return env

def prepare_wwhd_shaders(home=None,progress=lambda text:None,run=None):
    """Compile Wind Waker HD's shaders and pipelines for this computer before playing (removes most first-visit stutter).

    Uses the port's own preparation module from its AppImage and the game already built in ~/.local/share/wwhd. It needs a graphics
    session that can present Vulkan: from a remote desktop without DRI3 it reports that and leaves the existing caches alone.
    Returns {'status','message'}.
    """
    from . import buildenv
    home=pathlib.Path(home or pathlib.Path.home());data=home/'.local/share/wwhd'
    appimages=sorted((home/'ports/WindWakerHD').glob('WindWakerHD-*.AppImage'))
    exe=data/'bin/wwhd';game=data/'game'
    if not appimages or not exe.is_file() or not game.is_dir():return {'status':'unavailable','message':'Primero hay que instalar y configurar Wind Waker HD.'}
    work_root=home/'.cache';work_root.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='wwhd-shaders-',dir=work_root) as temp:
        env=wwhd_env(home);run=run or (lambda command,**kw:buildenv.run(command,**kw))
        run([str(appimages[-1]),'--appimage-extract'],cwd=temp,progress=lambda _:None,sandbox=False,env=env)
        package=pathlib.Path(temp)/'squashfs-root';template=package/'tools/shadercache/template.bin'
        if not template.is_file():return {'status':'unavailable','message':'Esta versión del port no incluye la preparación de shaders.'}
        code=("import sys,json;sys.path.insert(0,sys.argv[1]+'/tools/installer');import shader_prebuild as s;from pathlib import Path\n"
              "root=s.default_cache_root(None,False)\n"
              "r=s.prepare(Path(sys.argv[2]),Path(sys.argv[3]),Path(sys.argv[4]),root,Path(sys.argv[1]),progress=lambda t,fraction=None:print('PROGRESS',t,flush=True))\n"
              "print('RESULT',json.dumps(r),flush=True)")
        lines=[]
        def seen(text):
            lines.append(text)
            if text.startswith('PROGRESS'):progress(text[9:])
        try:run(['python3','-c',code,str(package),str(game),str(template),str(exe)],cwd=temp,progress=seen,sandbox=False,env=env)
        except Exception as error:
            return {'status':'failed','message':'No se pudo preparar: '+str(error)[-200:]}
    result=next((l for l in reversed(lines) if l.startswith('RESULT')),'')
    try:info=json.loads(result[7:])
    except ValueError:info={}
    status=str(info.get('status','failed'))
    if status in ('ready','done','ok','prepared'):return {'status':'ready','message':'Shaders preparados.'}
    text=str(info.get('message') or '')
    if 'DRI3' in ' '.join(lines) or 'present' in text.lower() or status=='failed':
        return {'status':'failed','message':'Esta sesión no puede dibujar con Vulkan (por ejemplo un escritorio remoto). Repetir desde el escritorio de la Deck. '+text[:160]}
    return {'status':status,'message':text or 'Sin cambios.'}

def tune_port(record,folder):
    """Idempotent Deck defaults for a configured Zelda port. Returns the list of files or settings changed."""
    folder=pathlib.Path(folder);changed=[]
    if record.get('setup')=='wwhd' and record.get('env')!=WWHD_ENV:
        record['env']=dict(WWHD_ENV);changed.append('env')
    if record.get('setup')=='kit':
        serial=(record.get('disc') or {}).get('serial','')
        patched=(folder/'psxrecomp/runtime/src/load_accel.c').is_file() and SMOOTH60_MARKER in (folder/'psxrecomp/runtime/src/load_accel.c').read_text()
        wanted=smooth60_env(serial) if patched and SMOOTH60_DEFAULT else {}
        if record.get('env',{})!=wanted and (wanted or record.get('env')==smooth60_env(serial)):
            if wanted:record['env']=wanted
            else:record.pop('env',None)
            changed.append('env')
    if record.get('setup')=='rom' and record.get('configured') and (folder/'baserom_eu.gba').is_file():
        path=folder/'config.json'
        try:config=json.loads(path.read_text()) if path.is_file() else {}
        except ValueError:return changed
        wanted={**PICORI_CONFIG,'preferred_language':4}
        if any(config.get(k)!=v for k,v in wanted.items()):
            path.write_text(json.dumps({**config,**wanted},indent=4,sort_keys=True)+'\n');changed.append(str(path))
    return changed

def ensure_controller_default(folder):
    """Make Player 1 use the first game controller in a recompilation kit, unless game.toml already says otherwise.

    The runtime starts Player 1 on the keyboard and only its own launcher switches it, so a kit started
    directly (as Steam does) ignores the controller. `[controller] p1_device = "auto"` is the kit's own setting.
    Returns the files changed.
    """
    import tomllib
    from .presets import patch_toml
    changed=[]
    for path in (pathlib.Path(folder)/'game.toml',pathlib.Path(folder)/'build'/'game.toml'):
        if not path.is_file():continue
        text=path.read_text()
        try:current=tomllib.loads(text).get('controller',{})
        except tomllib.TOMLDecodeError:continue
        if current.get('p1_device'):continue
        path.write_text(patch_toml(text,{'controller':{'p1_device':'auto'}}));changed.append(str(path))
    return changed

def maintain(store=None,home=None):
    """Idempotent fixes for ports installed by earlier versions. Returns what was changed."""
    store=store or Store();root=ports_root(home);changed=[]
    for record in records(store).values():
        folder=folder_for(record,home)
        if not record.get('external_install') and record.get('setup')=='kit' and folder.is_dir():changed+=ensure_controller_default(folder)+ensure_overlay_compiler(folder)+enhance_kit(folder)
    saved=records(store)
    for repository,record in saved.items():
        folder=folder_for(record,home)
        if not record.get('external_install') and record.get('setup') in ('rom','wwhd','kit') and folder.is_dir():
            done=tune_port(record,folder)
            if done:
                changed+=done;atomic_json(store.root/'ports.json',{**records(store),repository:record})
                if (folder/'.deck-library-port.json').is_file():atomic_json(folder/'.deck-library-port.json',record)
    return list(dict.fromkeys(changed))

LONGSHOT_ENV=('RX_VK_MESH_NOCULL=2c56dc1006942f74','HOS_HANDHELD=1','RX_VK_VRAM_MB=1200','RX_VK_TEX_MAX_MB=128','RX_VK_TEX_MAX_DIM=1024','RX_VK_MIRROR_MB=256','RX_VK_WAIT_GPU=1')

def ensure_longshot_env(game):
    """The Deck's switches in the game's longshot_env.txt: without the first one the GPU hangs in Kokiri Forest. A file that already
    exists keeps every line it has (an update never overwrites the person's own switches) and only gets the culling fix when it lacks it."""
    path=pathlib.Path(game)/'longshot_env.txt'
    try:text=path.read_text(encoding='utf-8')
    except FileNotFoundError:text=None
    if text is None:path.write_text('\n'.join(LONGSHOT_ENV)+'\n',encoding='utf-8');return 'created'
    if re.search(r'^\s*RX_VK_MESH_NOCULL\s*=',text,re.M):return 'kept'
    path.write_text(text.rstrip('\n')+('\n' if text.strip() else '')+LONGSHOT_ENV[0]+'\n',encoding='utf-8');return 'fixed'

def configure(repository,store=None,games=(),progress=print,home=None,run=None,cancel=None):
    """Prepare an installed port with what the Deck already has: the disc from the library and, for kits, the BIOS found by hash.

    kit: verify the disc, generate the recompiled code and build it inside the SDK, then store the BIOS choice.
    openpete: pre-build the game module inside the SDK and remember the disc.
    ctr: copy the raw BIN as ctr-u.bin into the game's data folder.
    Returns the updated record; raises ValueError with what is missing.
    """
    from . import buildenv
    given_run=run
    store=store or Store();home=pathlib.Path(home or pathlib.Path.home());run=run or buildenv.run
    record=refresh_kit(store,repository,home)
    if not record or not record.get('setup'):raise ValueError('Este port no necesita configuración.')
    inputs=record.get('inputs') or {}
    games=[*games,*[(pathlib.Path(p).name,p) for k,p in inputs.items() if k in ('disc','wiiu') and p]]
    folder=folder_for(record,home)
    if not folder.is_dir():raise ValueError('La carpeta del port ya no existe: '+str(folder))
    problems=[text for ok,text in requirements(record,games,home) if ok is False]
    if problems:raise ValueError('Faltan requisitos:\n'+'\n'.join(problems))
    disc=find_disc(record['disc'],games) if record.get('disc') else None
    if record.get('disc') and not disc:raise ValueError('No se encontró el disco '+record['disc']['serial']+' en un formato legible (BIN, ISO o CUE).')
    kind=record['setup'];executable=folder/record['executable']
    if cancel is not None and kind in ('kit','openpete','zelda3','wwhd'):
        unstoppable=run
        def run(command,until=None,**options):
            code=unstoppable(command,until=lambda:cancel.is_set() or bool(until and until()),**options);check_cancel(cancel);return code
    if kind=='switch_launcher':
        from .switch_port import prepared
        if prepared(record,home):
            record['configured']=True
            saved=records(store);saved[repository]=record;atomic_json(store.root/'ports.json',saved)
            return record
        from .original_data import validate,find_source
        source=validate(find_source(record,games,home),record['original_data'])
        record.update(configured=True,configured_with=source.name,inputs={**inputs,'original_data':str(source)})
        saved=records(store);saved[repository]=record;atomic_json(store.root/'ports.json',saved);atomic_json(folder/'.deck-library-port.json',record)
        progress('Archivos preparados. El primer inicio compila el juego con el asistente del port.')
        return record
    if kind=='dante':
        from .dante import find_source,prepare,arguments
        source=find_source(record,games,home)
        prepare(folder,source,record['original_data'],store,progress,given_run,cancel)
        record.update(configured=True,configured_with=pathlib.Path(source).name,args=arguments())
        saved=records(store);saved[repository]=record;atomic_json(store.root/'ports.json',saved);atomic_json(folder/'.deck-library-port.json',record);return record
    if kind=='longshot':
        from .original_data import validate,find_source
        game=folder/'game';app=folder/str(record.get('executable') or '')
        if not app.is_file() or app.is_symlink() or not app.resolve().is_relative_to(folder.resolve()):raise ValueError('El paquete no contiene el constructor de Longshot.')
        app.chmod(app.stat().st_mode|0o111);jobs=str(min(4,os.cpu_count() or 2));state={'last':-1}
        def relay(line):
            found=re.match(r'@@progress ([0-9.]+)',line)
            if found:
                percent=int(float(found[1])*100)
                if percent!=state['last']:state['last']=percent;progress('Compilando Longshot: '+str(percent)+' %. Con la Deck, más de una hora.')
        if (game/'longshot_options.ini').is_file():
            command=[str(app),'--cli','--update',str(game),'--no-prepare-shaders'];source=game;progress('Actualizando el juego ya compilado con el constructor nuevo.')
        else:
            source=validate(find_source(record,games,home),record['original_data'])
            command=[str(app),'--cli','--game',str(source),'--out',str(game),'--jobs',jobs,'--no-prepare-shaders']
        check_cancel(cancel)
        run(command,cwd=str(folder),progress=relay,sandbox=False,**({'until':cancel.is_set} if cancel is not None else {}))
        check_cancel(cancel)
        if not (game/'longshot_options.ini').is_file():raise ValueError('El constructor terminó sin generar el juego. Revisar su registro.')
        ensure_longshot_env(game)
        record.update(configured=True,configured_with=source.name,args=['--play',str(game)])
        saved=records(store);saved[repository]=record;atomic_json(store.root/'ports.json',saved);atomic_json(folder/'.deck-library-port.json',record);return record
    if kind=='b2recomp':
        from .original_data import validate
        source=validate(inputs.get('original_data',''),record['original_data'])
        python=next((p for p in sorted((folder/'deps/python/bin').glob('python3.*'),reverse=True) if re.fullmatch(r'python3\.\d+',p.name)),folder/'deps/python/bin/python3');script=folder/'scripts/setup.py'
        if not python.is_file() or not script.is_file():raise ValueError('El paquete no contiene el constructor Linux completo de Bayonetta 2.')
        for executable in [*list((folder/'deps/python/bin').glob('*')),folder/'deps/zig/zig']:
            if executable.is_file():executable.chmod(executable.stat().st_mode|0o111)
        progress('Compilando Bayonetta 2. Los archivos originales se conservan en su carpeta.')
        check_cancel(cancel)
        run([str(python),str(script),'--dump',str(source),'--jobs',str(min(4,os.cpu_count() or 2))],cwd=str(folder),progress=progress,sandbox=False,**({'until':cancel.is_set} if cancel is not None else {}))
        check_cancel(cancel)
        if not (folder/'build-linux/game_native').is_file():raise ValueError('El constructor terminó sin generar game_native. Revisar el registro de compilación.')
        record.update(configured=True,configured_with=source.name)
        saved=records(store);saved[repository]=record;atomic_json(store.root/'ports.json',saved);atomic_json(folder/'.deck-library-port.json',record);return record
    if kind=='original_data':
        from .original_data import prepare,find_source
        original=prepare(folder,find_source(record,games,home),record['original_data'],progress,cancel=cancel)
        record.update(configured=True,configured_with=pathlib.Path(original).name)
        from .broken_bond import defaults
        defaults(folder,record)
        saved=records(store);saved[repository]=record;atomic_json(store.root/'ports.json',saved);atomic_json(folder/'.deck-library-port.json',record);return record
    if kind=='kit':
        if not disc['cue']:raise ValueError('El kit necesita el archivo .cue del disco.')
        bios=find_bios(record['bios']['sha256'],home,[inputs.get('bios')]);cli='psxrecomp/psxrecomp_cli.py';base=['python3',cli]
        ensure_controller_default(folder);ensure_overlay_compiler(folder);enhance_kit(folder)
        outcome=apply_runtime_patches(folder)
        if outcome=='incompatible':progress('Esta versión del kit no admite la mejora de rendimiento; se compila sin ella')
        record['patch_level']=PATCH_LEVEL if outcome in ('applied','present','not-needed') else 0
        progress('Verificando el disco');run([*base,'verify-disc','--config','game.toml','--project-root','.','--disc',disc['cue']],cwd=str(folder),progress=progress)
        progress('Generando el juego a partir del disco');run([*base,'generate','--config','game.toml','--project-root','.','--disc',disc['cue'],'--bios',bios],cwd=str(folder),progress=progress)
        progress('Compilando (varios minutos)');run([*base,'rebuild','--config','game.toml','--project-root','.','--build-dir','build','--target','psx-runtime','--exe-basename',executable.name,'--no-pgo'],cwd=str(folder),progress=progress)
        ensure_controller_default(folder);ensure_overlay_compiler(folder);enhance_kit(folder)
        config=folder/'build/bios.cfg'
        if not config.is_file():
            staged=sorted((folder/'psxrecomp/bios').glob('*.[Bb][Ii][Nn]'))
            if not staged:raise ValueError('La BIOS no quedó preparada junto al juego.')
            config.parent.mkdir(parents=True,exist_ok=True);config.write_text(str(staged[0])+'\n')
    elif kind=='openpete':
        # Up to 0.4 the module stays beside the program; from 0.5 on it goes to the player's data folder, shared by later versions.
        module=executable.parent/'usr/spyro1-recomp.so';shared=home/'.local/share/openpete/modules';receipt=folder/'.deck-library-port.json';playing=[]
        def built():
            since=receipt.stat().st_mtime if receipt.is_file() else 0
            return module.is_file() or any(path.stat().st_mtime>=since for path in shared.glob('**/spyro1-recomp.so'))
        def relay(line):
            if 'loop: frame=' in str(line):playing.append(True)  # it already runs the game: an earlier module was good enough
            progress(line)
        if not built():
            progress('Compilando OpenPete desde el disco (menos de un minuto)')
            run([str(executable),'--disc',disc['source'],'--headless'],cwd=str(executable.parent),progress=relay,until=lambda:bool(playing) or built())
            if not playing and not built():raise RuntimeError('OpenPete no llegó a compilar su módulo.')
        record['args']=['--disc',disc['source'],'--fullscreen','1']
    elif kind in ('ctr','ctr_native'):
        source=pathlib.Path(disc['bin'])
        if not source.is_file() or source.stat().st_size%2352:raise ValueError('CTR necesita un BIN crudo MODE2/2352; el archivo '+source.name+' no tiene ese formato.')
        target=(folder if kind=='ctr_native' else home/DATA_CTR)/'assets/ctr-u.bin';target.parent.mkdir(parents=True,exist_ok=True)
        if not target.is_file() or target.stat().st_size!=source.stat().st_size:
            progress('Copiando el disco como ctr-u.bin');temporary=target.with_suffix('.part');shutil.copyfile(source,temporary);temporary.replace(target)
    elif kind=='rom':
        found=find_rom(record['rom'],home,[inputs.get('rom')])
        if not found:raise ValueError('No se encontró la ROM de '+record['rom']['name']+'.')
        target=folder/found['target'];progress('Copiando la ROM como '+found['target']);data=pathlib.Path(found['path']).read_bytes()
        target.write_bytes(data[512:] if found['header'] else data)
        disc={'name':pathlib.Path(found['path']).name}
    elif kind=='zelda3':
        import shlex
        found=find_rom(record['rom'],home,[inputs.get('rom')])
        if not found:raise ValueError('No se encontró la ROM de '+record['rom']['name']+'.')
        data=pathlib.Path(found['path']).read_bytes();(folder/found['target']).write_bytes(data[512:] if found['header'] else data)
        progress('Instalando Pillow y PyYAML (solo para extraer los recursos)')
        run(['python3','-m','pip','install','--quiet','--target',str(folder/'pylibs'),'Pillow','PyYAML'],cwd=str(folder),progress=progress)
        progress('Compilando y extrayendo los recursos de la ROM')
        run(['sh','-c','PYTHONPATH='+shlex.quote(str(folder/'pylibs'))+' make -j8'],cwd=str(folder),progress=progress)
        for name in ('zelda3','zelda3_assets.dat'):
            if not (folder/name).is_file():raise RuntimeError('La compilación no generó '+name+'.')
        ini=folder/'zelda3.ini'
        if ini.is_file():
            text=ini.read_text()
            for key,value in (('ExtendedAspectRatio','16:10'),('Fullscreen','1'),('EnhancedMode7','1'),('NoSpriteLimits','1'),('NewRenderer','1'),('LinearFiltering','0')):text=re.sub(r'(?m)^'+key+r'\s*=.*$',key+' = '+value,text,count=1)
            ini.write_text(text)
        spanish=find_rom(ZELDA3_ES,home)
        if not spanish:
            built=build_spanish_zelda3(home,data[512:] if found['header'] else data,progress)
            if built:spanish=find_rom(ZELDA3_ES,home)
        if spanish:
            progress('Extrayendo los textos en español de la traducción')
            data=pathlib.Path(spanish['path']).read_bytes();(folder/'zelda3_es.sfc').write_bytes(data[512:] if spanish['header'] else data)
            prefix='PYTHONPATH='+shlex.quote(str(folder/'pylibs'))+' python3 assets/restool.py '
            run(['sh','-c',prefix+'--extract-dialogue -r zelda3_es.sfc && '+prefix+'--languages=es'],cwd=str(folder),progress=progress)
            if ini.is_file():ini.write_text(re.sub(r'(?m)^#\s*Language\s*=.*$|^Language\s*=.*$','Language = es',ini.read_text(),count=1))
        # Inside the SDK SDL tries JACK first and gives up; PulseAudio (PipeWire's server on the Deck) is the one that works.
        record['env']={'SDL_AUDIODRIVER':'pulseaudio'};disc={'name':pathlib.Path(found['path']).name}
    elif kind=='wwhd':
        image=find_wiiu_image(record['wiiu'],games)
        if not image:raise ValueError('No se encontró el disco de Wind Waker HD en la biblioteca.')
        archive=image.lower().endswith('.wua');region='USA' if '(usa' in image.lower() else 'EUR';keys=None
        if not archive:
            keys=wiiu_keys(record['wiiu']['title'],region,home)
            if not all(keys):raise ValueError('Faltan las claves de Wii U en keys.txt (clave del disco '+region+' y clave común).')
        appimage=folder/record['executable'];work_root=home/'.cache';work_root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='wwhd-setup-',dir=work_root) as temp:
            temp=pathlib.Path(temp);os.chmod(temp,0o700)
            progress('Desempaquetando la herramienta de instalación')
            run([str(appimage),'--appimage-extract'],cwd=str(temp),progress=lambda _:None,sandbox=False)
            command=['python3','tools/installer/setup.py','--yes','--no-launch','--no-shortcuts']
            if archive:command+=['--archive',image]
            else:
                for name,value in (('disc.key',keys[0]),('common.key',keys[1])):
                    key=temp/name;fd=os.open(key,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                    with os.fdopen(fd,'w') as out:out.write(value+'\n')
                command+=['--image',image,'--disc-key',str(temp/'disc.key'),'--common-key',str(temp/'common.key')]
            progress('Preparando el juego: extrae, traduce y compila (unos 10 minutos)')
            run(command,cwd=str(temp/'squashfs-root'),progress=progress,sandbox=False,env=wwhd_env(home))
        disc={'name':pathlib.Path(image).name}
    else:raise ValueError('Tipo de configuración desconocido: '+str(kind))
    tune_port(record,folder)
    record['configured']=True;record['configured_with']=disc['name'] if disc else '';record['configured_date']=time.strftime('%Y-%m-%dT%H:%M:%S')
    saved=records(store);saved[repository]=record;atomic_json(store.root/'ports.json',saved);atomic_json(folder/'.deck-library-port.json',record)
    return record
