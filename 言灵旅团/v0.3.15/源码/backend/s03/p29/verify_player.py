"""Reproduce original failures and rerun the exact upstream suites against this module."""
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / "evidence"
ARCHIVE = EVIDENCE / "P32_QA_Automation_V0.1.zip"
ARCHIVE_DIGEST = "3af676707abf50630a436b0bd66dc7e3a6332640f77fe668d8a83ae43d5cb312"
ORIGINAL_DIGEST = "b381d15bc21f069e9b6e8f6d4910656705789f76f7c64780a694df68867a7bc9"


def run_suite(name, folder, test_dir, expected_exit):
    command = [sys.executable, "-B", "-X", "utf8", "-m", "unittest", "discover",
               "-s", test_dir, "-p", "test_*.py", "-v"]
    result = subprocess.run(command, cwd=folder, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, check=False)
    with (EVIDENCE / (name + ".log")).open("wb") as log:
        log.write(("Python " + sys.version + "\n" + subprocess.list2cmdline(command) + "\n").encode())
        log.write(result.stdout)
        log.write(f"\nexit={result.returncode}\n".encode())
    print(name, "exit", result.returncode, "expected", expected_exit)
    return result.returncode == expected_exit


def main():
    if sha256(ARCHIVE.read_bytes()).hexdigest() != ARCHIVE_DIGEST:
        raise RuntimeError("P32 fixture archive SHA-256 mismatch")
    results = []
    with TemporaryDirectory(dir=ROOT) as work:
        with ZipFile(ARCHIVE) as archive:
            archive.extractall(work)
        source = Path(work) / "P32_QA_Automation_V0.1"
        fixture = source / "target_fixture"
        module = fixture / "runtime" / "animation" / "battle_animation_player.py"
        if sha256(module.read_bytes()).hexdigest() != ORIGINAL_DIGEST:
            raise RuntimeError("Original player SHA-256 mismatch")
        for version in ["before", "after"]:
            if version == "after":
                copyfile(ROOT / "battle_animation_player.py", module)
            results.append(run_suite(version + "-P29", fixture, "tests", 0))
            results.append(run_suite(version + "-P32", source, "tests/automated",
                                     1 if version == "before" else 0))
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
