import sys
import unittest
from pathlib import Path
from unittest.mock import Mock
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tingbi.replay import replay_preset, replay_xml


def preset_xml():
    result = ['<Preset name="ink copy" paintopid="paintbrush">']
    for name, speed in (("Size", "0,1;0.758794,0.502513;1,0;"), ("Flow", "0,1;1,0.296483;")):
        sensor = ('<!DOCTYPE params> <params id="sensorslist">'
                  '<ChildSensor id="pressure"><curve>0,0.47;1,1;</curve></ChildSensor>'
                  f'<ChildSensor id="speed"><curve>{speed}</curve></ChildSensor></params>')
        for key, value in (("Pressure"+name,"true"),(name+"UseCurve","true"),
                           (name+"UseSameCurve","false"),(name+"curveMode","0"),
                           (name+"Sensor",sensor),("MaskingBrush/Preset/"+name+"Sensor",sensor)):
            result.append(f'<param name="{key}" type="string"><![CDATA[{value}]]></param>')
    return "".join(result) + "</Preset>"


class TestInkReplay(unittest.TestCase):
    def test_full_speed_tip_and_flow_with_pressure_preserved(self):
        def params(xml):
            return {node.get("name"):node.text for node in ET.fromstring(xml)}
        before = preset_xml()
        after = replay_xml(before)
        self.assertNotEqual(after, before)
        original, changed = params(before), params(after)
        for name in ("SizeSensor", "FlowSensor"):
            settings = ET.fromstring(changed.pop(name))
            original.pop(name)
            self.assertEqual(settings.findtext("ChildSensor[@id='pressure']/curve"), "0,0.47;1,1;")
            self.assertEqual(settings.findtext("ChildSensor[@id='speed']/curve"), "0,1;1,1;")
        self.assertEqual(changed, original)

    def test_unsupported_and_unaffected_brushes_are_not_written(self):
        ink = preset_xml()
        for xml in (ink.replace("paintbrush","colorsmudge"), ink.replace("speed","tilt"),
                    ink.replace("1,0;", "1,0.5;"), ink.replace("1,0;", "bad;"),
                    ink.replace("false", "true"), ink.replace("true","false"),
                    ink.replace("pressure","distance"), ink[:-2]):
            with self.subTest(xml=xml[:30]):
                preset = Mock()
                preset.toXML.return_value = xml
                with replay_preset(preset):
                    pass
                preset.fromXML.assert_not_called()

    def test_restored_after_success_and_exception(self):
        original = preset_xml()
        for fail in (True, False):
            preset = Mock()
            preset.toXML.return_value = original
            try:
                with replay_preset(preset):
                    self.assertEqual(preset.fromXML.call_args.args[0],replay_xml(original))
                    if fail:
                        raise RuntimeError("interrupted stroke")
            except RuntimeError:
                self.assertTrue(fail)
            self.assertEqual(preset.fromXML.call_count, 2)
            self.assertEqual(preset.fromXML.call_args.args[0], original)
