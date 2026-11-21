import hashlib,json,pathlib,struct,tempfile,unittest
from unittest.mock import patch
from deck_library import ports,original_data,nup,presets
from deck_library.models import Entry
from deck_library.models import Store

SUMS='{digest}  Longshot-v3.0.0-x86_64.AppImage\n0000000000000000000000000000000000000000000000000000000000000000  LongshotBuilder-v3.0.0-windows-x64.zip\n'
HOST='https://git.magicbean.dev/MagicBeanDev/Longshot/releases/download/'

def release(tag,prerelease=False,draft=False,appimage=True):
    name='Longshot-'+tag+'-x86_64.AppImage'
    assets=[{'name':'SHA256SUMS','browser_download_url':HOST+tag+'/SHA256SUMS','size':200}]
    if appimage:assets.insert(0,{'name':name,'size':77,'browser_download_url':HOST+tag+'/'+name})
    return {'tag_name':tag,'prerelease':prerelease,'draft':draft,'html_url':'https://git.magicbean.dev/MagicBeanDev/Longshot/releases/tag/'+tag,'assets':assets}

class LongshotTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.temp.name);self.store=Store(self.root/'store');self.install_root=self.root/'ports'

    def tearDown(self):self.temp.cleanup()

    def fake_fetch(self,releases,digest='a'*64):
        def fetch(url,limit=0,**k):
            if url.endswith('/releases?limit=20'):return json.dumps(releases).encode()
            if url.endswith('SHA256SUMS'):return SUMS.format(digest=digest).encode()
            raise AssertionError(url)
        return fetch

    def test_the_stable_release_is_chosen_over_nightlies_and_candidates(self):
        rows=[release('nightly-695-96caf2f2',True),release('v3.1.0-rc.1',True),release('v3.0.0'),release('v2.9.0')]
        with patch.object(ports,'fetch',self.fake_fetch(rows)):found=ports.resolve_web({'kind':'longshot'})
        self.assertEqual((found['tag'],found['name'],found['sha256']),('v3.0.0','Longshot-v3.0.0-x86_64.AppImage','a'*64))
        self.assertTrue(found['url'].startswith('https://git.magicbean.dev/'))

    def test_a_release_without_published_hash_or_appimage_is_refused(self):
        with patch.object(ports,'fetch',self.fake_fetch([release('v3.0.0')],digest='no-es-un-hash')),self.assertRaisesRegex(ValueError,'SHA-256'):ports.resolve_web({'kind':'longshot'})
        with patch.object(ports,'fetch',self.fake_fetch([release('v3.0.0',appimage=False)])),self.assertRaisesRegex(ValueError,'AppImage'):ports.resolve_web({'kind':'longshot'})
        with patch.object(ports,'fetch',self.fake_fetch([release('nightly-1-abc',True)])),self.assertRaisesRegex(ValueError,'estable'):ports.resolve_web({'kind':'longshot'})

    def test_the_download_host_is_allowed_and_a_wrong_hash_is_not_installed(self):
        self.assertIn('git.magicbean.dev',ports.WEB_HOSTS)
        item=next(b for b in ports.BUILTIN if b['repository']=='web/longshot')
        resolved={'tag':'v3.0.0','name':'Longshot-v3.0.0-x86_64.AppImage','url':HOST+'v3.0.0/x','sha256':'0'*64,'size':0,'page':'p'}
        def fake_download(url,target,limit=0,progress=None):pathlib.Path(target).write_bytes(b'ELF-no-coincide')
        with patch.object(ports,'download',fake_download),self.assertRaisesRegex(ValueError,'SHA-256'):
            ports.install(item,self.store,self.install_root,lambda _:None,web=lambda w:resolved)
        self.assertFalse((self.install_root/'Longshot').exists())

    def install(self):
        item=next(b for b in ports.BUILTIN if b['repository']=='web/longshot');payload=b'#!/bin/sh\n'
        resolved={'tag':'v3.0.0','name':'Longshot-v3.0.0-x86_64.AppImage','url':HOST+'v3.0.0/x','sha256':hashlib.sha256(payload).hexdigest(),'size':0,'page':'p'}
        def fake_download(url,target,limit=0,progress=None):pathlib.Path(target).write_bytes(payload)
        with patch.object(ports,'download',fake_download):return ports.install(item,self.store,self.install_root,lambda _:None,web=lambda w:resolved)

    def fake_nup(self,name='juego.nup'):
        path=self.root/name;path.write_bytes(nup.MAGIC+b'\0'*200);return path

    def test_install_registers_the_builder_as_a_native_port_that_needs_the_original(self):
        record=self.install();folder=self.install_root/'Longshot'
        self.assertEqual((record['setup'],record['web'],record['executable'],record['verified'],record['configured']),('longshot','longshot','Longshot-v3.0.0-x86_64.AppImage',True,False))
        self.assertEqual(record['original_data'],{'kind':'nup','destination':'game'});self.assertIn('game',ports.clean(next(b for b in ports.BUILTIN if b['repository']=='web/longshot'))['preserve'])
        lines=ports.requirements(record,[],self.root);self.assertTrue(any(ok is False and '.nup' in text for ok,text in lines),lines)

    def test_only_a_nup_or_extracted_folder_is_accepted_as_the_original(self):
        spec={'kind':'nup','destination':'game'};good=self.fake_nup()
        self.assertEqual(original_data.validate(good,spec),good)
        fake=self.root/'otro.nup';fake.write_bytes(b'no es un nup')
        with self.assertRaisesRegex(ValueError,'nup'):original_data.validate(fake,spec)
        with self.assertRaises(ValueError):original_data.validate(self.root/'no-existe.nup',spec)
        with self.assertRaises(ValueError):original_data.validate('',spec)

    def test_configure_builds_from_the_nup_reports_percent_and_registers_the_play_arguments(self):
        record=self.install();folder=self.install_root/'Longshot';source=self.fake_nup()
        ports.set_input('web/longshot','original_data',str(source),self.store)
        calls=[];shown=[]
        def run(command,cwd=None,progress=print,until=None,sandbox=True,**k):
            calls.append((command,sandbox));progress('@@progress 0.050');progress('@@progress 0.051');progress('@@progress 0.500');progress('otra línea')
            out=pathlib.Path(command[command.index('--out')+1]);out.mkdir();(out/'longshot_options.ini').write_text('quality_preset=0\n');return 0
        done=ports.configure('web/longshot',self.store,[],shown.append,home=self.root,run=run)
        command,sandbox=calls[0];game=str(folder/'game')
        self.assertFalse(sandbox);self.assertEqual(command[1:],['--cli','--game',str(source),'--out',game,'--jobs',command[command.index('--jobs')+1],'--no-prepare-shaders'])
        self.assertEqual([t for t in shown if 'Compilando' in t].__len__(),2,shown)
        self.assertEqual((done['configured'],done['args']),(True,['--play',game]))
        entry=ports.entry_for(folder,done);self.assertEqual(entry.command[-2:],['--play',game])

    def test_a_built_game_is_updated_in_place_without_asking_for_the_nup_again(self):
        record=self.install();folder=self.install_root/'Longshot';game=folder/'game';game.mkdir();(game/'longshot_options.ini').write_text('x=1\n')
        self.assertTrue(any(ok is True for ok,_ in ports.requirements(record,[],self.root)))
        calls=[]
        def run(command,**k):calls.append(command);return 0
        ports.configure('web/longshot',self.store,[],lambda _:None,home=self.root,run=run)
        self.assertEqual(calls[0][1:3],['--cli','--update']);self.assertEqual(calls[0][3],str(game));self.assertNotIn('--game',calls[0])

    def test_the_decks_gpu_hang_fix_is_written_once_and_never_overwrites_the_persons_own_switches(self):
        game=self.root/'g';game.mkdir()
        self.assertEqual(ports.ensure_longshot_env(game),'created');text=(game/'longshot_env.txt').read_text();self.assertIn('RX_VK_MESH_NOCULL=2c56dc1006942f74\n',text);self.assertEqual(len(text.splitlines()),7)
        (game/'longshot_env.txt').write_text('RX_VK_VRAM_MB=2000\n');self.assertEqual(ports.ensure_longshot_env(game),'fixed')
        self.assertEqual((game/'longshot_env.txt').read_text(),'RX_VK_VRAM_MB=2000\nRX_VK_MESH_NOCULL=2c56dc1006942f74\n')
        self.assertEqual(ports.ensure_longshot_env(game),'kept');self.assertEqual((game/'longshot_env.txt').read_text().count('NOCULL'),1)

    def test_a_fresh_build_leaves_the_env_file_with_the_fix(self):
        self.install();ports.set_input('web/longshot','original_data',str(self.fake_nup()),self.store)
        def run(command,**k):
            out=pathlib.Path(command[command.index('--out')+1]);out.mkdir();(out/'longshot_options.ini').write_text('a=1\n');return 0
        ports.configure('web/longshot',self.store,[],lambda _:None,home=self.root,run=run)
        self.assertIn('RX_VK_MESH_NOCULL=2c56dc1006942f74',(self.install_root/'Longshot/game/longshot_env.txt').read_text())

    def test_the_builder_failing_to_produce_a_game_is_an_error(self):
        self.install();ports.set_input('web/longshot','original_data',str(self.fake_nup()),self.store)
        with self.assertRaisesRegex(ValueError,'sin generar'):ports.configure('web/longshot',self.store,[],lambda _:None,home=self.root,run=lambda command,**k:0)

    def test_the_port_has_its_switch_2_label_and_requirement(self):
        from deck_library import port_patterns,port_requirements
        item=ports.clean(next(b for b in ports.BUILTIN if b['repository']=='web/longshot'))
        self.assertEqual(port_patterns.platform_info('Switch 2')['short'],'Switch 2')
        self.assertTrue(port_requirements.original_requirement(item)['known']);self.assertEqual(item['runtime_status'],'experimental')

class LongshotProfileTests(unittest.TestCase):
    ORIGINAL='quality_preset=6\nultrawide=1\noutput_res=1840x1152\nhandheld_profile=0\ndlss=3\nresolution=3\nsharpness=0\nframe_generation=1\nanisotropic_filtering=2\nshadow_resolution=0\nupscaling=0\nskip_opening=1\nvolume=77\n'
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.temp.name);self.store=Store(self.root/'store')
        self.game=self.root/'game';self.game.mkdir();self.ini=self.game/'longshot_options.ini';self.ini.write_text(self.ORIGINAL)
        self.entry=Entry('Ocarina of Time',['/x/Longshot.AppImage','--play',str(self.game)],'port','Linux','/x/Longshot.AppImage',id=ports.port_id('web/longshot'),metadata={'port_repository':'web/longshot','port_tag':'v3.0.0'})
        self.by_id={p['id']:p for p in presets.recommended(self.entry,self.store)}
    def tearDown(self):self.temp.cleanup()
    def values(self):return dict(line.split('=',1) for line in self.ini.read_text().splitlines())

    def test_both_profiles_are_offered_for_the_installed_port(self):
        names=[p['name'].rsplit(' — ',1)[-1] for p in presets.recommended(self.entry,self.store)]
        self.assertEqual(sorted(names),['Calidad','Rendimiento']);self.assertEqual(set(self.by_id),{'longshot-deck-calidad','longshot-deck-rendimiento'})
        self.assertEqual(presets.adapter_for(self.entry),'longshot');self.assertEqual(presets.public_game_id(self.entry),'0400486024DEC000')

    def test_the_verification_levels_are_stated_exactly_and_never_exceed_the_evidence(self):
        self.assertEqual(self.by_id['longshot-deck-calidad']['tested']['status'],'user-confirmed')
        self.assertEqual(self.by_id['longshot-deck-rendimiento']['tested']['status'],'boot-tested')
        for value in self.by_id.values():
            self.assertEqual(value['settings']['options']['frame_generation'],0);self.assertEqual(value['settings']['options']['dlss'],0)
            self.assertIn('aproximadas',value['notes'])

    def test_applying_a_profile_changes_only_its_keys_and_restore_returns_the_original_file(self):
        with patch('deck_library.presets.emulator_busy',return_value=False):
            result=presets.apply(self.entry,self.by_id['longshot-deck-rendimiento'],self.store)
            now=self.values()
            self.assertEqual((now['resolution'],now['upscaling'],now['sharpness'],now['anisotropic_filtering'],now['shadow_resolution'],now['handheld_profile'],now['frame_generation'],now['dlss'],now['output_res']),('4','2','30','0','1','1','0','0','1280x800'))
            self.assertEqual((now['skip_opening'],now['volume'],now['ultrawide']),('1','77','1'));self.assertEqual(result['changes'],10)
            presets.restore(self.entry,self.store);self.assertEqual(self.ini.read_text(),self.ORIGINAL)
            presets.apply(self.entry,self.by_id['longshot-deck-calidad'],self.store);self.assertEqual((self.values()['resolution'],self.values()['anisotropic_filtering']),('1','4'))

    def test_a_running_game_a_missing_build_or_an_unlisted_version_stops_the_profile(self):
        with patch('deck_library.presets.emulator_busy',return_value=True),self.assertRaisesRegex(RuntimeError,'cerrado'):presets.apply(self.entry,self.by_id['longshot-deck-calidad'],self.store)
        with patch('deck_library.presets.emulator_busy',return_value=False):
            self.entry.metadata['port_tag']='v9.9.9'
            with self.assertRaisesRegex(ValueError,'versión instalada'):presets.apply(self.entry,self.by_id['longshot-deck-calidad'],self.store)
        self.assertEqual(self.ini.read_text(),self.ORIGINAL)
        gone=Entry('x',['/x/a','--play',str(self.root/'no-existe')],'port','Linux','/x/a',metadata={'port_repository':'web/longshot','port_tag':'v3.0.0'})
        with self.assertRaisesRegex(ValueError,'compilar'):presets.target_for(gone)
        with self.assertRaisesRegex(ValueError,'carpeta del juego'):presets.target_for(Entry('x',['/x/a'],'port','Linux','/x/a',metadata={'port_repository':'web/longshot'}))

    def test_current_values_read_the_flat_options_file(self):
        values=presets.current_values(self.entry);self.assertEqual((values['options']['dlss'],values['options']['resolution']),(3,3));self.assertNotIn('output_res',values['options']);self.assertNotIn('volume',values['options'])

if __name__=='__main__':unittest.main()
