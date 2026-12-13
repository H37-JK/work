# -*- coding: utf-8 -*-
# 1번 배너 4장 + 2번 전화 버튼 4장을 OpenAI 이미지 모델로 생성
import base64, os, sys, io, traceback
from pathlib import Path
from openai import OpenAI
HERE = Path(__file__).resolve().parent
WORK = HERE.parent.parent
key = (WORK / "GPT_API키.txt").read_text(encoding="utf-8").strip().splitlines()[0].strip()
client = OpenAI(api_key=key)
MODELS = ["gpt-image-2", "gpt-image-1.5", "gpt-image-1"]
only = set(sys.argv[1:])

TEXT = ("Render ALL Korean text exactly and crisply, spelled exactly as given, and add no other text: "
 "headline line 1 '욕실, 새로 짓지 않아도', headline line 2 '전문가의 손길로 새롭게!', "
 "sub copy '오랜 경험과 노하우로 완벽한 욕실을 만듭니다.', "
 "four feature icons with labels '전문 수리', '누수 해결', '타일 시공', '정품 자재', "
 "three strength badges '전문 기술력', '책임 시공', '친절 상담', "
 "a very large phone number '0507-1326-6763', and the company tag '욕실 수리 전문 업체' with a small house-and-bathtub icon. ")
COMMON = ("Square 1:1 professional Korean advertising banner for a bathroom repair company, photorealistic photo plus clean graphic design. "
 "The attached image is ONLY a reference for which text content to include. Do NOT copy its people, its bathroom, its colors or its layout: "
 "create completely new, different Korean technicians (different faces, ages, hair, uniforms, poses) and a completely different bathroom background and composition. ")
BANNERS = {
 "1_시안E": "Scene: a luxurious hotel-style bathroom with dark green marble walls, brass fixtures and warm indirect lighting. A Korean technician in his 40s in a cream-beige work uniform installing a brass faucet, with a confident expression. Design: elegant forest green and cream color scheme with thin gold lines, magazine-like premium layout, headline in cream on a green panel at the top, phone number in a cream rounded bar at the bottom.",
 "1_시안F": "Scene: a small cozy Korean apartment bathroom being renovated, half old and half newly finished with bright white tiles, showing before-and-after contrast with a diagonal split. Two young Korean technicians in red work vests and white t-shirts, one grouting tiles, one carrying a new washbasin. Design: bold red and white color scheme, dynamic diagonal layout, large headline at the top, feature icons in red rounded squares, phone number white on a red diagonal band at the bottom.",
 "1_시안G": "Scene: a bright minimalist bathroom with light grey terrazzo floor and a large round skylight, very airy. A Korean female technician in a lavender work uniform and cap checking a shower pipe with a flashlight, a male colleague replacing a toilet seat behind her. Design: soft pastel lavender and light purple palette with white, friendly and clean, rounded cards, headline at top center, phone number in a deep purple pill button at the bottom.",
 "1_시안H": "Scene: a modern bathroom at night with warm LED strip lighting, black matte fixtures and wood slat walls. A Korean technician in a black work uniform with yellow accents kneeling and fixing a pipe under a floating vanity with a headlamp. Design: black and bright yellow high-contrast construction style, bold condensed headline at top left, yellow icon tiles, phone number huge in yellow on black at the bottom, strong and reliable feeling.",
}
BTN_COMMON = ("Wide horizontal pill-shaped click-to-call web button, centered on a fully transparent background, about 3.2:1 width to height, nothing else in the image. "
 "On the left a round icon with a phone handset symbol. To its right the phone number '0507-1326-6763' in very large bold white-or-dark sans-serif digits (exactly these digits), "
 "and below it small text '클릭하면 연결' followed by a small right arrow '>'. Render text exactly, no other text. Style: ")
BUTTONS = {}

def save(b64, path):
    data = base64.b64decode(b64)
    path.write_bytes(data)
    return data

def try_models(fn):
    last = None
    for m in MODELS:
        try:
            return fn(m), m
        except Exception as e:
            last = e
            print("  model", m, "failed:", str(e)[:200])
    raise last

def gen_banner(name, scene):
    out = HERE / f"{name}.png"
    prompt = COMMON + scene + " " + TEXT
    def run(m):
        with open(WORK / "작업" / "5454.png", "rb") as f:
            r = client.images.edit(model=m, image=f, prompt=prompt, size="1024x1024", quality="high")
        return r.data[0].b64_json
    b64, m = try_models(run)
    save(b64, out); print("OK", out.name, m)

def gen_button(name, style):
    out = HERE / f"{name}.png"
    prompt = BTN_COMMON + style
    def run(m):
        try:
            r = client.images.generate(model=m, prompt=prompt, size="1536x1024", quality="high", background="transparent")
        except Exception as e:
            if "background" not in str(e).lower() and "transparent" not in str(e).lower(): raise
            r = client.images.generate(model=m, prompt=prompt, size="1536x1024", quality="high")
        return r.data[0].b64_json
    b64, m = try_models(run)
    data = save(b64, HERE / f"{name}_원본.png")
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data)).convert("RGBA")
        bbox = im.getchannel("A").getbbox()
        if bbox and bbox != (0, 0) + im.size:
            im = im.crop(bbox)
        w = 600; h = round(im.height * w / im.width)
        im = im.resize((w, h), Image.LANCZOS)
        im.save(out); print("OK", out.name, m, im.size)
    except Exception as e:
        print("  PIL crop skipped:", e)

for n, s in BANNERS.items():
    if only and n not in only: continue
    try: gen_banner(n, s)
    except Exception: traceback.print_exc()
for n, s in BUTTONS.items():
    if only and n not in only: continue
    try: gen_button(n, s)
    except Exception: traceback.print_exc()
print("DONE")
