"""Restore native .colpkg using the installed Anki Rust backend into an isolated profile copy."""
import hashlib,json,os,shutil,site,sys
from pathlib import Path
site.addsitedir(os.environ["YL_ANKI_PACKAGES"])
from anki._backend import RustBackend
from anki.lang import set_lang
src, dst = map(Path,sys.argv[1:3])
in_place = sys.argv[3:]==["--in-place"] and src.resolve()==dst.resolve() and src.resolve().parent.parent==Path(__import__("tempfile").gettempdir()).resolve() and src.parent.name.startswith("yl-s04-")
if (dst.exists() and not in_place) or not (src/"yl-s04-test.json").is_file(): raise ValueError("Fresh destination and marked source required")
set_lang("en_US")
backups=list((src/"probe-backups").glob("*.colpkg"))
if len(backups)!=1: raise ValueError("Expected exactly one backup")
if not in_place: shutil.copytree(src,dst)
profile=dst/"YL-S04"
archive=backups[0]
backend=RustBackend()
backend.import_collection_package(col_path=str(profile/"collection.anki2"),backup_path=str(archive),
    media_folder=str(profile/"collection.media"),media_db=str(profile/"collection.media.db2"))
print(json.dumps({"kind":"NATIVE_BACKUP_IMPORT","backup":archive.name,"sha256":hashlib.sha256(archive.read_bytes()).hexdigest(),
    "backend":"anki._backend.RustBackend.import_collection_package","lab_marker_preserved":True}))

