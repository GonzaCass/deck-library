#!/usr/bin/env python3
import argparse,json,os,pathlib,sys
from deck_library.models import Store

def main():
    from deck_library import i18n
    from deck_library.installations import settings
    i18n.set_language(i18n.detect(settings(Store())))
    parser=argparse.ArgumentParser(description=i18n.translate('Deck Library — ports y juegos emulados, juntos en Steam'))
    parser.add_argument('--gaming',action='store_true',help=i18n.translate('Abrir a pantalla completa desde Steam'))
    sub=parser.add_subparsers(dest='action')
    for name in ('scan','sync','launch','check','import-pc','receive-pc','bridge'):
        p=sub.add_parser(name)
        if name in ('launch','check'):p.add_argument('id')
        p.add_argument('--data-dir')
        if name=='import-pc':p.add_argument('manifest')
        if name=='bridge':
            p.add_argument('--port',type=int,default=0)
            p.add_argument('--demo',action='store_true')
            p.add_argument('--updates',action='store_true')
            p.add_argument('--static')
        if name=='receive-pc':
            p.add_argument('--host')
            p.add_argument('--persistent',action='store_true')
        if name=='sync':
            p.add_argument('--no-wait',action='store_true')
            p.add_argument('--before-steam',action='store_true')
    args=parser.parse_args()
    if not args.action:
        # Steam shortcuts can call app.py directly instead of launch.sh: they get the same window.
        base=pathlib.Path(__file__).resolve().parent
        for binary in ('appdir/AppRun','deck-library','DeckLibrary.AppImage'):
            if os.access(base/binary,os.X_OK) and (base/binary).is_file():os.execv('/usr/bin/env',['env','bash',str(base/'launch.sh')])
        if os.environ.get('DISPLAY'):os.environ.setdefault('GDK_BACKEND','x11')
        from deck_library.gui import run
        run();return 0
    store=Store(args.data_dir)
    if args.action=='bridge':
        from deck_library.ui_bridge import serve
        return serve(store,port=args.port,demo=args.demo,static_dir=args.static,background=args.updates)
    if args.action=='receive-pc':
        import threading
        from deck_library.lan_transfer import Receiver
        done=threading.Event()
        receiver=Receiver(store,host=args.host,persistent=args.persistent,
                          completed=lambda _:None if args.persistent else done.set()).start()
        print(json.dumps({'address':receiver.endpoint,'code':receiver.open_pairing() if args.persistent else receiver.code}),flush=True)
        try:
            while not done.wait(.5) and not receiver.closed.is_set():pass
        finally:receiver.close()
        return int(not done.is_set())
    if args.action=='import-pc':
        from deck_library.pc_transfer import import_bundle
        entry=import_bundle(args.manifest,store)
        print(json.dumps(entry.to_dict(),ensure_ascii=False));return 0
    if args.action=='scan':
        from deck_library.discovery import scan
        print(json.dumps([e.to_dict() for e in scan()],indent=2,ensure_ascii=False));return 0
    if args.action=='sync':
        from deck_library.service import sync
        try:
            if args.before_steam:
                from deck_library.steam_sync import before_steam
                result=before_steam(store)
            else:result=sync(store,wait=not args.no_wait)
        except Exception as error:
            from deck_library.models import atomic_json
            atomic_json(store.root/'last-sync.json',{'state':'failed','error':str(error)})
            raise
        print(json.dumps(result));return 0
    entry=next((e for e in store.load() if e.id==args.id),None)
    if entry is None:raise ValueError('El juego ya no está en la biblioteca. Volver a agregarlo desde Deck Library.')
    if args.action=='check':
        from deck_library.runtime import diagnostics
        issues,log=diagnostics(entry,store);print(json.dumps({'issues':issues,'log':log},ensure_ascii=False,indent=2));return int(bool(issues))
    from deck_library.runtime import launch
    from deck_library import history
    from deck_library import deck_game_import,deck_game_sync
    entry=deck_game_import.launch_entry(store,entry)
    history.record(store,entry.id)
    return deck_game_sync.launch(entry,store,launch)

if __name__=='__main__':
    try:sys.exit(main())
    except Exception as error:
        try:
            import traceback
            folder=Store().root/'logs';folder.mkdir(parents=True,exist_ok=True,mode=0o700)
            log=folder/'app-error.log'
            with log.open('a') as output:log.chmod(0o600);output.write(traceback.format_exc()+'\n')
        except OSError:pass
        if len(sys.argv)>1 and sys.argv[1]=='launch':
            from deck_library.runtime import show_error
            show_error(str(error))
        from deck_library import i18n
        print('Deck Library:',i18n.translate(str(error)),file=sys.stderr);sys.exit(1)
