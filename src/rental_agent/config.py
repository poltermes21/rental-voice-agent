"""Project paths and environment."""
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
LISTINGS_CSV = DATA_DIR / "listings_final.csv"
AGENCY_DOCS_DIR = DATA_DIR / "agency_docs"
EVAL_DIR = DATA_DIR / "eval"


def load_env() -> None:
    load_dotenv(ROOT / ".env")
