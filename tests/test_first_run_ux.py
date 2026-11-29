"""Own shortcuts (desktop, task bar), port variant ordering, port naming and launcher-prepared ports."""
import pathlib,tempfile,unittest
from unittest.mock import patch
from deck_library import app_shortcuts,repo_info,ports
from deck_library.models import Store,Entry

APPLETS="""[Containments][2][Applets][5]
immutability=1
plugin=org.kde.plasma.icontasks

[Containments][2][Applets][5][Configuration][General]
launchers=applications:steam.desktop

[Containments][2][Applets][6]
plugin=org.kde.plasma.kickoff
"""


class AppShortcutsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.home=pathlib.Path(self.temp.name)
        (self.home/'.config').mkdir();(self.home/'.config/plasma-org.kde.plasma.desktop-appletsrc').write_text(APPLETS)
        # Plasma is not reachable: the file is edited, as in Gaming Mode.
        self.no_plasma=patch.object(app_shortcuts,'_plasma_script',return_value=None);self.no_plasma.start()
    def tearDown(self):self.no_plasma.stop();self.temp.cleanup()

    def test_pin_adds_and_removes_only_our_launcher(self):
        self.assertFalse(app_shortcuts.is_pinned(self.home));self.assertTrue(app_shortcuts.can_pin(self.home))
        app_shortcuts.set_pinned(True,self.home/'app',self.home);app_shortcuts.set_pinned(True,self.home/'app',self.home)
        text=(self.home/'.config/plasma-org.kde.plasma.desktop-appletsrc').read_text()
        self.assertIn('launchers=applications:steam.desktop,applications:deck-library.desktop\n',text);self.assertEqual(text.count('deck-library.desktop'),1)
        self.assertTrue(app_shortcuts.menu_path(self.home).is_file(),'the pin needs the menu entry')
        app_shortcuts.set_pinned(False,self.home/'app',self.home)
        text=(self.home/'.config/plasma-org.kde.plasma.desktop-appletsrc').read_text()
        self.assertIn('launchers=applications:steam.desktop\n',text);self.assertFalse(app_shortcuts.is_pinned(self.home))

    def test_pin_without_task_manager_is_reported(self):
        (self.home/'.config/plasma-org.kde.plasma.desktop-appletsrc').write_text('[Containments][1]\nplugin=org.kde.desktopcontainment\n')
        self.assertFalse(app_shortcuts.can_pin(self.home))
        with self.assertRaises(ValueError):app_shortcuts.set_pinned(True,self.home/'app',self.home)

    def test_live_plasma_is_preferred_over_the_file(self):
        calls=[]
        def script(source,runner=None):calls.append(source);return '1'
        with patch.object(app_shortcuts,'_plasma_script',side_effect=script):
            self.assertTrue(app_shortcuts.is_pinned(self.home));app_shortcuts.set_pinned(False,self.home/'app',self.home)
        self.assertIn('"remove"',calls[-1]);self.assertNotIn('deck-library',(self.home/'.config/plasma-org.kde.plasma.desktop-appletsrc').read_text())

    def test_desktop_icon_is_created_and_only_ours_removed(self):
        self.assertFalse(app_shortcuts.has_desktop(self.home))
        path=app_shortcuts.set_desktop(True,self.home/'app',self.home)
        self.assertTrue(app_shortcuts.has_desktop(self.home));self.assertIn('launch.sh',path.read_text());self.assertTrue(path.stat().st_mode&0o100)
        app_shortcuts.set_desktop(False,self.home/'app',self.home);self.assertFalse(path.exists())
        path.write_text('[Desktop Entry]\nName=Otra cosa\n');app_shortcuts.set_desktop(False,self.home/'app',self.home);self.assertTrue(path.exists())


class VariantOrderTests(unittest.TestCase):
    def test_most_stars_first_and_renamed_repositories_once(self):
        items=[{'repository':'a/old'},{'repository':'b/new'},{'repository':'c/few'},{'repository':'web/x'}]
        info={'a/old':{'name':'B/New','stars':10,'updated':'2026-01-01'},'b/new':{'name':'b/new','stars':10,'updated':'2026-01-01'},'c/few':{'name':'c/few','stars':3,'updated':'2026-11-01'}}
        ordered=repo_info.order(repo_info.distinct(items,info),info)
        self.assertEqual([i['repository'] for i in ordered],['b/new','c/few','web/x'])

    def test_cache_is_used_for_a_day_and_kept_when_github_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            store=Store(folder);calls=[]
            def fetch(url):calls.append(url);return {'full_name':'a/b','stargazers_count':5,'created_at':'2024-02-03T00:00:00Z','pushed_at':'2026-11-20T10:00:00Z'}
            self.assertEqual(repo_info.get(store,['a/b','web/longshot'],fetch,lambda:1000)['a/b'],{'name':'a/b','stars':5,'created':'2024-02-03','updated':'2026-11-20','archived':False})
            repo_info.get(store,['a/b'],fetch,lambda:2000);self.assertEqual(len(calls),1)
            def broken(url):raise OSError('offline')
            self.assertEqual(repo_info.get(store,['a/b'],broken,lambda:1000+repo_info.TTL+1)['a/b']['stars'],5)


class PortNameTests(unittest.TestCase):
    def test_codename_ports_take_the_game_name_and_variants_keep_theirs(self):
        cases=[('Savage Wind Recomp','Revivedx/SavageWindRecomp','The Legend of Zelda: Breath of the Wild','The Legend of Zelda: Breath of the Wild'),
               ('SpaceCadetPinball','k4zmu2a/SpaceCadetPinball','','3D Pinball: Space Cadet'),
               ('ApeEscapeRecomp','mstan/ApeEscapeRecomp','Ape Escape','Ape Escape'),
               ('Spider-Man (PS1 recompilado)','alexbeavs-ps1-ports/spider-man-recomp','Spider-Man','Spider-Man (PS1 recompilado)'),
               ('Ocarina of Time — Cooperativo online','cranebeaker/ocarina-coop','The Legend of Zelda: Ocarina of Time','Ocarina of Time — Cooperativo online')]
        for name,repository,title,expected in cases:
            with self.subTest(name=name):self.assertEqual(ports.library_name({'repository':repository},name,title),expected)

    def test_existing_entry_is_renamed_unless_the_name_was_chosen_by_hand(self):
        with tempfile.TemporaryDirectory() as folder:
            store=Store(folder)
            store.save([Entry('Savage Wind Recomp',['/x/a.AppImage'],'port','Linux','/x/a.AppImage',id='a'*20),Entry('Mi Zelda',['/x/b.AppImage'],'port','Linux','/x/b.AppImage',id='b'*20)])
            fresh=[Entry('The Legend of Zelda: Breath of the Wild',['/x/a.AppImage'],'port','Linux','/x/a.AppImage',id='a'*20,metadata={'port_name':'Savage Wind Recomp'}),
                   Entry('Otro juego',['/x/b.AppImage'],'port','Linux','/x/b.AppImage',id='b'*20,metadata={'port_name':'Otro Recomp'})]
            names={e.id:e.name for e in store.merge(fresh,overwrite=False)}
            self.assertEqual(names['a'*20],'The Legend of Zelda: Breath of the Wild');self.assertEqual(names['b'*20],'Mi Zelda')

    def test_copies_of_deck_library_are_not_ports(self):
        from deck_library import discovery
        with tempfile.TemporaryDirectory() as folder:
            home=pathlib.Path(folder);copy=home/'ports/deck-library-codex';(copy/'deck_library').mkdir(parents=True);(copy/'app.py').write_text('');launch=copy/'launch.sh';launch.write_text('#!/bin/sh\n');launch.chmod(0o755)
            game=home/'ports/juego';game.mkdir();(game/'run.sh').write_text('#!/bin/sh\n');(game/'run.sh').chmod(0o755)
            with patch('pathlib.Path.home',return_value=home):found=discovery.scan(home=home,preferences={})
            names=[e.name for e in found if e.kind=='port']
            self.assertIn('Juego',names);self.assertFalse(any('Deck Library' in n or 'Codex' in n for n in names))


class LauncherPreparedPortTests(unittest.TestCase):
    def test_nfs_most_wanted_uses_its_own_launcher(self):
        from deck_library.port_recipes import preparation
        from deck_library.port_requirements import original_requirement
        item=ports.clean({'name':'Need for Speed: Most Wanted (Xbox 360 Recomp)','repository':'madelrandel-blip/NFSMW-Recompiled','list':'Xbox 360'},'Xbox 360','PortIntegration')
        self.assertEqual(preparation(item)[0],'launcher');self.assertIn('nfsmw.toml',item['preserve'])
        requirement=original_requirement(item);self.assertTrue(requirement['known']);self.assertIn('lanzador del port',requirement['details'])


if __name__=='__main__':unittest.main()


class UpdateCheckFailureTests(unittest.TestCase):
    def test_a_port_that_cannot_be_checked_is_reported_and_keeps_its_known_update(self):
        import json,urllib.error
        with tempfile.TemporaryDirectory() as folder:
            store=Store(folder);home=pathlib.Path(folder)
            records={'a/one':{'repository':'a/one','name':'Uno','tag':'v0.1.0','folder':'One'},'b/two':{'repository':'b/two','name':'Dos','tag':'v0.1.0','folder':'Two'}}
            def fetch(url):raise urllib.error.HTTPError(url,403,'rate limit exceeded',{},None)
            failures=[];previous=[{'repository':'a/one','name':'Uno','installed':'v0.1.0','latest':'v0.1.3'}]
            with patch.object(ports,'records',return_value=records):result=ports.installed_updates(store,fetch,failures,previous)
            self.assertEqual([r['repository'] for r in result],['a/one'])
            self.assertEqual(len(failures),2);self.assertTrue(failures[0].startswith('Uno: '))
