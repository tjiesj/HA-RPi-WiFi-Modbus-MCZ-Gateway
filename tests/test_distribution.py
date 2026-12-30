"""Lokale pakketcontroles. De officiële validators draaien afzonderlijk."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build_ha as ha


class Distribution(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        shutil.copytree(ha.ROOT / "custom_components", self.root / "custom_components")
        shutil.copy(ha.ROOT / "hacs.json", self.root)
        shutil.copy(ha.ROOT / "LICENSE", self.root)
        self.component = self.root / ha.PREFIX

    def test_hold_confirm(self):
        card = (ha.ROOT / "examples/kaart_ui.yaml").read_text(encoding="utf-8")
        services = (self.component / "services.yaml").read_text(encoding="utf-8")
        for action in ("bevestig_korf", "handmatige_start", "normale_stop"):
            self.assertIn(action + ":", services.splitlines())
            token = "perform_action: mcz_regelaar." + action
            self.assertEqual(card.count(token), 1)
            before, after = card.split(token)
            block = before.rsplit("type: button", 1)[1]
            for gesture in ("tap_action", "double_tap_action"):
                self.assertIn(gesture + ":\n        action: none", block)
            self.assertIn("hold_action:\n        action: perform-action", block)
            self.assertIn("confirmation:", after.split("  - type:", 1)[0])

    def test_canonical_dashboard(self):
        card = (ha.ROOT / "examples/kaart_ui.yaml").read_text(encoding="utf-8")
        for key in ("kamer","gateway","busfout","stop_vrij"):
            self.assertRegex(card, rf"mcz_{key}\b")
            self.assertNotRegex(card, rf"mcz_{key}_[0-9]+")
        self.assertIn("sensor.mcz_sensorroute",card)

    def test_dashboard_structure(self):
        folder = ha.ROOT / "examples"
        card = (folder/"kaart_ui.yaml").read_text(encoding="utf-8").splitlines()
        dashboard = (folder/"dashboard_ui.yaml").read_text(encoding="utf-8").splitlines()
        self.assertEqual(dashboard[1], "views:")
        self.assertEqual(dashboard[5], "      - "+card[0])
        self.assertEqual([line[8:] for line in dashboard[6:]],card[1:])
        self.assertFalse(any("\t" in line for line in dashboard))
        for line in dashboard:
            self.assertEqual((len(line)-len(line.lstrip()))%2,0)

    def test_isolated_archive(self):
        package = ha.build(self.root)
        digest = sha256(package.read_bytes()).hexdigest()
        self.assertEqual(package.with_suffix(".zip.sha256").read_text().split(), [digest, package.name])
        self.assertEqual(sha256(ha.build(self.root).read_bytes()).hexdigest(), digest)
        isolated = self.root / "isolated"
        with ZipFile(package) as archive:
            self.assertEqual(set(archive.namelist()), {ha.PREFIX + key for key in ha.FILES | {"LICENSE"}})
            self.assertEqual(archive.read(ha.PREFIX + "LICENSE"), (self.root / "LICENSE").read_bytes().replace(b"\r\n", b"\n"))
            archive.extractall(isolated)
        (isolated / "tests").mkdir()
        script = shutil.copy(ha.ROOT / "tests/test_offline.py", isolated / "tests")
        subprocess.run([sys.executable, "-I", "-B", script], cwd=isolated, check=True)

    def test_reject_extra_file(self):
        (self.component / "unexpected.txt").touch()
        with self.assertRaises(ValueError):
            ha.build(self.root)

    def test_reject_missing_icon(self):
        (self.component / "brand/icon.png").unlink()
        with self.assertRaises(ValueError):
            ha.build(self.root)

    def test_reject_wrong_domain(self):
        path = self.component / "manifest.json"
        m = json.loads(path.read_bytes())
        m["domain"] = "other"
        path.write_text(json.dumps(m))
        with self.assertRaises(ValueError):
            ha.build(self.root)

    def test_translations(self):
        def keys(obj):
            return {k: keys(v) for k, v in obj.items()} if isinstance(obj, dict) else None

        template = json.loads((self.component / "strings.json").read_bytes())
        for lang in ("nl", "en"):
            translated = json.loads((self.component / f"translations/{lang}.json").read_bytes())
            self.assertEqual(keys(template), keys(translated))


if __name__ == "__main__":
    unittest.main()
