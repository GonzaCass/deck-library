"""Long tasks: progress, log and an ending that is still known after closing the app. Sounds: one stream, played on time."""
import json,pathlib,sys,tempfile,time,unittest
from unittest.mock import patch
from deck_library import i18n,ui_bridge,ui_jobs,ui_sound
from deck_library.models import Store

class JobTests(unittest.TestCase):
    def setUp(self):
        before=i18n.language();i18n.set_language('es');self.addCleanup(i18n.set_language,before)
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.store=Store(pathlib.Path(self.temp.name)/'state')
        starter=patch.object(ui_bridge.BridgeState,'_autostart_deckstop_receiver');starter.start();self.addCleanup(starter.stop)
    def state(self):return ui_bridge.BridgeState(self.store,pathlib.Path(__file__).resolve().parent.parent)
    def finish(self,state,job):
        for _ in range(200):
            if state.job_list()[0]['status']!='running':return state.job_detail(job['repository'])
            time.sleep(.02)
        self.fail('the job never ended')

    def test_percentages_are_read_from_our_steps_and_from_build_tools(self):
        for text,value in (('Descargando a.zip: 12 de 48 MB',25),('[30/120] Building',25),('Preparando el juego: 45 %',45),('Extrayendo',None),('Descargando v1.2.3',None),('1/2',None)):self.assertEqual(ui_jobs.percent_of(text),value,text)
    def test_the_log_keeps_each_step_once_and_the_ending_is_kept_until_seen(self):
        state=self.state()
        def work(progress,cancel):
            for done in range(0,41,10):progress(f'Descargando a.zip: {done} de 40 MB')
            progress('Extrayendo');return {'status':'done','message':'Listo para jugar.','game_id':''}
        job=self.finish(state,state._port_job({'repository':'Someone/Port','name':'Juego'},work,'Descargando la última versión…','update'))
        self.assertEqual([text for _,text in job['log']],['Descargando la última versión…','Descargando a.zip: 40 de 40 MB','Extrayendo','Listo para jugar.'])
        self.assertEqual((job['kind'],job['seen'],job['percent']),('update',False,None));self.assertNotIn('log',state.job_list()[0])
        again=self.state();self.assertEqual(again.job_list()[0]['message'],'Listo para jugar.');again.job_seen('someone/port');self.assertEqual(self.state().job_list(),[])
    def test_a_task_cut_short_by_closing_the_app_says_so(self):
        self.store.root.mkdir(parents=True);self.store.root.joinpath('ui-jobs.json').write_text(json.dumps([{'repository':'a/b','name':'Juego','status':'running','message':'Extrayendo','started_at':100,'updated_at':160,'log':[]},'basura']))
        job=self.state().job_list()[0];self.assertEqual((job['status'],job['message'],job['elapsed']),('error',ui_jobs.INTERRUPTED,60))
        self.store.root.joinpath('ui-jobs.json').write_text('{');self.assertEqual(self.state().job_list(),[])

class SoundTests(unittest.TestCase):
    def test_every_sound_is_audible_and_never_clips(self):
        for name in ui_sound.SOUNDS:
            peak=max(map(abs,ui_sound.render(name)));self.assertGreater(peak,.2,name);self.assertLess(peak,.8,name)
    def test_a_sound_reaches_the_player_and_a_missing_player_says_so(self):
        self.assertFalse(ui_sound.Player([]).play('navTick'))
        with self.assertRaises(ValueError):ui_sound.Player([]).play('nada')
        with tempfile.TemporaryDirectory() as folder,patch.object(ui_sound,'IDLE',.15):
            out=pathlib.Path(folder)/'pcm';player=ui_sound.Player([sys.executable,'-c','import sys;open(sys.argv[1],"wb").write(sys.stdin.buffer.read())',str(out)])
            self.assertTrue(player.play('confirmChime',.5))
            for _ in range(200):
                if player.thread is None and out.exists() and out.stat().st_size:break
                time.sleep(.02)
            self.assertTrue(any(out.read_bytes()))
    def test_the_interface_only_asks_for_sounds_that_exist(self):
        import re
        source=(pathlib.Path(__file__).resolve().parent.parent/'deck-ui/src/audio.ts').read_text(encoding='utf-8')
        self.assertEqual(set(re.findall(r"this\.play\('(\w+)'",source)),set(ui_sound.SOUNDS))

if __name__=='__main__':unittest.main()
