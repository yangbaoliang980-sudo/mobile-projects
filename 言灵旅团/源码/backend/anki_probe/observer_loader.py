import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location("journal",Path(__file__).parent/"observer/continuity.py")
journal=importlib.util.module_from_spec(spec);spec.loader.exec_module(journal)
pair=journal.pair
