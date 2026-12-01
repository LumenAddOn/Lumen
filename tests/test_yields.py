import os as _os
ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
import sys, types
# load yields.py without Anki
sys.modules["aqt"] = types.SimpleNamespace(gui_hooks=None, mw=None)
pkg = types.ModuleType("lumen"); pkg.__path__ = []; sys.modules["lumen"] = pkg
sys.modules["lumen.util"] = types.SimpleNamespace(conf=lambda: {})
src = open(ROOT + "/yields.py").read().replace("from .util import conf", "from lumen.util import conf")
y = types.ModuleType("lumen.yields"); exec(compile(src, "yields.py", "exec"), y.__dict__)
cases = {
    "#AK_Step1_v12::^Other::^HighYield::1-HighYield": 3,
    "#AK_Step1_v12::^Other::^HighYield::2-RelativelyHighYield": 2,
    "#AK_Step1_v12::^Other::^HighYield::4-LowYield": 1,
    "#AK_Step2_v12::^Other::^HighYield": 3,
    "High Yield": 3, "high_yield": 3, "high-yield": 3, "HighYield": 3, "highyield": 3, "HIGH.YIELD": 3, "HighYeild": 3, "HY": 3, "hy": 3,
    "Very High Yield": 4, "very_high_yield": 4, "VeryHighYield": 4, "veryhighyield": 4, "super-high-yield": 4, "Highest_Yield": 4, "VHY": 4,
    "Moderate Yield": 2, "moderate_yield": 2, "ModerateYield": 2, "moderatelyhighyield": 2, "Medium-Yield": 2, "MidYield": 2, "med yield": 2,
    "Low Yield": 1, "low_yield": 1, "LowYield": 1, "lowyield": 1, "not_high_yield": 1, "NotHighYield": 1, "LY": 1,
    "Yield::High": 3, "yield::moderate": 2, "Yield::Low": 1, "#HY::Low": 1, "HighYield::Moderate": 2, "Yield::Very_High": 4,
    "MyDeck::HighYield::Cardio": 3, "Step1::high yield::02_extra": 3,
    "Pharm::ATP_yield": 0, "Biochem::Yield_of_glycolysis": 0, "Shy": 0, "Physiology": 0, "#AK_Step1_v12::#B&B::01_Biochem": 0, "Hydrology": 0, "Why": 0, "Only": 0,
    "#AK_Step1_v12::^Other::^HighYield::3-Something": 3,
}
bad = 0
for tag, want in cases.items():
    got = y.tag_level(tag)[0] if want or y.level([tag]) else 0
    got = (y.level([tag]) or {"level": 0})["level"]
    if got != want:
        bad += 1; print("FAIL", repr(tag), "want", want, "got", got, y.tag_level(tag))
print("labels:", y.level(["#AK_Step1_v12::^Other::^HighYield::2-RelativelyHighYield"]))
print("highest wins:", y.level(["LowYield", "#AK_Step1_v12::^Other::^HighYield::1-HighYield", "Pharm"]))
print(f"{len(cases) - bad}/{len(cases)} pass")
