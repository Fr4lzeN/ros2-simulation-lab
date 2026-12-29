"""Trim Fortress' default inspector layout for the browser viewport."""
from pathlib import Path
import xml.etree.ElementTree as ET


def configure(scene, size):
    source = Path("/usr/share/ignition/ignition-gazebo6/gui/gui.config").read_text()
    layout = ET.fromstring("<gui>" + source.split("?>", 1)[-1] + "</gui>")
    width, height = size.split("x")
    layout.find("window/width").text = width
    layout.find("window/height").text = height
    layout.find("window/style").set("material_theme", "Dark")
    for plugin in layout.findall("plugin"):
        if plugin.get("filename") in {"ComponentInspector", "EntityTree", "Lights", "Shapes",
                                      "TransformControl", "Screenshot", "CopyPaste"}:
            layout.remove(plugin)
    poses = {"team": "-8 -7 6 0 .45 .76", "drone": "-6 -1 3 0 .32 .45"}
    layout.find(".//camera_pose").text = poses.get(scene, "-3.6 -1 2.3 0 .35 .25")
    layout.find(".//background_color").text = "0.55 0.73 0.88"
    folder = Path.home() / ".ignition/gazebo/6"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "gui.config").write_text("\n".join(ET.tostring(item, encoding="unicode")
                                               for item in layout))
    Path("/tmp/openbox.xml").write_text("""<openbox_config>
      <applications><application name="*" type="normal">
        <decor>no</decor><maximized>yes</maximized>
      </application></applications>
    </openbox_config>""")
