import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import sogou_dict_kit as sdk  # noqa: E402


class TestSogouDictKit(unittest.TestCase):
    def setUp(self):
        self.sample = [
            sdk.DictEntry("反向代理", "fan'xiang'dai'li", rank=1, freq=950),
            sdk.DictEntry("细胞词库", "xi'bao'ci'ku", rank=1, freq=880),
            sdk.DictEntry("模糊音", "mo'hu'yin", rank=2, freq=720),
            sdk.DictEntry("无损迁移", "wu'sun'qian'yi", rank=1, freq=640),
        ]

    def test_scel_roundtrip(self):
        raw = sdk.build_scel_bytes(self.sample, name="测试词库", category="开发", description="单元测试")
        self.assertGreater(len(raw), 0x2628)
        meta, parsed = sdk.parse_scel_bytes(raw)
        self.assertEqual(meta.name, "测试词库")
        self.assertEqual(meta.category, "开发")
        self.assertEqual(meta.word_count, len(self.sample))
        words_map = {e.word: (e.code, e.freq) for e in parsed}
        for orig in self.sample:
            self.assertIn(orig.word, words_map)
            self.assertEqual(words_map[orig.word], (orig.code, orig.freq))

    def test_mspinyin_dat_roundtrip(self):
        dat = sdk.build_mspinyin_dat_bytes(self.sample, timestamp=1797724800)
        self.assertTrue(dat.startswith(b"mschxudp"))
        parsed = sdk.parse_mspinyin_dat_bytes(dat)
        self.assertEqual(len(parsed), len(self.sample))
        self.assertEqual(parsed[0].word, "反向代理")
        self.assertEqual(parsed[0].code, "fanxiangdaili")
        self.assertEqual(parsed[2].rank, 2)

    def test_phrases_ini_single_multiline_and_lint(self):
        ini = (
            "; comment\n"
            "rq,1=#$year年$month月$day日\n"
            "yx,1=demo@example.com\n"
            "yx,1=conflict@example.com\n"
            "qm,1=\n"
            "第一行落款\n"
            "第二行落款\n"
            "bad,1=#$wrongmacro\n"
        )
        parsed = sdk.parse_phrases_ini(ini)
        self.assertEqual(len(parsed), 5)
        self.assertEqual(parsed[3].word, "第一行落款\n第二行落款")
        self.assertTrue(parsed[3].multiline)

        rep = sdk.check_phrases_ini(ini)
        self.assertFalse(rep["ok"])
        self.assertEqual(len(rep["rank_conflicts"]), 1)
        self.assertEqual(rep["unknown_macros"], [("bad", "$wrongmacro")])

    def test_rime_yaml_fcitx5_and_macos_plist(self):
        yml = sdk.export_rime_yaml(self.sample, "dev_terms")
        self.assertIn("name: dev_terms", yml)
        self.assertIn("反向代理\tfan xiang dai li\t950", yml)

        f5 = sdk.export_fcitx5_txt(self.sample)
        self.assertIn("反向代理 fan'xiang'dai'li 950", f5)
        self.assertIn("细胞词库 xi'bao'ci'ku 880", f5)

        plist = sdk.export_macos_plist(self.sample)
        root = ET.fromstring(plist)
        dicts = root.findall("./array/dict")
        self.assertEqual(len(dicts), len(self.sample))

    def test_cli_end_to_end(self):
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            scel_p = tdp / "demo.scel"
            dat_p = tdp / "ms.dat"
            ini_p = tdp / "Phrases.ini"
            f5_p = tdp / "fcitx5_dict.txt"
            self.assertEqual(sdk.main(["make-sample-scel", "-o", str(scel_p)]), 0)
            self.assertEqual(sdk.main(["convert", str(scel_p), "-o", str(dat_p), "--to", "mspinyin"]), 0)
            self.assertEqual(sdk.main(["convert", str(dat_p), "-o", str(ini_p), "--to", "phrases"]), 0)
            self.assertEqual(sdk.main(["convert", str(scel_p), "-o", str(f5_p), "--to", "fcitx5"]), 0)
            self.assertIn("细胞词库 xi'bao'ci'ku 950", f5_p.read_text(encoding="utf-8"))
            rep = sdk.check_phrases_ini(ini_p.read_text(encoding="utf-8"))
            self.assertEqual(rep["total_entries"], 12)
            self.assertTrue(rep["ok"])


if __name__ == "__main__":
    unittest.main()
