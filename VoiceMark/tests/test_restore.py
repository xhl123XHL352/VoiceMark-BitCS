"""Exercise local recovery and reject modified inputs. No network and no experimental data."""
import io
import json
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from unittest.mock import patch
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.restore import safe_name,checksum,verify_source,verify_zip,unpack,choose,KITS,resource_manifest

class Restore(unittest.TestCase):
    def test_menu_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as temp,redirect_stdout(io.StringIO()):
            root=Path(temp).resolve()
            folder=root/"Offline"
            folder.mkdir()
            source={i:dict(name="Volume"+str(i)+".zip",extracted_bytes=1) for i in KITS["full"]}
            (root/"VoiceMark-base").mkdir()
            with patch("builtins.input",side_effect=["1",""]):
                result=choose(folder,source)
            self.assertEqual(result,("base",root/"VoiceMark-base-2"))
            self.assertFalse(result[1].exists())
            for item,kit in [("2","live"),("3","demo"),("4","full")]:
                target=root/"新 目录"
                with patch("builtins.input",side_effect=[item,'"'+str(target)+'"']):
                    self.assertEqual(choose(folder,source),(kit,target))
            with patch("builtins.input",side_effect=["0"]):
                self.assertIsNone(choose(folder,source))
            with patch("builtins.input",side_effect=["4","0"]):
                self.assertIsNone(choose(folder,source))
            with patch("builtins.input",side_effect=["9"]):
                with self.assertRaises(ValueError):choose(folder,source)

    def test_relative(self):
        for name in ("", ".", "folder/..", "../file", "hi/.gIt/thing", "C:/bad","/bad","x\\file","abc./file","D:b"):
            with self.assertRaises(ValueError,msg=name):safe_name(name)
        self.assertEqual(safe_name("VoiceMark/示例 目录/README.md").name,"README.md")

    def test_extract_and_source_check(self):
        with tempfile.TemporaryDirectory() as temp,redirect_stdout(io.StringIO()):
            folder=Path(temp).resolve()
            source=ROOT/"README.md"
            filename="README.md"
            info={"path":filename,"bytes":source.stat().st_size,"sha256":checksum(source)}
            arc=folder/"sample.zip"
            with zipfile.ZipFile(arc,"x") as z:
                z.write(source,"VoiceMark/"+filename)
                z.writestr("VoiceMark/locks/source.jsonl",json.dumps(info)+"\n")
            pack={"name":arc.name,"bytes":arc.stat().st_size,"sha256":checksum(arc),"files":2}
            dest=folder/"还原 执行"
            unpack(verify_zip(folder,pack),dest)
            meta={"source_lock_sha256":checksum(dest/"locks/source.jsonl"),"packs":[pack]}
            verify_source(dest,meta)
            self.assertEqual((dest/filename).read_bytes(),source.read_bytes())
            with self.assertRaises(FileExistsError):unpack(arc,dest)
            self.assertEqual((dest/filename).read_bytes(),source.read_bytes())
            (dest/filename).write_bytes(b"changed")
            with self.assertRaises(ValueError):verify_source(dest,meta)
            with arc.open("ab") as f:f.write(b"other bytes")
            with self.assertRaises(ValueError):verify_zip(folder,pack)

    def test_resource_content_checked_against_inventory(self):
        with tempfile.TemporaryDirectory() as temp,redirect_stdout(io.StringIO()):
            root=Path(temp).resolve()
            src=ROOT/"README.md"
            archive=root/"volume.zip"
            with zipfile.ZipFile(archive,"x") as z:
                z.write(src,"VoiceMark/docs/file.md")
            d=root/"one"
            (d/"locks").mkdir(parents=True)
            lock=d/"locks/02-core.jsonl"
            row={"path":"docs/file.md","bytes":src.stat().st_size,"sha256":checksum(src)}
            lock.write_text(json.dumps(row)+"\n",encoding="utf8")
            info=dict(group="02-core",manifest_sha256=checksum(lock),files=1,extracted_bytes=row["bytes"])
            unpack(archive,d,resource_manifest(d,info))
            self.assertEqual(checksum(src),checksum(d/"docs/file.md"))
            with self.assertRaisesRegex(ValueError,"内容校验"):
                unpack(archive,root/"two",{row["path"]:(row["bytes"],"0"*64)})
            with self.assertRaisesRegex(ValueError,"清单中缺少"):
                unpack(archive,root/"three",{})
            with self.assertRaisesRegex(ValueError,"部分文件"):
                extra=dict(resource_manifest(d,info))
                extra["missing.txt"]=(0,"")
                unpack(archive,root/"four",extra)
            with self.assertRaisesRegex(ValueError,"版本不同"):
                resource_manifest(d,dict(info,manifest_sha256=""))

    def test_unexpected_package_names(self):
        with tempfile.TemporaryDirectory() as temp,redirect_stdout(io.StringIO()):
            folder=Path(temp).resolve()
            for i,name in enumerate(("VoiceMark/../bad","different/path","VoiceMark/.git/config","/VoiceMark/test")):
                zpath=folder/(str(i)+".zip")
                with zipfile.ZipFile(zpath,"x") as z:z.writestr(name,b"")
                with self.assertRaises(ValueError):unpack(zpath,folder/"verify")
            self.assertFalse((folder/"bad").exists())

if __name__=="__main__":unittest.main(verbosity=2)
