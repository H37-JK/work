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
 "1_시안A": "Scene: a warm modern bathroom with beige stone tiles, wood vanity and a freestanding bathtub, soft warm lighting. Two Korean technicians in charcoal-grey work uniforms: one kneeling to fix the bathtub drain, one in his 40s inspecting wall tiles. Design: deep navy and gold color scheme, headline on a dark navy panel on the left, photo on the right, phone number in a gold rounded bar at the bottom.",
 "1_시안B": "Scene: a bright white marble bathroom with large window daylight. One friendly Korean technician in his 30s wearing a light sky-blue polo uniform and tool belt, smiling at the camera, holding a wrench, standing next to a newly installed wall-hung toilet. Design: white and bright blue, headline at top left, technician on the right, feature icons in a white rounded card row, phone number white on a bold blue band at the bottom.",
 "1_시안C": "Scene: a stylish dark slate-grey tiled bathroom with a rain shower and glass partition, dramatic lighting. A Korean technician in a black work uniform with an orange safety stripe carefully laying new tiles with a trowel, a second technician checking the shower mixer. Design: dark charcoal background with vivid orange accent color, big bold headline centered at the top, feature icons as orange circle icons, phone number large in an orange button at the bottom.",
 "1_시안D": "Scene: a fresh bright bathroom with mint-green subway tiles and plants. A Korean technician in a green work uniform explaining a repair plan on a tablet to a smiling Korean homeowner couple, while another technician fixes a sink faucet in the background. Design: soft mint and teal color scheme with white rounded cards, headline at the top, phone number in a dark teal pill-shaped bar at the bottom.",
}
BTN_COMMON = ("Wide horizontal pill-shaped click-to-call web button, centered on a fully transparent background, about 3.2:1 width to height, nothing else in the image. "
 "On the left a round icon with a phone handset symbol. To its right the phone number '0507-1326-6763' in very large bold white-or-dark sans-serif digits (exactly these digits), "
 "and below it small text '클릭하면 연결' followed by a small right arrow '>'. Render text exactly, no other text. Style: ")
BUTTONS = {
 "2_시안1": "glossy 3D vivid blue gradient button with soft highlight and subtle shadow, white text, white circle with blue phone icon.",
 "2_시안2": "bold bright yellow button with thick black outline and offset black shadow, black text, black circle with yellow phone icon, playful and eye-catching.",
 "2_시안3": "clean white button with soft drop shadow, green circular phone icon with pulse rings, dark green-black number text, green small text.",
 "2_시안4": "premium deep red to coral gradient button with metallic gold thin border, white text, gold circle with red phone icon.",
}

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
        with open(WORK / "작업" / "1.png", "rb") as f:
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
