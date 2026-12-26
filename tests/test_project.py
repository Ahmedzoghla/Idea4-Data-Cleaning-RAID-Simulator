import importlib.util
import os
import tempfile
import unittest

import pandas as pd

APP_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app.py")
spec = importlib.util.spec_from_file_location("idea4_app", APP_PATH)
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


class Idea4Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.csv_path = os.path.join(self.temp.name, "messy.csv")
        pd.DataFrame({
            "Name": [" Alice ", "Bob", "Bob", "   ", "Cara"],
            "Value": [1, 2, 2, 4, None],
        }).to_csv(self.csv_path, index=False)

    def tearDown(self):
        self.temp.cleanup()

    def test_csv_cleaning(self):
        cleaned, _ = app.load_and_clean(self.csv_path)
        self.assertEqual(cleaned["Name"].tolist(), ["Alice", "Bob"])

    def test_txt_blank_and_duplicate_removal(self):
        path = os.path.join(self.temp.name, "messy.txt")
        with open(path, "w", encoding="utf-8") as file:
            file.write(" alpha \n\n beta\n alpha \n")
        cleaned, _ = app.load_and_clean(path)
        self.assertEqual(cleaned["Text"].tolist(), ["alpha", "beta"])

    def test_xor_parity(self):
        self.assertEqual(app.xor_parity([bytes([0b10110010]), bytes([0b11001010])]), bytes([0b01111000]))

    def test_raid_capacity(self):
        result, _, _ = app.calculate_usable_capacity(4, 200)
        self.assertEqual(result["Usable Capacity (GB)"].tolist(), [800, 600, 400])

    def test_raid_simulation_rows(self):
        result, _ = app.run_raid_simulation(self.csv_path)
        self.assertEqual(len(result), 3)
        self.assertEqual(result["TotalBlocks"].iloc[0], result["TotalBlocks"].iloc[1])

    def test_raid5_rebuild_all_disks(self):
        for disk in ["Disk 1", "Disk 2", "Disk 3", "Disk 4"]:
            result = app.simulate_raid5_failure_recovery(self.csv_path, disk)
            self.assertIn("Recovery status: SUCCESS", result)

    def test_storage_time_penalties(self):
        result, _ = app.estimate_storage_time(self.csv_path, 40, 5, 15000)
        base = result["Base Service Time (ms)"].iloc[0]
        self.assertAlmostEqual(result["Estimated Storage Time (ms)"].iloc[1], base * 4, places=5)
        self.assertAlmostEqual(result["Estimated Storage Time (ms)"].iloc[2], base * 6, places=5)


if __name__ == "__main__":
    unittest.main()
