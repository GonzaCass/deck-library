"""Settings written for one game: the file and the option names are the ones each emulator reads, and undoing leaves things as they were."""
import pathlib,struct,tempfile,unittest
from unittest.mock import patch
from deck_library import presets,profile_capture
from deck_library.models import Entry,Store
from tests.test_iso9660 import build

class EmulatorFileTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.temp.name);self.store=Store(self.root/'library')
        for item in (patch('pathlib.Path.home',return_value=self.root),patch.object(presets,'emulator_busy',return_value=False)):item.start();self.addCleanup(item.stop)
        self.addCleanup(self.temp.cleanup)
    def file(self,name,content):
        path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(content if isinstance(content,bytes) else content.encode());return path
    def change(self,entry,changes):
        """Apply, check that every value reads back, then undo. Returns the sections the emulator receives."""
        target=presets.target_for(entry);before=target.read_bytes() if target.exists() else None
        presets.apply(entry,presets.manual_profile(entry,changes),self.store);written=target.read_text();now=presets.current_values(entry)
        for section,items in changes.items():
            for key,value in items.items():self.assertEqual(now[section][key],value,key)
        presets.restore(entry,self.store);self.assertEqual(target.read_bytes() if target.exists() else None,before)
        return target,{s:dict(v) for s,v in presets.ini_parser(written).items()}

    def test_dolphin_anisotropy_goes_where_dolphin_looks(self):
        self.file('.config/dolphin-emu/GFX.ini','[Enhancements]\nMaxAnisotropy = 2\n')
        entry=Entry('Game',['dolphin-emu'],platform='GameCube',game_id='GZLE01');self.assertEqual(presets.current_values(entry)['Video_Settings']['MaxAnisotropy'],2)
        _,ini=self.change(entry,{'Video_Settings':{'MaxAnisotropy':4,'InternalResolution':2}})
        self.assertEqual((ini['Video_Enhancements']['MaxAnisotropy'],ini['Video_Settings']['InternalResolution']),('4','2'))
    def test_azahar_vsync_keeps_both_names(self):
        self.file('.config/azahar-emu/qt-config.ini','[Renderer]\nuse_vsync=true\n')
        entry=Entry('Game',['azahar'],platform='Nintendo 3DS',game_id='0004000000033500');self.assertTrue(presets.current_values(entry)['Renderer']['use_vsync_new'])
        _,ini=self.change(entry,{'Renderer':{'use_vsync_new':False,'resolution_factor':3}})
        self.assertEqual((ini['Renderer']['use_vsync'],ini['Renderer']['use_vsync\\use_global'],ini['Renderer']['resolution_factor']),('false','false','3'))
    def test_duckstation_current_names(self):
        self.file('.local/share/duckstation/settings.ini','[GPU]\nDitheringMode = TrueColor\nPGXPCPU = Automatic\n[Display]\nScaling = BilinearSmooth\n')
        entry=Entry('Game',['duckstation'],platform='PlayStation',game_id='SLUS-00875');now=presets.current_values(entry)
        self.assertTrue(now['GPU']['TrueColor']);self.assertTrue(now['Display']['LinearFiltering']);self.assertNotIn('PGXPCPU',now['GPU'])
        _,ini=self.change(entry,{'GPU':{'TrueColor':False,'ScaledDithering':True,'DisableInterlacing':True,'ForceNTSCTimings':True,'PGXPCPU':True},'Display':{'IntegerScaling':True}})
        self.assertEqual([ini['GPU'][k] for k in ('DitheringMode','DeinterlacingMode','ForceVideoTiming','PGXPCPU')],['Scaled','Progressive','NTSC','Enabled']);self.assertEqual(ini['Display']['Scaling'],'BilinearInteger')
    def test_ps2_disc_names_its_own_file(self):
        program=b'\x7fELF'+struct.pack('<3I',5,9,0xF0000000);iso=self.file('juego.iso',build({'SYSTEM.CNF':b'BOOT2 = cdrom0:\\SLUS_212.85;1\r\nVER = 1.00\r\n','SLUS_212.85':program},ps3=False))
        crc=struct.unpack('<I',b'\x7fELF')[0]^5^9^0xF0000000;entry=Entry('Game',['pcsx2-qt'],platform='PlayStation 2',source=str(iso))
        target,ini=self.change(entry,{'EmuCore/GS':{'upscale_multiplier':3.0}});self.assertEqual((target.name,ini['EmuCore/GS']['upscale_multiplier']),(f'SLUS-21285_{crc:08X}.ini','3.0'))
        other=Entry('Game',['pcsx2-qt'],platform='PlayStation 2',source=str(self.file('roto.iso','nada')))
        with self.assertRaises(ValueError):presets.target_for(other)
    def test_psp_file_starts_from_the_general_settings(self):
        iso=self.file('juego.iso',build({'UMD_DATA.BIN':b'ULUS-10567|0000000000|0001|G','PSP_GAME/PARAM.SFO':b'x'},ps3=False))
        self.file('.config/ppsspp/PSP/SYSTEM/ppsspp.ini','\ufeff[Graphics]\nInternalResolution = 2\nTextureFiltering = 3\n[Sound]\nEnable = True\n')
        target,ini=self.change(Entry('Game',['ppsspp'],platform='PSP',source=str(iso)),{'Graphics':{'InternalResolution':4}})
        self.assertEqual(target.name,'ULUS10567_ppsspp.ini');self.assertEqual((ini['Graphics']['InternalResolution'],ini['Graphics']['TextureFiltering'],ini['Sound']['Enable']),('4','3','True'))
    def test_eden_file_overrides_the_general_settings(self):
        self.file('.config/eden/qt-config.ini','[Renderer]\nresolution_setup=3\n');entry=Entry('Game',['eden'],platform='Switch',game_id='0100F2C0115B6000')
        target,ini=self.change(entry,{'Renderer':{'resolution_setup':5}});self.assertEqual(target.parent.name,'custom');self.assertEqual((ini['Renderer']['resolution_setup'],ini['Renderer']['resolution_setup\\use_global']),('5','false'))

if __name__=='__main__':unittest.main()
