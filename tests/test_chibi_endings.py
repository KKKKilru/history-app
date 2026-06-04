import content_store, api


def _chibi():
    return next(s for s in content_store.list_scenes() if s["scene_id"] == "three_kingdoms_chibi_council")


def test_three_endings_distinct_and_anchored():
    scene = _chibi()
    texts = {}
    for b in scene["branch_axes"]:
        if b["key"] not in ("ally_liubei_fight", "submit_to_cao", "defend_river_delay"):
            continue
        cur = {"scene_id": scene["scene_id"], "user_role": {"name": "孙权"},
               "branch_key": b["key"], "branch_axes": scene["branch_axes"],
               "orthodox_history": scene["orthodox_history"], "player_plan": "（玩家方案）"}
        texts[b["key"]] = api._intrigue_resolution_text(cur, "（玩家方案）")
    assert len(set(texts.values())) == 3          # 三个结局互不相同
    for t in texts.values():
        assert "正史中，" in t                      # 都锚定正史
