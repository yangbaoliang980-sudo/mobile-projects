"""Compare the P26 submission receipt with the files in its source archive."""
import hashlib
import json
import sys
import zipfile

with zipfile.ZipFile(sys.argv[1]) as archive:
    submission = json.loads(archive.read("docs/sample_submission.json"))
    failed = False
    for name in ["source", "interchange_source"]:
        entry = submission[name]
        actual = hashlib.sha256(archive.read(entry["path"])).hexdigest()
        matches = actual == entry["sha256"]
        failed |= not matches
        print("PASS" if matches else "FAIL", entry["path"])
        print("  expected", entry["sha256"])
        print("  actual  ", actual)
sys.exit(1 if failed else 0)
