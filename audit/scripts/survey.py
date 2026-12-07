"""Run a fixture catalog through the real /v1/verify route (in-process) and print a table.

usage: python audit/scripts/survey.py genuine|variants [--save audit/out/<file>.json]
"""
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def run(catalog: dict) -> list[dict]:
    rows = []
    for name, entry in catalog.items():
        filename, mime, builder = entry[0], entry[1], entry[2]
        data = builder()
        r = client.post("/v1/verify", files={"file": (filename, io.BytesIO(data), mime)})
        if r.status_code != 200:
            rows.append({"name": name, "status": r.status_code, "risk": "HTTP-" + str(r.status_code), "conf": None,
                         "limitation": None, "signals": [r.text[:80]]})
            continue
        d = r.json()
        sig = [f"{f['severity'][0]}:{f['id'].split('_', 1)[-1][:34]}" for f in d["findings"]
               if f["severity"] in ("MEDIUM", "HIGH")]
        rows.append({"name": name, "status": 200, "risk": d["risk_level"], "conf": d["confidence"],
                     "limitation": d.get("analysis_limitation"), "signals": sig,
                     "expect": entry[3] if len(entry) > 3 else None})
    return rows


def show(rows: list[dict]) -> None:
    print(f"{'fixture':<34}{'risk':<13}{'conf':<7}{'limit':<8}signals")
    for r in rows:
        lim = "LIM" if r["limitation"] else "-"
        exp = f" [expect {r['expect']}]" if r.get("expect") else ""
        print(f"{r['name']:<34}{r['risk']:<13}{str(r['conf']):<7}{lim:<8}{', '.join(r['signals']) or '-'}{exp}")


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "genuine"
    from tests import fixture_catalog as fc
    catalog = fc.GENUINE if which == "genuine" else fc.VARIANTS
    rows = run(catalog)
    show(rows)
    if "--save" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--save") + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    bad = [r for r in rows if which == "genuine" and r["risk"] in ("MEDIUM", "HIGH")]
    print(f"\nTOTAL={len(rows)}  genuine MEDIUM/HIGH={len(bad)}")

