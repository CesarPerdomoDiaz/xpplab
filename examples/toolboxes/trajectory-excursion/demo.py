"""Run the installed reference toolbox and compare a version-pinned replay."""

from pathlib import Path
import sys

import xpplab as xs
from xpplab._toolboxes import discover

if "xpplab_example_toolbox" in sys.modules:
    raise RuntimeError("start this demonstration in a fresh Python process")
(toolbox,) = (tool for tool in discover() if tool.identifier == "trajectory-excursion")
assert "xpplab_example_toolbox" not in sys.modules

source = """x'=v
v'=-x
init x=1,v=0
@ total=7, dt=.01, meth=rungekutta
done
"""
with xs.Model.from_text(source) as m:
    m.run()
    table = toolbox.run(m, variable="X")
    assert abs(table["excursion"][-1] - 2) < 2e-5
    table.to_csv("excursion.csv")
    table.plot().figure.savefig("excursion.png")
    replay_line = toolbox.replay_line(m, variable="X")

replayed = Path("excursion-replay.py")
replayed.write_text(
    "import xpplab as xs\n"
    f"m = xs.Model.from_text({source!r})\n"
    "m.run()\n"
    + replay_line
    + '\nresult.to_csv("excursion-replay.csv")\n',
    encoding="utf-8",
)
print(f"{toolbox.distribution} {toolbox.version}: {len(table)} values")
