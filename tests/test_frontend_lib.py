"""docs/lib.js 纯函数测试（需要 node；没有 node 时跳过）。"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="node not installed")


def run(js: str):
    code = f"const L=require({json.dumps(str(ROOT / 'docs' / 'lib.js'))});const IDX=require({json.dumps(str(ROOT / 'docs' / 'data' / 'hs' / 'index.json'))});console.log(JSON.stringify(({js})));"
    return json.loads(subprocess.run([NODE, "-e", code], capture_output=True, text=True, check=True).stdout)


def test_plastics_rank_chapter_39_first():
    top = run("L.hsRank(IDX,'塑料').slice(0,10).map(x=>x[0])")
    assert sum(c.startswith("39") for c in top) >= 5, top


def test_name_hit_before_parenthetical_only_hit():
    codes = run("L.hsRank(IDX,'塑料').map(x=>x[0])")
    # 34.05 上光剂只因品目括号说明里有“泡沫塑料”命中，必须排在 39 章之后
    assert codes.index("34051000") > codes.index("39269090")


def test_phone():
    assert run("L.hsRank(IDX,'智能手机')[0][0]").startswith("8517")


@pytest.mark.parametrize("raw,want", [
    ("MSKU1234565", "ctn"), ("msku 123456-5", "ctn"),
    ("123456789012345678", "dec"),
    ("SITGSHHPA00001", "bl"), ("MAEU123456789", "bl"), ("", ""),
])
def test_guess_cus_type(raw, want):
    assert run(f"L.guessCusType({json.dumps(raw)})") == want


def test_synonym_screw():
    top = run("L.hsRank(IDX,'螺丝').slice(0,6).map(x=>x[0])")
    assert sum(c.startswith("7318") for c in top) >= 3, top


def test_synonym_plastic_bag():
    assert run("L.hsRank(IDX,'塑料袋').map(x=>x[0])")[:2] == ["39232100", "39232900"]
