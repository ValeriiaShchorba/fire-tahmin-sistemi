import io
import sqlite3
from contextlib import closing
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import simulasyon_api as app


class SimulationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.original_db = app.DB
        self.original_lot = app.active_lot
        app.DB = Path(self.tmp.name) / 'test.sqlite3'
        app.prepare_database()

    def tearDown(self):
        app.DB = self.original_db
        app.active_lot = self.original_lot
        self.tmp.cleanup()

    def test_predictions_memory_and_manual_not_recorded(self):
        for lot, profile in app.PROFILES.items():
            req = app.Prediction(temp=profile['temp'], pressure=profile['pressure'],
                moisture=profile['moisture'], lot_no=lot, machine='ALL')
            manual = app.manual(req)
            self.assertEqual(app.reports(lot=lot), [])
            live = app.live(req)
            self.assertEqual(manual['scrap_rate'], live['scrap_rate'])
            self.assertEqual(live['status'], 'OPTİMAL')
            high = req.model_copy(update={'temp': profile['temp'] + 11})
            self.assertGreater(app.manual(high)['scrap_rate'], live['scrap_rate'])
            self.assertEqual(len(app.reports(lot=lot)), 1)
        self.assertTrue(all(row['durum'] == '1 kayıt' for row in app.risk_table()))

    def test_example_losses_and_depot_record(self):
        before = app.analysis('LOT-A-901')
        self.assertGreater(before['depo_firesi_kg'], 0)
        self.assertGreater(before['proses_firesi_kg'], 0)
        app.warehouse(app.Depo(lot_no='LOT-A-901', fire_nedeni='TEST', miktar_kg=5))
        after = app.analysis('LOT-A-901')
        self.assertEqual(after['depo_firesi_kg'], before['depo_firesi_kg'] + 5)
        self.assertEqual(after['proses_firesi_kg'], before['proses_firesi_kg'])
        self.assertEqual(app.analysis('LOT-B-204')['girilen_depo_kg'], 0)
        self.assertAlmostEqual(sum(after['kayip_agirligi'].values()), 100, places=1)

    def test_filtered_csv_and_real_xlsx(self):
        for lot, profile in app.PROFILES.items():
            app.live(app.Prediction(temp=profile['temp'], pressure=profile['pressure'],
                moisture=profile['moisture'], lot_no=lot, machine='INJ-01 (150T)'))
        self.assertEqual(len(app.reports(lot='LOT-A-901', machine='INJ-01 (150T)')), 1)
        self.assertEqual(app.reports(lot='LOT-A-901', machine='INJ-02 (250T)'), [])
        csv = app.export_report(format='csv', lot='LOT-A-901').body.decode('utf-8-sig')
        self.assertIn('LOT-A-901', csv)
        self.assertNotIn('LOT-B-204', csv)
        response = app.export_report(format='xlsx', lot='LOT-A-901')
        self.assertEqual(response.media_type, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        with zipfile.ZipFile(io.BytesIO(response.body)) as archive:
            self.assertIsNone(archive.testzip())
            root = ET.fromstring(archive.read('xl/worksheets/sheet1.xml'))
        ns = {'x': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
        rows = root.findall('./x:sheetData/x:row', ns)
        self.assertEqual(len(rows), 2)
        xml = ET.tostring(rows[1], encoding='unicode')
        self.assertIn('LOT-A-901', xml)
        self.assertNotIn('LOT-B-204', xml)
        self.assertIsNotNone(rows[1].find("x:c[@r='D2']/x:v", ns))

    def test_old_model_records_are_preserved_but_filtered(self):
        with app.connection() as db:
            db.execute("INSERT INTO tahminler(timestamp,lot_no,machine,temp_c,press_bar,moist_pct,pred_scrap,status,kaynak) VALUES ('2026','LOT-A-901','ALL',182,4.8,1.35,99,'KRİTİK','simülasyon')")
        self.assertEqual(app.reports(), [])
        with closing(sqlite3.connect(app.DB)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM tahminler').fetchone()[0], 1)


if __name__ == '__main__':
    unittest.main()
