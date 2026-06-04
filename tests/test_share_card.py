import os, share_card


def test_render_share_card_writes_png(tmp_path):
    out = tmp_path / "card.png"
    ok = share_card.render_share_card(
        out_path=str(out),
        bg_path="static/images/chibi-share-bg.png",
        font_path="static/fonts/NotoSansCJKsc-Regular.otf",
        role_name="孙权", branch_label="联刘抗曹",
        verdict="江东与刘备合力，于赤壁以火攻破曹军。",
        scene_title="赤壁战前的江东朝议",
    )
    assert ok is True
    data = out.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"   # PNG magic
    assert len(data) > 5000


def test_render_returns_false_on_bad_bg(tmp_path):
    ok = share_card.render_share_card(
        out_path=str(tmp_path / "x.png"), bg_path="nope.png",
        font_path="static/fonts/NotoSansCJKsc-Regular.otf",
        role_name="孙权", branch_label="联刘抗曹", verdict="...", scene_title="...")
    assert ok is False
