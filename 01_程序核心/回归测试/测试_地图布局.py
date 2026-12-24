
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import tempfile, unittest
from pathlib import Path
import 地图与寻路.地图库 as map_lib
from 地图与寻路.地图数据 import MapData

class Layout(unittest.TestCase):
    def test_versions(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            name="101030112.json"
            old=root/name
            old.write_bytes((Path("地图数据")/name).read_bytes())
            alt=Path(map_lib.lib_dir(td))/name
            alt.write_text("{}")
            self.assertEqual(map_lib.migrate_root(td,{}),1)
            self.assertEqual(map_lib.migrate_root(td,{}),0)
            self.assertEqual(str(MapData(root/map_lib.resolve_map(td,name)).id),"101030112")
            self.assertEqual(root/map_lib.use_from_lib(td,name,lambda _:False),root/"地图数据"/name)
            self.assertEqual(root/map_lib.use_from_lib(td,name,lambda _:True),alt)
            old.write_text("{}")
            self.assertEqual(map_lib.migrate_root(td,{}),0)
            self.assertEqual(old.read_text(),"{}")
            self.assertEqual(alt.read_text(),"{}")
