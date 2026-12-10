"""KAS paths. One corpus per CORPUS_ROOT; override with env KAS_CORPUS (e.g. a DCS4 work folder) or KAS_DB."""
import os
from pathlib import Path

CORPUS_ROOT = Path(os.environ.get("KAS_CORPUS", r"C:\KAS-Corpus\ROI-Investimentos\Smart-Leiloes"))
DB_PATH = Path(os.environ.get("KAS_DB", CORPUS_ROOT / "kas.db"))
RAW = CORPUS_ROOT / "raw"      # staging per source (was GTM D:\Projects\data\<source>)
MEDIA = CORPUS_ROOT / "media"  # audio, keyframes, transcripts, videos (was GTM D:\Projects\data\youtube)
REPO = CORPUS_ROOT / "repo"    # content-addressed copies (was GTM C:\InfonovaRepo)

SECRETS = Path(os.environ.get("KAS_SECRETS") or (r"D:\Projects\data\secrets" if __import__("socket").gethostname().upper() == "DCS4" else r"C:\Projects\data\secrets"))  # per host, outside repo and corpus

CONFIG = {"db_path": str(DB_PATH)}  # GTM db.py read this from config.json
