"""Tạo favicon PNG/ICO cho M43 Studio (cùng hình với tools/studio_ui/favicon.svg).

Chạy: python tools/make_favicon.py
Màu lấy theo logo giao diện sáng: gradient #0EA5A4 -> #2563EB, biểu tượng trắng.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent / "studio_ui"
C0 = (0x0E, 0xA5, 0xA4)
C1 = (0x25, 0x63, 0xEB)
SS = 8  # supersampling


def render(size: int, rounded: bool = True) -> Image.Image:
    big = size * SS
    k = big / 64.0  # toạ độ thiết kế trên lưới 64x64 như file SVG

    # Nền gradient chéo 135° trong ô bo góc
    n = 256  # dựng gradient nhỏ rồi phóng to (mượt, nhanh)
    grad = Image.new("RGB", (n, n))
    px = grad.load()
    for y in range(n):
        for x in range(n):
            t = (x + y) / (2 * (n - 1))
            px[x, y] = tuple(round(a + (b - a) * t) for a, b in zip(C0, C1))
    grad = grad.resize((big, big), Image.BICUBIC)
    mask = Image.new("L", (big, big), 0)
    if rounded:
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, big - 1, big - 1), radius=15 * k, fill=255)
    else:  # apple-touch-icon: iOS tự bo góc, để kín nền
        mask.paste(255, (0, 0, big, big))
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    img.paste(grad, (0, 0), mask)

    def p(*pts):
        return [(x * k, y * k) for x, y in pts]

    over = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    # Mặt trên + mặt bên (nhạt), mặt trước (nhạt hơn)
    d.polygon(p((14, 26), (24, 16), (50, 16), (50, 38), (40, 48), (40, 26)), fill=(255, 255, 255, 72))
    d.polygon(p((14, 26), (40, 26), (40, 48), (14, 48)), fill=(255, 255, 255, 41))
    img = Image.alpha_composite(img, over)

    d = ImageDraw.Draw(img)
    w = round(4 * k)
    white = (255, 255, 255, 255)
    lines = [
        p((14, 26), (24, 16), (50, 16), (50, 38), (40, 48)),
        p((14, 26), (40, 26), (40, 48), (14, 48), (14, 26)),
        p((40, 26), (50, 16)),
    ]
    r = w / 2
    for ln in lines:
        d.line(ln, fill=white, width=w, joint="curve")
        for x, y in ln:  # đầu nét tròn
            d.ellipse((x - r, y - r, x + r, y + r), fill=white)

    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size in (("favicon-32.png", 32), ("icon-192.png", 192), ("icon-512.png", 512)):
        render(size).save(OUT / name)
    render(180, rounded=False).save(OUT / "apple-touch-icon.png")
    # ICO nhiều cỡ, mỗi cỡ vẽ riêng cho nét sắc ở 16px
    ico = [render(s) for s in (16, 32, 48, 64)]
    ico[-1].save(OUT / "favicon.ico", sizes=[im.size for im in ico], append_images=ico[:-1])
    print("Favicon written to", OUT)


if __name__ == "__main__":
    main()
