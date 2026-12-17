import json, tempfile, unittest
from pathlib import Path
from novel_cleaner.import_history import import_export

class HistoricalImporterTests(unittest.TestCase):
    def test_import_and_repeat_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"export"; (root/"files").mkdir(parents=True)
            (root/"files"/"Novel.txt").write_text("Sample chapter. "*50,encoding="utf-8")
            (root/"files"/"Novel (1).txt").write_text("Sample chapter. "*50,encoding="utf-8")
            (root/"result.json").write_text(json.dumps({"id":123,"name":"Test group","messages":[
                {"id":7,"type":"message","date":"2026-01-01T10:00:00","file":"files/Novel.txt"},
                {"id":8,"type":"message","date":"2026-01-02T10:00:00","file":"files/Novel (1).txt"}]}),encoding="utf-8")
            db=Path(tmp)/"db.sqlite3"; report=Path(tmp)/"report.csv"
            preview=import_export(root,db,report,dry_run=True)
            first=import_export(root,db,report); second=import_export(root,db,report)
            self.assertEqual(preview["duplicates"],1)
            self.assertEqual(first["inserted"],2)
            self.assertEqual(second["already_indexed"],2)
            self.assertTrue(report.exists())

    def test_path_traversal_is_not_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"export"; root.mkdir()
            (Path(tmp)/"outside.txt").write_text("outside",encoding="utf-8")
            (root/"result.json").write_text(json.dumps({"id":9,"messages":[
                {"id":1,"type":"message","file":"../outside.txt"}]}),encoding="utf-8")
            result=import_export(root,Path(tmp)/"db.sqlite3",Path(tmp)/"report.csv")
            self.assertEqual(result["supported"],1)
            self.assertEqual(result["missing"],1)
            self.assertEqual(result["inserted"],0)

if __name__=="__main__": unittest.main()
