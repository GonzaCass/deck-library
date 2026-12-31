import { type CSSProperties, type ReactNode, useEffect, useRef, useState } from 'react';
import {
  AppWindow, ChevronRight, Cpu, Download, EyeOff, FileJson, FolderOpen, Gamepad2, Image, ImagePlus, Languages, LayoutGrid, LifeBuoy, type LucideIcon,
  MessageSquare, Package, Palette, Pencil, Puzzle, Share2, SlidersHorizontal, Stethoscope, Trash2, TriangleAlert, Users, Wrench, X,
} from 'lucide-react';
import { type GameItem, type ToolCard, fetchTools } from './api';
import { sound } from './audio';
import { focusFirst } from './focus';
import { L } from './i18n';

export type SectionId = 'settings' | 'profiles' | 'look' | 'steam' | 'files' | 'help';

/** Where each tool of a game goes, in the order it is listed. A tool missing here goes to Help. */
const PLACES: Record<SectionId, string[]> = {
  settings: ['options', 'language', 'eden-version-game', 'proton', 'components'],
  profiles: ['community', 'publish', 'profile-files'],
  look: ['edit', 'cover-file'],
  steam: ['steam-art', 'steam-controller', 'steam-edit', 'steam-remove'],
  files: ['content', 'rom', 'delete'],
  help: ['gtaiv', 'broken-bond', 'shattered', 'diagnostics'],
};
const TOOL_ICONS: Record<string, LucideIcon> = {
  options: SlidersHorizontal, language: Languages, 'eden-version-game': Cpu, proton: Cpu, components: Puzzle,
  community: Users, publish: Share2, 'profile-files': FileJson, edit: Pencil, 'cover-file': ImagePlus,
  'steam-art': Image, 'steam-controller': Gamepad2, 'steam-edit': AppWindow, 'steam-remove': Trash2,
  content: Package, rom: LayoutGrid, delete: Trash2, diagnostics: Stethoscope,
};
const COLORS: Record<SectionId, string> = { settings: '#22d3ee', profiles: '#a78bfa', look: '#fbbf24', steam: '#60a5fa', files: '#34d399', help: '#fb7185' };
const ICONS: Record<SectionId, LucideIcon> = { settings: SlidersHorizontal, profiles: Users, look: Palette, steam: Gamepad2, files: FolderOpen, help: LifeBuoy };

const placeOf = (id: string) => (Object.keys(PLACES) as SectionId[]).find((s) => PLACES[s].includes(id)) ?? 'help';
const color = (id: SectionId) => ({ '--section': COLORS[id] }) as CSSProperties;

function sectionTexts(id: SectionId, game: GameItem, tools: ToolCard[]): [string, string] {
  switch (id) {
    case 'settings': return [L('Ajustes', 'Settings'), game.kind === 'emulated' ? L('Gráficos, idioma y emulador', 'Graphics, language and emulator') : L('Gráficos y compatibilidad', 'Graphics and compatibility')];
    case 'profiles': return [L('Perfiles compartidos', 'Shared profiles'), tools.some((t) => t.id === 'community') ? L('Usar, publicar o importar ajustes', 'Use, publish or import settings') : L('Importar o exportar los ajustes', 'Import or export the settings')];
    case 'look': return [L('Nombre y carátula', 'Name and cover'), L('Cómo aparece en la biblioteca', 'How it looks in the library')];
    case 'steam': return ['Steam', game.in_steam ? L('Imágenes, mando y acceso', 'Images, controller and shortcut') : L('Abrir el juego desde Steam', 'Open the game from Steam')];
    case 'files': return [L('Archivos', 'Files'), game.platform === 'Switch' ? L('Actualizaciones, DLC y carpeta', 'Updates, DLC and folder') : L('Carpeta y espacio del juego', 'Folder and space of the game')];
    default: return [L('Ayuda', 'Help'), L('El juego no abre o anda mal', 'It does not open or runs badly')];
  }
}

export function useGameTools(gameId: string | null, version: number) {
  const [found, setFound] = useState<{ id: string; tools: ToolCard[] }>({ id: '', tools: [] });
  useEffect(() => {
    if (!gameId) return;
    let alive = true;
    void fetchTools('game', gameId).then((res) => { if (alive && res) setFound({ id: gameId, tools: res.tools }); });
    return () => { alive = false; };
  }, [gameId, version]);
  return found.id === gameId ? found.tools : [];
}

/** What can be done with a game besides playing it: one tile for each reason to come here. */
export function GameSections({ game, tools, onOpen }: { game: GameItem; tools: ToolCard[]; onOpen: (id: SectionId) => void }) {
  // A section never opens empty: some hold only tools, and a game may have none of them.
  const own: SectionId[] = game.in_steam ? ['look', 'files', 'help'] : ['look', 'files', 'help', 'steam'];
  const shown = (Object.keys(PLACES) as SectionId[]).filter((id) => own.includes(id) || tools.some((t) => placeOf(t.id) === id));
  return (
    <section className="game-sections" aria-label={L('Opciones del juego', 'Game options')}>
      {shown.map((id) => {
        const Icon = ICONS[id];
        const [title, text] = sectionTexts(id, game, tools);
        return (
          <button key={id} type="button" data-section={id} style={color(id)} onClick={() => { sound.confirmChime(); onOpen(id); }}>
            <span className="section-icon"><Icon size={21} /></span>
            <span className="section-text"><strong>{title}</strong><small>{text}</small></span>
            <ChevronRight size={17} className="section-more" />
          </button>
        );
      })}
    </section>
  );
}

export interface SectionActions {
  tool: (id: string) => void;
  addToSteam: () => void;
  findCover: () => void;
  folder: () => void;
  portFiles?: () => void;
  hide: () => void;
  ask: () => void;
  report: () => void;
}
interface Row { id: string; Icon: LucideIcon; label: string; text: string; danger?: boolean; run: () => void }

/** The options of one section, on top of the page of the game. */
export function SectionDialog({ id, game, tools, actions, onClose, children }: { id: SectionId; game: GameItem; tools: ToolCard[]; actions: SectionActions; onClose: () => void; children?: ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { focusFirst(box.current?.querySelector('.section-rows') ?? null); }, []);
  const at = (tool: ToolCard) => { const i = PLACES[id].indexOf(tool.id); return i < 0 ? 99 : i; };
  const rows: Row[] = tools.filter((t) => placeOf(t.id) === id).sort((a, b) => at(a) - at(b))
    .map((t) => ({ id: t.id, Icon: TOOL_ICONS[t.id] ?? Wrench, label: t.label, text: t.text, danger: t.tone === 'danger', run: () => actions.tool(t.id) }));
  if (id === 'steam' && !game.in_steam) rows.unshift({ id: 'add', Icon: Gamepad2, label: L('Añadir a Steam', 'Add to Steam'), text: L('Crea un acceso directo para abrirlo desde Steam.', 'Creates a shortcut to open it from Steam.'), run: actions.addToSteam });
  if (id === 'look') {
    rows.unshift({ id: 'cover', Icon: Image, label: L('Buscar otra carátula', 'Find another cover'), text: L('Elegir entre las que hay en internet.', 'Choose from the ones available online.'), run: actions.findCover });
    rows.push({ id: 'hide', Icon: EyeOff, label: L('Ocultar de la biblioteca', 'Hide from the library'), text: L('No borra nada. Se recupera desde Ajustes, Herramientas.', 'Deletes nothing. It can be shown again from Settings, Tools.'), run: actions.hide });
  }
  if (id === 'files') {
    if (actions.portFiles) rows.unshift({ id: 'port', Icon: Download, label: L('Archivos y actualización del port', 'Port files and update'), text: L('Versión instalada, archivos que necesita y desinstalar.', 'Installed version, files it needs and uninstall.'), run: actions.portFiles });
    rows.unshift({ id: 'folder', Icon: FolderOpen, label: L('Abrir la carpeta', 'Open the folder'), text: L('Ver los archivos del juego en la Deck.', 'See the files of the game on the Deck.'), run: actions.folder });
  }
  if (id === 'help') rows.push(
    { id: 'report', Icon: TriangleAlert, label: L('Avisar de un problema', 'Report a problem'), text: L('Contar qué falla para que se pueda revisar.', 'Say what fails so it can be looked at.'), run: actions.report },
    { id: 'ask', Icon: MessageSquare, label: L('Pedir ayuda con este juego', 'Ask for help with this game'), text: L('Hacer una pregunta o pedir un ajuste.', 'Ask a question or request a setting.'), run: actions.ask },
  );
  rows.sort((a, b) => Number(Boolean(a.danger)) - Number(Boolean(b.danger)));
  const [title] = sectionTexts(id, game, tools);
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card section-dialog" style={color(id)} role="dialog" aria-modal="true" aria-label={title} ref={box} onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <div><h2>{title}</h2><p>{game.name}</p></div>
          <button type="button" className="console-picker-btn" data-close onClick={onClose}><X size={14} /> {L('Cerrar', 'Close')}</button>
        </div>
        <div className="section-rows">
          {rows.map(({ id: key, Icon, label, text, danger, run }) => (
            <button key={key} type="button" className={danger ? 'danger' : ''} onClick={run}>
              <span className="section-icon"><Icon size={19} /></span>
              <span className="section-text"><strong>{label}</strong><small>{text}</small></span>
              <ChevronRight size={17} className="section-more" />
            </button>
          ))}
        </div>
        {children}
      </div>
    </div>
  );
}
