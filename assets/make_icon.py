from PIL import Image, ImageDraw, ImageFont, ImageFilter
import os

OUT = r"C:\Users\Aneter-MiniPC\BiliFlow\assets"
os.makedirs(OUT, exist_ok=True)


def rounded_mask(size, radius):
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle([0, 0, size[0] - 1, size[1] - 1], radius=radius, fill=255)
    return m


def make(size=512):
    s = size
    base = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    r = int(s * 0.22)
    grad = Image.new("RGBA", (s, s))
    gd = ImageDraw.Draw(grad)
    c1, c2, c3 = (251, 114, 153), (0, 161, 214), (123, 108, 255)
    for y in range(s):
        t = y / max(s - 1, 1)
        if t < 0.5:
            u = t / 0.5
            col = tuple(int(c1[i] + (c2[i] - c1[i]) * u) for i in range(3))
        else:
            u = (t - 0.5) / 0.5
            col = tuple(int(c2[i] + (c3[i] - c2[i]) * u) for i in range(3))
        gd.line([(0, y), (s, y)], fill=col + (255,))
    mask = rounded_mask((s, s), r)
    base = Image.composite(grad, Image.new("RGBA", (s, s), (0, 0, 0, 0)), mask)

    hl = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    hd.ellipse(
        [int(s * 0.08), int(s * 0.05), int(s * 0.92), int(s * 0.55)],
        fill=(255, 255, 255, 48),
    )
    hl = hl.filter(ImageFilter.GaussianBlur(radius=max(1, s * 0.04)))
    base = Image.alpha_composite(base, hl)

    d = ImageDraw.Draw(base)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\seguisb.ttf", int(s * 0.42))
    except Exception:
        font = ImageFont.load_default()
    text = "Bf"
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = (s - tw) / 2 - bbox[0]
    y = (s - th) / 2 - bbox[1] - s * 0.02
    for dx in range(-3, 4):
        for dy in range(-3, 4):
            if dx * dx + dy * dy <= 9:
                d.text((x + dx, y + dy), text, font=font, fill=(15, 20, 40, 70))
    d.text((x, y), text, font=font, fill=(255, 255, 255, 255))
    tri = [
        (s * 0.62, s * 0.58),
        (s * 0.62, s * 0.82),
        (s * 0.82, s * 0.70),
    ]
    d.polygon(tri, fill=(255, 255, 255, 230))
    d.rounded_rectangle(
        [1, 1, s - 2, s - 2],
        radius=r,
        outline=(255, 255, 255, 90),
        width=max(2, s // 128),
    )
    return base


sizes = [16, 24, 32, 48, 64, 128, 256]
imgs = [make(sz) for sz in sizes]
main = make(256)
main.save(os.path.join(OUT, "icon.png"))
ico_path = os.path.join(OUT, "icon.ico")
imgs[0].save(
    ico_path,
    format="ICO",
    sizes=[(sz, sz) for sz in sizes],
    append_images=imgs[1:],
)
for sz, im in zip(sizes, imgs):
    im.save(os.path.join(OUT, f"icon-{sz}.png"))
print("OK", sorted(os.listdir(OUT)))
print("ico_bytes", os.path.getsize(ico_path))
