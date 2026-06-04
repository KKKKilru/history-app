import tests.conftest  # noqa: 设置占位 env
import api


def _scene(ending=None):
    branch = {"key": "ally_liubei_fight", "label": "联刘抗曹", "impact": "IMPACT文本"}
    if ending:
        branch["ending"] = ending
    return {
        "scene_id": "three_kingdoms_chibi_council",
        "user_role": {"name": "孙权"},
        "branch_key": "ally_liubei_fight",
        "branch_axes": [branch],
        "orthodox_history": "孙权联刘抗曹，赤壁退曹。",
        "player_plan": "联合刘备，命周瑜督水军拒曹。",
    }


def test_resolution_uses_branch_ending_when_present():
    text = api._intrigue_resolution_text(_scene(ending="江东与刘备合力，于赤壁以火攻破曹军"), "联合刘备拒曹")
    assert "江东与刘备合力" in text          # 用了 ending
    assert "正史中，" in text and "赤壁退曹" in text  # 锚定正史
    assert "孙权" in text                      # 用 user_role 名


def test_resolution_falls_back_to_impact_without_ending():
    text = api._intrigue_resolution_text(_scene(ending=None), "联合刘备拒曹")
    assert "正史中，" in text  # 仍锚定正史（回落 impact 路径）


def test_legacy_scene_unchanged():
    # 旧场景 qin_shaqiu_edict 无 ending，应仍走原硬编码分支
    cur = {"scene_id": "qin_shaqiu_edict", "branch_axes": [], "orthodox_history": "扶苏未死则秦或不同。",
           "hidden_truth": "诏书有诈。", "player_plan": "先验诏书真伪。"}
    text = api._intrigue_resolution_text(cur, "先验诏书真伪")
    assert "正史中，" in text


def test_resolution_no_double_orthodox_prefix():
    # 真实数据的 orthodox_history 以"正史中，"开头；结果里不应出现两次
    scene = _scene(ending="江东与刘备合力破曹。")
    scene["orthodox_history"] = "正史中，孙权联刘抗曹，于赤壁退曹。"
    text = api._intrigue_resolution_text(scene, "联合刘备拒曹")
    assert text.count("正史中，") == 1
