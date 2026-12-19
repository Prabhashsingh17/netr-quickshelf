"""Opt-in live Gemini test. One question, no fallback, no credentials printed."""
import argparse
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from dotenv import dotenv_values
from fastapi.testclient import TestClient

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, help="Read only Gemini settings from this local file")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    settings = args.env_file or root / ".env"
    if args.env_file and not settings.is_file():
        raise SystemExit("Specified settings file missing. No request sent.")
    config = dotenv_values(settings) if settings.is_file() else {}
    for name in ("GEMINI_API_KEY", "GEMINI_MODEL"):
        if not os.getenv(name, "").strip():
            os.environ[name] = (config.get(name) or "").strip()
    if os.environ["GEMINI_API_KEY"] in ("", "replace-with-your-gemini-api-key"):
        raise SystemExit("NOT RUN: GEMINI_API_KEY missing. No request sent.")
    os.environ["OPENAI_API_KEY"] = ""
    os.chdir(root)
    with TemporaryDirectory() as tmp:
        os.environ["SHELF_DB"] = str(Path(tmp) / "check.db")
        src = sqlite3.connect((root / "shelf.db").as_uri() + "?mode=ro", uri=True)
        db = sqlite3.connect(os.environ["SHELF_DB"])
        try:
            src.backup(db)
            from reviewer_checks import reference
            from app import app
            expected = reference(db, "protein bar", "week", "")
        finally:
            src.close()
            db.close()
        if expected["organic"] is None or not expected["measured"]:
            raise SystemExit("NOT RUN: snapshot lacks protein bar data.")
        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.post("/ask", json={"question":"How did we do on protein bar this week?"})
        if response.status_code != 200:
            detail = response.json().get("detail","") if response.status_code in (502,503,504) else ""
            raise SystemExit(f"FAIL: /ask HTTP {response.status_code} {detail}")
        result = response.json()
        if result.get("mode") != "Gemini AI":
            raise SystemExit("FAIL: response was not from the Gemini path.")
        if result.get("filters") != dict(metric="summary",keyword="protein bar",period="week",
                                          brand="Peakfuel",area="",store_id=""):
            raise SystemExit("FAIL: Gemini responded but interpreted the question incorrectly.")
        current = result["evidence"]["current"]
        for field, value in expected.items():
            if current.get(field) != value:
                raise SystemExit(f"FAIL: {field} disagrees with SQLite.")
        if f"{expected['organic']}%" not in result["answer"].splitlines()[1]:
            raise SystemExit("FAIL: answer does not show the current SQLite organic share.")
        print(f"PASS: Gemini AI | protein bar | week | organic {expected['organic']}% | SQLite evidence matched")

if __name__ == "__main__":
    main()
