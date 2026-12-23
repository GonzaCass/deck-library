import pathlib,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).parents[1]))
from deck_library import cover_thumbs
try:
    import gi;gi.require_version('GdkPixbuf','2.0')
    from gi.repository import GdkPixbuf
except (ImportError,ValueError):GdkPixbuf=None

@unittest.skipIf(GdkPixbuf is None,'needs GdkPixbuf')
class CoverThumbs(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.temp.name);self.folder=self.root/'small'
    def tearDown(self):self.temp.cleanup()
    def cover(self,name,width,height,alpha=False):
        path=self.root/name;image=GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB,alpha,8,width,height);image.fill(0x336699ff if not alpha else 0x33669900)
        image.savev(str(path),'png',[],[]);return path
    def size(self,path):return GdkPixbuf.Pixbuf.get_file_info(str(path))[1:]
    def test_large_cover_is_reduced_once_and_keeps_its_shape(self):
        path=self.cover('a.png',600,900);first=cover_thumbs.small(path,self.folder)
        self.assertEqual(self.size(first),(360,540));stamp=first.stat().st_mtime_ns
        self.assertEqual(cover_thumbs.small(path,self.folder),first);self.assertEqual(first.stat().st_mtime_ns,stamp)
        self.assertEqual(len(list(self.folder.iterdir())),1)
    def test_replaced_cover_gets_a_new_copy(self):
        path=self.cover('a.png',600,900);first=cover_thumbs.small(path,self.folder);self.cover('a.png',800,800)
        second=cover_thumbs.small(path,self.folder);self.assertNotEqual(first,second);self.assertEqual(self.size(second),(360,360))
    def test_small_damaged_and_transparent_covers(self):
        tiny=self.cover('t.png',200,300);self.assertEqual(cover_thumbs.small(tiny,self.folder),tiny)
        bad=self.root/'b.png';bad.write_bytes(b'nothing');self.assertEqual(cover_thumbs.small(bad,self.folder),bad)
        gone=self.root/'gone.png';self.assertEqual(cover_thumbs.small(gone,self.folder),gone)
        clear=cover_thumbs.small(self.cover('c.png',600,900,True),self.folder);self.assertEqual(clear.suffix,'.png')

if __name__=='__main__':unittest.main()
