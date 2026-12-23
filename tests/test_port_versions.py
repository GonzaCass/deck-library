"""Earlier versions of a port: the last one that worked stays, the rest go, and no save is ever lost with them."""
import json,os,pathlib,tempfile,unittest
from unittest.mock import patch
from deck_library import port_versions,ports
from deck_library.models import Entry,Store

REPO='someone/kit'
class VersionTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=pathlib.Path(temp.name)/'ports';self.old=self.root/'.deck-library-replaced';self.store=Store(pathlib.Path(temp.name)/'state');self.store.root.mkdir()
        starter=patch('deck_library.port_removal.in_use',return_value=False);self.in_use=starter.start();self.addCleanup(starter.stop)
        self.current=self.version(self.root/'Kit',True);self.save(self.current,'saves/card1.mcd','nuevo',300)
        self.ports({REPO:self.record(True)})
    def record(self,configured,repo=REPO,setup='kit'):return {'repository':repo,'name':'Kit','folder':'Kit','install_path':str(self.root/'Kit'),'tag':'v','executable':'Kit','setup':setup,'configured':configured}
    def ports(self,value):(self.store.root/'ports.json').write_text(json.dumps(value))
    def version(self,folder,configured,repo=REPO):
        folder.mkdir(parents=True);(folder/'Kit').write_bytes(b'\x7fELF');(folder/'.deck-library-port.json').write_text(json.dumps(self.record(configured,repo)));return folder
    def save(self,folder,name,text,when):
        path=folder/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text);os.utime(path,(when,when))
    def earlier(self,day,configured=True,repo=REPO,suffix=''):return self.version(self.old/f'Kit-202601{day:02}T000000{suffix}',configured,repo)
    def left(self):return sorted(p.name[10:12] for p in self.old.iterdir())

    def test_only_the_last_version_that_worked_stays(self):
        for day,ready in ((1,True),(2,True),(3,True),(4,False)):self.save(self.earlier(day,ready),'saves/card1.mcd','antes',100+day)
        self.assertEqual(port_versions.tidy(self.store),3);self.assertEqual(self.left(),['03']);self.assertEqual((self.current/'saves/card1.mcd').read_text(),'nuevo')
        self.assertEqual(port_versions.tidy(self.store),0)
    def test_a_version_with_a_save_found_nowhere_else_stays(self):
        self.save(self.earlier(1),'saves/slot9.bin','unica',100);self.save(self.earlier(2),'build/game.sav','unica',100);self.save(self.earlier(3),'saves/card1.mcd','continuada',900);self.earlier(4);self.earlier(5)
        self.assertEqual(port_versions.tidy(self.store),1);self.assertEqual(self.left(),['01','02','03','05'])
    def test_the_same_save_in_the_version_that_stays_is_enough(self):
        self.save(self.earlier(1),'game.srm','igual',900);self.save(self.earlier(2),'game.srm','igual',100);self.assertEqual(port_versions.tidy(self.store),1);self.assertEqual(self.left(),['02'])
    def test_the_only_copy_of_the_players_game_stays(self):
        self.save(self.earlier(1),'game/Juego.iso','original',100);self.save(self.earlier(2),'Rom.z64','rom',100);self.save(self.current,'Rom.z64','rom',100);self.save(self.earlier(3),'Otro.z64','uno',100);self.save(self.current,'Otro.z64','distinto',900);self.earlier(4)
        self.assertEqual(port_versions.tidy(self.store),1);self.assertEqual(self.left(),['01','03','04'])
    def test_nothing_goes_while_the_installed_version_is_not_ready(self):
        for day in (1,2):self.earlier(day)
        self.ports({REPO:self.record(False)});self.assertEqual(port_versions.tidy(self.store),0)
        self.ports({REPO:self.record(True)});(self.current/'Kit').unlink();self.assertEqual(port_versions.tidy(self.store),0);self.assertEqual(self.left(),['01','02'])
    def test_what_is_in_use_or_belongs_to_something_else_is_not_touched(self):
        for day in (1,2):self.earlier(day,repo='other/port')
        self.version(self.old/'Kit-20260101T000000123456',True);self.version(self.old/'Kit-Deluxe-20260101T000000',True);self.earlier(3);self.earlier(4);self.earlier(5)
        self.in_use.return_value=True;self.assertEqual(port_versions.tidy(self.store),0);self.in_use.return_value=False
        self.store.save([Entry('Kit viejo',[str(self.old/'Kit-20260103T000000/Kit')],source=str(self.old/'Kit-20260103T000000/Kit'))])
        self.assertEqual(port_versions.tidy(self.store),1);self.assertEqual(len(list(self.old.iterdir())),6);self.assertFalse((self.old/'Kit-20260104T000000').exists())
    def test_a_removal_cut_short_is_finished_the_next_time(self):
        (self.old/'Kit-20260101T000000-borrar').mkdir(parents=True);(self.old/'Kit-20260102T000000-incompleta/x').mkdir(parents=True);self.earlier(3)
        self.assertEqual(port_versions.tidy(self.store,'SOMEONE/kit'),2);self.assertEqual(self.left(),['03'])

if __name__=='__main__':unittest.main()
