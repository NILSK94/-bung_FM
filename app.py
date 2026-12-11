import hmac
import io
import json
import os
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import streamlit as st

import campus


st.set_page_config(page_title="Smart Campus Rostock", layout="centered", initial_sidebar_state="collapsed")
st.title("Smart Campus Rostock")


def home():
    st.query_params.clear()
    st.session_state.pop("view", None)
    st.rerun()


@st.cache_data(max_entries=12, show_spinner="3D-Modell wird geladen …")
def meshes(raw):
    from viewer import geometry
    return geometry(raw)


def passport(asset):
    record = campus.lookup(asset)
    if not record:
        st.warning("Diese AssetID ist noch nicht registriert.")
        return
    if not record[0]:
        st.info("Für diese Steckdose wurde noch kein Modell hochgeladen.")
        return
    row = json.loads(record[0])
    state, color = campus.status(row, datetime.now(ZoneInfo("Europe/Berlin")).date())
    st.subheader(f"Steckdose {asset}")
    announce = {"#16875c": st.success, "#b92c37": st.error}.get(color, st.warning)
    announce(state)
    def german_date(value):
        return datetime.fromisoformat(value).strftime("%d.%m.%Y")
    st.table({"Merkmal": ["Raum", "Hersteller", "Letzte Prüfung", "Ergebnis", "Prüfintervall", "Nächste Prüfung"],
              "Angabe": [row["Room"], row["Manufacturer"], german_date(row["LastInspection"]),
                         {"passed": "Bestanden", "failed": "Nicht bestanden"}.get(str(row["InspectionStatus"]).lower(), row["InspectionStatus"]),
                         f"{row['InspectionIntervalMonths']} Monate", german_date(row["due"])]})
    from viewer import figure
    items = meshes(record[1])
    if not any(g == row["guid"] for g, _, _ in items):
        st.warning("Für die gewählte Steckdose fehlt die darstellbare Geometrie.")
    if items:
        st.plotly_chart(figure(items, row["guid"], color), use_container_width=True, config={"displaylogo": False})


def upload():
    with st.form("upload"):
        file = st.file_uploader("IFC-Modell auswählen", type=["ifc"])
        key = st.text_input("Gruppenschlüssel", type="password")
        submit = st.form_submit_button("Modell übernehmen")
    if submit:
        if file is None:
            st.warning("Bitte eine IFC-Datei auswählen.")
            return
        try:
            raw = file.getvalue()
            rows = campus.inspect_model(raw)
            campus.save_model(raw, rows, key)
        except ValueError as exc:
            st.error(str(exc))
            return
        st.success("Modell übernommen. Beide Steckdosen sind per QR-Code abrufbar.")
        for row in rows:
            asset = row["AssetID"]
            st.markdown(f"[Steckdose {asset} öffnen](?asset={asset})")


def scan():
    import cv2
    import numpy as np
    photo = st.camera_input("QR-Code ins Bild halten und Foto aufnehmen")
    if photo:
        image = cv2.imdecode(np.frombuffer(photo.getvalue(), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        value = cv2.QRCodeDetector().detectAndDecode(image)[0] if image is not None else ""
        if not value:
            st.warning("Kein QR-Code erkannt. Bitte den Code vollständig und scharf aufnehmen.")
            return
        try:
            asset = campus.qr_asset(value)
        except ValueError as exc:
            st.warning(str(exc))
            return
        st.query_params["asset"] = asset
        st.rerun()


def admin():
    secret = os.getenv("CAMPUS_ADMIN_KEY", "")
    if not secret:
        try:
            secret = st.secrets.get("CAMPUS_ADMIN_KEY", "")
        except FileNotFoundError:
            pass
    entered = st.text_input("Kursschlüssel", type="password")
    if not secret or not hmac.compare_digest(entered.encode(), secret.encode()):
        return
    with st.form("register"):
        base = st.text_input("Öffentliche HTTPS-Adresse der App")
        count = st.number_input("Anzahl neuer Gruppen", 1, 40, 1)
        create = st.form_submit_button("QR-Etiketten erstellen")
    if create:
        parsed = urlsplit(base.strip())
        if parsed.scheme != "https" or not parsed.hostname or parsed.query or parsed.fragment:
            st.error("Bitte die vollständige HTTPS-Adresse ohne Abfrageparameter eingeben.")
        else:
            groups = campus.register(count)
            st.session_state["labels"] = campus.labels(groups, base.strip())
    if "labels" in st.session_state:
        st.download_button("Etiketten als PDF herunterladen", st.session_state["labels"], "QR-Etiketten.pdf")
    if st.button("Kurssicherung vorbereiten"):
        with tempfile.TemporaryDirectory() as folder, campus.database() as db:
            path = Path(folder) / "campus.sqlite"
            with sqlite3.connect(path) as dest:
                db.backup(dest)
            dest.close()
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.write(path, "campus.sqlite")
            st.download_button("Sicherung herunterladen", buf.getvalue(), "Kursdaten.zip")


asset = st.query_params.get("asset")
if "verwaltung" in st.query_params:
    admin()
elif asset:
    passport(asset)
    if st.button("Zur Startseite"):
        home()
elif view := st.session_state.get("view"):
    st.subheader(view)
    (upload if view == "Modell hochladen" else scan)()
    if st.button("Zurück"):
        home()
else:
    for label in ("Modell hochladen", "QR-Code scannen"):
        if st.button(label, use_container_width=True):
            st.session_state.view = label
            st.rerun()
