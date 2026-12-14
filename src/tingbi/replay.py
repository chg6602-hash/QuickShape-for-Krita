"""Keep synthetic event throughput from erasing pressure-driven ink."""

from contextlib import contextmanager
from xml.dom import minidom
from xml.etree import ElementTree as ET
from xml.parsers.expat import ExpatError


def _freeze_speed(params, option):
    # Only independent, multiplicative curves. Never alter a shared pressure
    # curve or the masking brush, even if it contains identical sensor data.
    for suffix, expected in (("UseCurve", "true"), ("UseSameCurve", "false"),
                             ("curveMode", "0")):
        if params.get(option + suffix) != expected:
            return False
    if params.get("Pressure" + option) != "true":
        return False
    name = option + "Sensor"
    sensors = ET.fromstring(params.get(name, ""))
    if (sensors.get("id") != "sensorslist"
            or sensors.find("ChildSensor[@id='pressure']") is None):
        return False
    curve = sensors.find("ChildSensor[@id='speed']/curve")
    if curve is None or not curve.text:
        return False
    points = [tuple(map(float, pair.split(","))) for pair in curve.text.strip("; ").split(";")]
    if (len(points) < 2 or any(len(p) != 2 for p in points)
            or points[0] != (0, 1) or points[-1][0] != 1
            or any(a[1] < b[1] for a, b in zip(points, points[1:]))):
        return False
    if option == "Size" and points[-1][1] != 0:
        return False
    # Full strength at rest, as defined by the first knot of this sensor.
    curve.text = "0,1;1,1;"
    params[name] = "<!DOCTYPE params> " + ET.tostring(sensors, encoding="unicode")
    return True


def replay_xml(xml):
    """Use the pen pressure, never the CPU speed, for vanishing ink tips."""
    if 'id="speed"' not in xml or 'paintopid="paintbrush"' not in xml:
        return xml
    try:
        # Krita stores a second XML document inside each sensor's CDATA.
        with minidom.parseString(xml) as doc:
            nodes = {p.getAttribute("name"): p.firstChild
                     for p in doc.getElementsByTagName("param") if p.firstChild}
            params = {name: node.nodeValue for name, node in nodes.items()}
            if not _freeze_speed(params, "Size"):
                return xml
            _freeze_speed(params, "Flow")
            for name in ("SizeSensor", "FlowSensor"):
                if name in nodes:
                    nodes[name].nodeValue = params[name]
            return doc.documentElement.toxml()
    except (ET.ParseError, ExpatError, TypeError, ValueError):
        return xml


@contextmanager
def replay_preset(preset):
    # Krita measures real dispatch speed even when tablet timestamps advance.
    # Keep the override synchronous and restore before yielding to Qt.
    original = preset.toXML()
    adjusted = replay_xml(original)
    if adjusted == original:
        yield
        return
    try:
        preset.fromXML(adjusted)
        yield
    finally:
        preset.fromXML(original)
