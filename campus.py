import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager, closing
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from dateutil.relativedelta import relativedelta


FIELDS = ("AssetID", "LastInspection", "InspectionIntervalMonths", "InspectionStatus", "Manufacturer", "Room")


def parse_model(raw):
    import ifcopenshell
    try:
        return ifcopenshell.file.from_string(raw.decode("utf-8-sig"))
    except (RuntimeError, ValueError, UnicodeError) as exc:
        raise ValueError("Die Datei konnte nicht als IFC gelesen werden.") from exc


def inspect_model(raw):
    from ifcopenshell.util.element import get_pset
    model = parse_model(raw)
    if model.schema not in {"IFC4", "IFC4X3"}:
        raise ValueError("Bitte in Revit das Exportformat IFC4 oder IFC4.3 wählen.")
    outlets = model.by_type("IfcOutlet") + model.by_type("IfcBuildingElementProxy")
    rows = []
    for outlet in outlets:
        data = get_pset(outlet, "Pset_Maintenance", should_inherit=False) or {}
        if not str(data.get("AssetID") or "").strip():
            continue
        missing = [k for k in FIELDS if data.get(k) is None or not str(data[k]).strip()]
        if missing:
            raise ValueError(f"Steckdose #{outlet.id()} · Im Pset_Maintenance fehlen " + ", ".join(missing))
        row = {k: data[k] for k in FIELDS}
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(row["LastInspection"])):
                raise ValueError
            last = date.fromisoformat(row["LastInspection"])
            months = row["InspectionIntervalMonths"]
            if type(months) is not int or months < 1:
                raise ValueError
            row["due"] = (last + relativedelta(months=months)).isoformat()
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"{row['AssetID']} · Prüfdatum (JJJJ-MM-TT) und Intervall (positive Ganzzahl) prüfen.") from exc
        row["guid"] = outlet.GlobalId
        rows.append(row)
    if len(rows) != 2:
        raise ValueError(f"{len(rows)} Steckdosen mit AssetID gefunden. Bitte bei zwei Steckdosen "
                         "das Pset_Maintenance mit AssetID ergänzen und die bearbeitete IFC hochladen.")
    if len({r["AssetID"] for r in rows}) != 2:
        raise ValueError("Beide Steckdosen benötigen unterschiedliche AssetIDs.")
    return rows


def status(row, today):
    due = date.fromisoformat(row["due"])
    result = str(row["InspectionStatus"]).strip().casefold()
    if result in {"failed", "nicht bestanden"}:
        return "Prüfung nicht bestanden", "#b92c37"
    if result not in {"passed", "bestanden"}:
        return "Prüfergebnis prüfen", "#e7a516"
    if today > due:
        return "Prüfung überfällig", "#b92c37"
    if today == due:
        return "Prüfung heute fällig", "#e7a516"
    return "Prüfung gültig", "#16875c"


def qr_asset(value):
    value = value.strip()
    if re.fullmatch(r"SD-[0-9]{3,}", value):
        return value
    fields = parse_qs(urlsplit(value).query).get("asset", [])
    if len(fields) == 1 and re.fullmatch(r"SD-[0-9]{3,}", fields[0]):
        return fields[0]
    raise ValueError("Dieser QR-Code enthält keine gültige AssetID.")


@contextmanager
def database():
    folder = Path(os.environ.get("CAMPUS_DATA", "kursdaten"))
    folder.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(folder / "campus.sqlite", timeout=15)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS gruppen (nr INTEGER PRIMARY KEY, digest TEXT, modell BLOB)")
        db.execute("CREATE TABLE IF NOT EXISTS anlagen (id TEXT PRIMARY KEY, gruppe INTEGER, daten TEXT)")
        yield db


def register(count):
    groups = []
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        for _ in range(count):
            key = secrets.token_urlsafe(12)
            nr = db.execute("INSERT INTO gruppen(digest) VALUES (?)", (hashlib.sha256(key.encode()).hexdigest(),)).lastrowid
            ids = [f"SD-{nr*2-1:03d}", f"SD-{nr*2:03d}"]
            db.executemany("INSERT INTO anlagen(id,gruppe) VALUES (?,?)", [(i, nr) for i in ids])
            groups.append((nr, key, ids))
    return groups


def save_model(raw, rows, key):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        ids = tuple(r["AssetID"] for r in rows)
        groups = db.execute("SELECT gruppe FROM anlagen WHERE id IN (?,?)", ids).fetchall()
        if len(groups) != 2 or groups[0] != groups[1]:
            raise ValueError("Die beiden AssetIDs müssen als gemeinsames Kurspaar registriert sein.")
        nr = groups[0][0]
        digest, = db.execute("SELECT digest FROM gruppen WHERE nr=?", (nr,)).fetchone()
        if not hmac.compare_digest(digest, hashlib.sha256(key.strip().encode()).hexdigest()):
            raise ValueError("Der Gruppenschlüssel passt nicht zu diesen Steckdosen.")
        db.execute("UPDATE gruppen SET modell=? WHERE nr=?", (raw, nr))
        db.executemany("UPDATE anlagen SET daten=? WHERE id=?", [(json.dumps(r), r["AssetID"]) for r in rows])


def lookup(asset):
    with database() as db:
        return db.execute("SELECT daten,modell FROM anlagen JOIN gruppen ON gruppe=nr WHERE id=?", (asset,)).fetchone()


def labels(groups, url):
    import cv2
    from PIL import Image, ImageDraw, ImageFont

    pages = []
    for nr, key, ids in groups:
        page = Image.new("RGB", (827, 1169), "white")
        pen = ImageDraw.Draw(page)
        font = ImageFont.load_default(size=20)
        pen.text((60, 75), f"Smart Campus Rostock | Gruppe {nr}", fill="black", font=font)
        pen.text((60, 125), f"Gruppenschlüssel für den Upload: {key}", fill="black", font=font)
        for i, asset in enumerate(ids):
            matrix = cv2.QRCodeEncoder_create().encode(f"{url.rstrip('/')}/?asset={asset}")
            side = matrix.shape[0] * max(1, 260 // matrix.shape[0])
            pic = Image.fromarray(matrix).resize((side, side), Image.Resampling.NEAREST)
            x = 90 + 390*i
            page.paste(pic, (x, 240))
            pen.text((x, 525), asset, fill="black", font=font)
        pages.append(page)
    buf = io.BytesIO()
    pages[0].save(buf, "PDF", save_all=True, append_images=pages[1:], resolution=100)
    return buf.getvalue()
