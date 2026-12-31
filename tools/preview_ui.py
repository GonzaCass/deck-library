#!/usr/bin/env python3
"""Serve the built interface with a temporary fictional library, for screenshots. Never reads a personal library.

Build deck-ui first (`npm run build`). Needs rsvg-convert for the sample covers. Prints the port and token; open http://127.0.0.1:PORT/?port=PORT&token=TOKEN
"""
import argparse,os,pathlib,subprocess,sys,tempfile,time

ROOT=pathlib.Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--language',choices=('es','en'),default='en');parser.add_argument('--port',type=int,default=0)
    parser.add_argument('--ps5',action='store_true',help='Add a sample PS5 at 192.168.1.30')
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='deck-library-preview-') as folder:
        os.environ.update(HOME=folder,XDG_CACHE_HOME=folder+'/.cache',DECK_LIBRARY_LANG=args.language)
        from demo_library import fictional_entries
        from deck_library import ecosystem,history,ui_bridge
        from deck_library.installations import DEFAULTS,save_settings
        from deck_library.models import Store,atomic_json
        store=Store(pathlib.Path(folder)/'store');store.root.mkdir(parents=True,exist_ok=True);entries=fictional_entries(store,args.language)
        for entry in entries:  # the interface only serves bitmap covers
            subprocess.run(['rsvg-convert',entry.cover,'-o',entry.cover+'.png'],check=True);entry.cover+='.png'
        if args.ps5:
            import demo_ps5
            demo_ps5.join(store,entries,folder)
        store.save(entries)
        # A sample drive instead of the ones in the computer that takes the screenshots.
        gb=1000**3;ecosystem.storage_volumes=lambda home=None:[{'id':'demo','label':'Almacenamiento interno (NVMe)','kind':'internal','path':'/home/deck','mount':'/home','total_bytes':512*gb,'used_bytes':318*gb,'free_bytes':194*gb,'reserve_bytes':10*gb,'usable_bytes':184*gb,'used_percent':62.1,'low_space':False}]
        for index,entry in enumerate(entries):history.record(store,entry.id,now=int(time.time())-index*3600)
        save_settings({**DEFAULTS,'onboarding_complete':True,'language':args.language,'artwork_provider':'off','favorites':[entry.id for entry in entries[:2]],**({'ps5_address':'192.168.1.30'} if args.ps5 else {})},store)
        atomic_json(store.root/'updates.json',{'checked':time.time(),'app_checked':time.time(),'errors':[],'catalog':[{'name':entry.name,'installed':'v1.0.0','latest':'v1.1.0','repository':f'example/demo-{index}','page':'','notes':notes} for index,(entry,notes) in enumerate(zip([e for e in entries if e.kind=='port'],(
            ['- Menús legibles en pantallas chicas\n- El mando vuelve a responder después de suspender','- Correcciones de sonido'] if args.language=='es' else ['- Readable menus on small screens\n- The controller responds again after sleep','- Sound fixes'])))]})
        ui_bridge.serve(store,port=args.port,static_dir=str(ROOT/'deck-ui/dist'))

if __name__=='__main__':main()
