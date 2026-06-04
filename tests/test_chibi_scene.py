import json, content_store


def _chibi():
    for s in content_store.list_scenes():
        if s["scene_id"] == "three_kingdoms_chibi_council":
            return s
    raise AssertionError("赤壁场景缺失")


def test_three_main_branches_have_ending():
    branches = {b["key"]: b for b in _chibi()["branch_axes"]}
    for key in ("ally_liubei_fight", "submit_to_cao", "defend_river_delay"):
        assert branches[key].get("ending"), f"{key} 缺 ending"
        assert len(branches[key]["ending"]) >= 20
