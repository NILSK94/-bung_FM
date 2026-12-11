import os
import tempfile
import unittest
from datetime import date
from unittest.mock import patch

import ifcopenshell
import ifcopenshell.api
import campus


def example(ids, last="2026-01-31", skip=False):
    model = ifcopenshell.file(schema="IFC4")
    for asset in ids:
        outlet = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcOutlet")
        if skip:
            continue
        pset = ifcopenshell.api.run("pset.add_pset", model, product=outlet, name="Pset_Maintenance")
        ifcopenshell.api.run("pset.edit_pset", model, pset=pset, properties=dict(
            AssetID=asset, LastInspection=last, InspectionIntervalMonths=1,
            InspectionStatus="Passed", Manufacturer="Gira", Room="Übungsraum"))
    return model.to_string().encode()


class CampusTest(unittest.TestCase):
    def test_course(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, CAMPUS_DATA=folder):
            ids = campus.ASSET_IDS
            raw = example(ids)
            rows = campus.inspect_model(raw)
            for bad in [example(ids, skip=True), example([ids[0]]*2), example(ids, "31.01.2026")]:
                with self.assertRaises(ValueError):
                    campus.inspect_model(bad)
            campus.save_model(raw, rows)
            self.assertEqual(campus.lookup(ids[1])[1], raw)
            updated = example(ids, "2026-12-11")
            with self.assertRaises(ValueError):
                campus.inspect_model(example(["SD-001", "SD-003"]))
            self.assertEqual(campus.lookup(ids[0])[1], raw)
            campus.save_model(updated, campus.inspect_model(updated))
            self.assertEqual(campus.lookup(ids[1])[1], updated)
            self.assertEqual(rows[0]["due"], "2026-02-28")
            for day, expected in [(date(2026, 2, 27), "gültig"), (date(2026, 2, 28), "heute fällig"), (date(2026, 3, 1), "überfällig")]:
                self.assertIn(expected, campus.status(rows[0], day)[0])
            self.assertEqual(campus.qr_asset("https://kurs.example/?asset=SD-002"), ids[1])
            self.assertTrue(campus.labels("https://kurs.example").startswith(b"%PDF"))
