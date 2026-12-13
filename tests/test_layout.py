from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_required_directories_exist():
    for d in ["config", "data/raw", "data/processed", "data/external", "database", "analysts",
              "models/technical", "models/economic", "models/news", "models/geopolitical",
              "models/hybrid", "models/baseline", "evolution", "regimes", "backtesting",
              "paper_simulation", "dashboard", "experiments", "tests", "docs"]:
        assert (ROOT / d).is_dir(), d


def test_no_secrets_committed():
    assert not (ROOT / ".env").exists() or ".env" in (ROOT / ".gitignore").read_text()
