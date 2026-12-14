import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tingbi import i18n
from tingbi.model import FAMILIES

try:
    import krita
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication, QComboBox
    from tingbi import runtime, preferences, ui
    from tingbi.controller import Controller
except ImportError:
    krita = None


class Locales(unittest.TestCase):
    def test_locale_variants_and_fallback(self):
        for tag, language in [('zh_Hant_HK','zh_TW'), ('zh-Hans','zh_CN'), ('zh-TW','zh_TW'),
                              ('pt_BR.UTF-8','pt'), ('de-DE','de'), ('en_GB','en'),
                              ('ja_JP','ja'), ('es_MX','es'), ('pl_PL','en')]:
            self.assertEqual(i18n.match_language([tag]),language)
        self.assertEqual(i18n.match_language(['xx','fr_FR']),'fr')

    def test_all_strings_have_every_language(self):
        for label in list(FAMILIES.values())+['原始轨迹','椭圆弧','多边形','四边形','折线']:
            self.assertIn(label,i18n.STRINGS)
        for source, row in i18n.STRINGS.items():
            self.assertEqual(row.keys(),i18n.LANGUAGES.keys())
            for code, value in row.items():
                self.assertTrue(value.strip())
                self.assertEqual(source.count('{}'),value.count('{}'))


@unittest.skipUnless(krita, 'Requires Krita Qt')
class Settings(unittest.TestCase):
    def setUp(self):
        self.db={('Tingbi','sensitivity'):'65', ('Tingbi','shapes'):'ellipse,arc'}
        store=SimpleNamespace(
            readSetting=lambda g,k,d:self.db.get((g,k),d),
            writeSetting=lambda g,k,v:self.db.__setitem__((g,k),v))
        mock=patch.object(preferences, 'Krita',SimpleNamespace(instance=lambda:store))
        mock.start()
        self.addCleanup(mock.stop)
        i18n.language.cache_clear()
        self.addCleanup(i18n.language.cache_clear)
        self.prefs=preferences.Preferences()

    def test_system_language_ignores_legacy_plugin_override(self):
        self.db['Tingbi', 'language'] = 'fr'
        with patch('PyQt5.QtCore.QLocale') as locale:
            locale.system.return_value.uiLanguages.return_value = ['zh-Hant-TW', 'en']
            locale.system.return_value.name.return_value = 'de_DE'
            loaded = preferences.Preferences()
            self.assertEqual(i18n.language(), 'zh_TW')
            loaded.update(enabled=False)
            self.assertEqual(self.db['Tingbi', 'language'], 'fr')
            locale.system.return_value.uiLanguages.return_value = []
            i18n.language.cache_clear()
            self.assertEqual(i18n.language(), 'de')

    def test_migrate_and_save(self):
        self.assertEqual(self.prefs.delay_ms,399)
        self.assertTrue(self.prefs.enabled)
        self.prefs.update(sensitivity=5)
        self.assertEqual(self.prefs.delay_ms,399)
        self.prefs.update(enabled=False,delay_ms=550)
        loaded=preferences.Preferences()
        self.assertEqual((loaded.enabled,loaded.delay_ms),(False,550))
        self.assertEqual(loaded.shapes,{'arc','ellipse'})
        loaded.update(enabled=True)
        self.assertEqual(loaded.shapes,{'arc','ellipse'})
        loaded.update(shapes=[])
        self.assertEqual(preferences.Preferences().shapes,set())

    def test_boundaries_and_bad_settings(self):
        self.db['Tingbi','hold_delay_ms']='invalid'
        loaded=preferences.Preferences()
        self.assertEqual(loaded.delay_ms,399)
        loaded.update(delay_ms=0)
        self.assertEqual(loaded.delay_ms,100)
        loaded.update(delay_ms=50000)
        self.assertEqual(loaded.delay_ms,3000)

    def test_disable_cancels_scheduled_capture(self):
        controller=Controller(self.prefs)
        try:
            controller.capture=object()
            controller.timer.start(399)
            self.prefs.update(enabled=False)
            self.assertFalse(controller.timer.isActive())
            self.assertIsNone(controller.capture)
            controller.begin(None,None)
            controller.accept_hold()
            self.assertIsNone(controller.capture)
        finally:
            controller.shutdown()

    def test_two_docks_follow_live_settings(self):
        app=QApplication.instance()
        with patch.object(runtime,'owner',SimpleNamespace(preferences=self.prefs)):
            panels=[ui.ShapePanel(),ui.ShapePanel()]
            try:
                a,b=panels
                for panel in panels:
                    panel.setAttribute(Qt.WA_DontShowOnScreen)
                    panel.resize(310,640)
                    panel.show()
                app.processEvents()
                a.enabled_box.click()
                self.assertFalse(b.enabled_box.isChecked())
                self.assertTrue(a.checks['ellipse'].isChecked())
                b.delay.setValue(675)
                self.assertEqual(a.delay_slider.value(),675)
                a.delay_slider.setValue(200)
                self.assertEqual(b.delay.value(),200)
                a.slider.setValue(98)
                self.assertEqual(b.delay.value(),200)
                b.enabled_box.click()
                self.assertEqual(b.grid.count(), 9)
                self.assertEqual(b.delay.value(), 200)
                self.assertFalse(a.findChildren(QComboBox))
            finally:
                for panel in panels:
                    panel.close()
                    panel.deleteLater()
                app.processEvents()

    def test_hint_and_shape_labels_in_every_supported_language(self):
        app = QApplication.instance()
        key = "双击圆或椭圆圆心切换固定点"
        with patch.object(runtime, "owner", SimpleNamespace(preferences=self.prefs)):
            for code in i18n.LANGUAGES:
                with self.subTest(code=code), patch.object(i18n, "language", return_value=code):
                    panel = ui.ShapePanel()
                    try:
                        panel.setAttribute(Qt.WA_DontShowOnScreen)
                        panel.resize(310, 640)
                        panel.show()
                        app.processEvents()
                        self.assertEqual(panel.checks["ellipse"].text(), i18n.STRINGS["椭圆"][code])
                        self.assertIn(i18n.STRINGS[key][code], panel.hint.text().splitlines())
                        self.assertEqual(panel.scroll_area.horizontalScrollBar().maximum(), 0)
                        self.assertFalse(panel.findChildren(QComboBox))
                    finally:
                        panel.close()
                        panel.deleteLater()
                        app.processEvents()
