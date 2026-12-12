"""Test every model selectable through the menu, including non-furniture models."""
from collections import Counter
from pathlib import Path
import re
import tempfile

from compare import ROOT, MODELS, cpp_build, texture_problem, build_mod


def main():
    table = (Path(ROOT) / "Vapecord/include/features/PWPSwapperData.hpp").read_text(encoding="utf8")
    models = re.findall(r'"([^"]+)"', table.split("ItemModels[] = {")[1])
    projects = re.findall(r'\{ 0x.., "[^"]+", "([^"]+)"', table)
    assert len(models) == 3456 and len(projects) == 106
    results = Counter()
    missing = Counter()
    with tempfile.TemporaryDirectory() as tmp:
        for item_id, model in enumerate(models, 0x234C):
            src = (Path(MODELS) / (model + ".bcres")).read_bytes()
            count = len(build_mod.dict_names(src, 0))
            if item_id < 0x27E6:
                assert count == 0
                results["texture only"] += 1
                continue
            assert count == 1
            project = projects[item_id % len(projects)]
            scale = (1 + item_id % 12) / 4
            data, err = cpp_build(model, project, scale, tmp)
            if err:
                results[err] += 1
                print(hex(item_id), model, err)
                continue
            season = (Path(tmp) / "out.bcres.season").read_bytes()
            assert len(data) == len(src) <= 54 * 1024 and len(season) <= 44 * 1024, model
            problem = texture_problem(model, project, data, season)
            assert not problem, (model, problem)
            names = set(build_mod.dict_names(season, 1))
            refs = {build_mod.cstr(data, build_mod.ptr(data, m.start()+24))
                    for m in re.finditer(rb"\x04\x00\x00\x20TXOB", data[:20+build_mod.u32(data, 24)])}
            missing.update(refs - names)
            if names - set(build_mod.dict_names(src, 1)):
                results["shared textures added"] += 1
            results["passed"] += 1
    print(results, "External references:", missing)
    assert results["passed"] == 2278
    assert not missing


if __name__ == "__main__":
    main()
