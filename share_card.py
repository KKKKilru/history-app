# share_card.py —— 入局结局分享卡渲染（Pillow，纯函数，单一职责）
import textwrap
from PIL import Image, ImageDraw, ImageFont


def render_share_card(out_path: str, bg_path: str, font_path: str,
                      role_name: str, branch_label: str, verdict: str,
                      scene_title: str) -> bool:
    """把名场面底图+玩家身份+抉择+结局史评合成 PNG。失败返回 False（不抛）。"""
    try:
        img = Image.open(bg_path).convert("RGB")
        W, H = img.size
        draw = ImageDraw.Draw(img)
        gold = (212, 175, 55)
        white = (240, 235, 225)
        f_title = ImageFont.truetype(font_path, max(28, W // 24))
        f_role = ImageFont.truetype(font_path, max(24, W // 30))
        f_body = ImageFont.truetype(font_path, max(20, W // 38))
        # 半透明压暗下半部分，保证文字可读
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        od.rectangle([0, int(H * 0.58), W, H], fill=(0, 0, 0, 150))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
        draw = ImageDraw.Draw(img)
        y = int(H * 0.62)
        draw.text((int(W * 0.06), y), scene_title, font=f_title, fill=gold); y += f_title.size + 14
        draw.text((int(W * 0.06), y), f"我以{role_name}身份：{branch_label}", font=f_role, fill=white); y += f_role.size + 16
        for line in textwrap.wrap(verdict, width=max(14, W // 36)):
            draw.text((int(W * 0.06), y), line, font=f_body, fill=white); y += f_body.size + 8
        draw.text((int(W * 0.06), H - f_body.size - 16), "时空印证系统 · 入局", font=f_body, fill=gold)
        img.save(out_path, "PNG")
        return True
    except Exception:
        return False
