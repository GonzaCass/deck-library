import os,pathlib,tempfile,unittest
from deck_library import port_packages

class LooseSaveTests(unittest.TestCase):
    """Ports that write saves and settings beside their program keep them after an update."""
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=pathlib.Path(self.tmp.name)
        self.old=root/'old';self.new=root/'new'
        for folder in (self.old,self.new):folder.mkdir()
        self.put(self.old,'.deck-library-port.json',b'{}',1000)
    def put(self,root,name,data,when):
        path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data);os.utime(path,(when,when))
    def test_saves_states_and_settings_next_to_the_program_are_kept(self):
        for name in ('tmc_eu.sav','state_eu_auto_0.bin','tmc_eu.randomizer','config.json'):self.put(self.old,name,b'player',2000)
        self.put(self.old,'user/slot1.sav',b'player',2000)
        port_packages.preserve_saves(self.old,self.new)
        for name in ('tmc_eu.sav','state_eu_auto_0.bin','tmc_eu.randomizer','config.json','user/slot1.sav'):self.assertEqual((self.new/name).read_bytes(),b'player',name)
    def test_files_carried_over_once_survive_the_next_updates(self):
        import json
        for name in ('quick.dat','input.ini','state_auto_0.bin'):self.put(self.old,name,b'player',2000)
        kept=port_packages.preserve_saves(self.old,self.new);self.assertEqual(sorted(kept),['input.ini','quick.dat','state_auto_0.bin'])
        self.put(self.new,'.deck-library-port.json',json.dumps({'kept':kept}).encode(),9000)
        last=self.new.parent/'last';last.mkdir();self.put(last,'input.ini',b'default',9500);port_packages.preserve_saves(self.new,last)
        self.assertEqual([(last/n).read_bytes() for n in ('quick.dat','input.ini','state_auto_0.bin')],[b'player']*3)
    def test_the_old_program_and_its_logs_are_not_brought_back(self):
        self.put(self.old,'tmc_pc',b'\x7fELF'+b'0'*20,2000)
        for name in ('README.md','run.log','old.dll','build/x.sav','assets/map.sav'):self.put(self.old,name,b'old',2000)
        self.put(self.old,'notes.dat',b'package',500)
        port_packages.preserve_saves(self.old,self.new);self.assertEqual(list(self.new.iterdir()),[])
    def test_a_file_of_the_new_version_only_gives_way_to_what_the_player_changed(self):
        self.put(self.old,'input.ini',b'mine',2000);self.put(self.new,'input.ini',b'default',3000)
        self.put(self.old,'video.ini',b'old default',500);self.put(self.new,'video.ini',b'new default',3000)
        self.put(self.old,'data.dat',b'old',2000);self.put(self.new,'data.dat',b'new',3000)
        port_packages.preserve_saves(self.old,self.new)
        self.assertEqual([(self.new/n).read_bytes() for n in ('input.ini','video.ini','data.dat')],[b'mine',b'new default',b'new'])

if __name__=='__main__':unittest.main()
