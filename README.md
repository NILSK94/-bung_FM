# Smart Campus Rostock

Eine deutschsprachige Streamlit-App für die FM-Übung mit zwei Revit-Steckdosen.

## Lokal starten

Im Projektordner unter Windows mit Python 3.12 ausführen.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m streamlit run streamlit_app.py
```

## Für den Kurs bereitstellen

Auf [Streamlit Community Cloud](https://share.streamlit.io/) das Repository und `streamlit_app.py` auswählen, Python 3.12 einstellen. Für den Kamerazugriff am Handy die öffentliche HTTPS-Adresse verwenden.

1. Alle verwenden SD-001 und SD-002. Unter `/?verwaltung=1` die öffentliche App-Adresse eintragen und die zwei gemeinsamen QR-Etiketten herunterladen.
2. Die Studierenden bauen in Revit einen Raum mit Tür und Fenster, laden eine Steckdosenfamilie und platzieren sie zweimal. Nach dem Export als IFC4 oder IFC4.3 ergänzen sie mit IfcOpenShell an beiden Exemplaren das PropertySet `Pset_Maintenance`. Die App erkennt `IfcOutlet` und `IfcBuildingElementProxy`. Pflichtfelder sind `AssetID` (vom QR-Etikett), `LastInspection` (JJJJ-MM-TT), `InspectionIntervalMonths` (positive Ganzzahl), `InspectionStatus` (Passed oder Failed), `Manufacturer` und `Room`.
3. Am PC **Modell hochladen** wählen, die bearbeitete IFC auswählen. Ein erneuter gültiger Upload ersetzt das Modell für beide IDs. Bei einem Validierungsfehler bleibt die letzte gültige Fassung abrufbar.
4. Am Handy **QR-Code scannen** wählen, den Kamerazugriff erlauben und den Code fotografieren. Alternativ das Etikett direkt mit der normalen Handykamera öffnen. Raum, Hersteller, Prüfdaten und 3D-Ansicht stammen aus dem hochgeladenen Modell. Am PC sind beide Anlagen nach dem Upload auch per Link erreichbar.

Die Anlagenpässe sind über ihre URL öffentlich abrufbar. Nur fiktive Kursdaten verwenden. Die App speichert die IFC-Dateien zusammen mit Zuordnungen und Prüfdaten in `kursdaten/campus.sqlite`. Für ein anderes Verzeichnis `CAMPUS_DATA` setzen. Cloud-Dateisysteme sind flüchtig. Für die optionale ZIP-Sicherung einen Kursschlüssel über CAMPUS_ADMIN_KEY setzen. Zur lokalen Wiederherstellung die App anhalten, die vorhandene Datenbank sichern und die entpackte Datenbank in den Datenordner legen.

## Prüfung

`python -m unittest test_campus` prüft die IFC-Validierung, Anlagenzuordnung, Aktualisierung und Terminberechnung. Vor dem Kurs ein echtes Revit-Modell mit zwei Steckdosen auf der bereitgestellten Instanz hochladen und beide gedruckten Codes mit einem zweiten Gerät testen.
