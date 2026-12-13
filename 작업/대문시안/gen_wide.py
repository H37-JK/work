# -*- coding: utf-8 -*-
# 대문_시안1_블루신뢰를 네이버 블로그 타이틀용 가로형(966x400)으로 변환
# 사용: py gen_wide.py          (생성 + 자르기)
#       py gen_wide.py crop [y] [h] (이미 만든 원본에서 자르기만, y = 위쪽 시작, h = 높이)
import base64, sys
from pathlib import Path
from PIL import Image
HERE = Path(__file__).resolve().parent
WORK = HERE.parent.parent
SRC = HERE / "대문_시안1_블루신뢰.png"
RAW = HERE / "대문_가로_원본.png"
OUT = HERE / "대문_가로_966x400.png"
MODELS = ["gpt-image-2", "gpt-image-1.5", "gpt-image-1"]
PROMPT = (
 "Redesign the attached banner as an ultra-wide Naver blog header. Keep the same white-and-blue style, the same navy-uniform Korean plumber and the same Korean text, spelled exactly: "
 "'우리동네설비', '막힘·누수·교체, 우리동네설비가 바로 해결합니다', service labels '변기 막힘', '싱크대 막힘', '세면대 교체', '수전 교체', and the phone number '010-8681-6763' with a phone icon. "
 "IMPORTANT LAYOUT: put ALL content (text, icons, person) inside the central horizontal band between 20% and 80% of the image height; the top 20% and bottom 20% must be plain continuous background only, because the image will be cropped to a 2.4:1 strip. "
 "Layout inside the band, left to right: company name and slogan on the left, four small service icons in one row under them, plumber in the center-right, phone number large on a blue rounded bar at the bottom-left of the band. "
 "Keep the upper-right area simple and uncluttered (the blog title text will overlay there). No other text.")

def generate():
    from openai import OpenAI
    key = (WORK / "GPT_API키.txt").read_text(encoding="utf-8").strip().splitlines()[0].strip()
    client = OpenAI(api_key=key)
    last = None
    for m in MODELS:
        try:
            with open(SRC, "rb") as f:
                r = client.images.edit(model=m, image=f, prompt=PROMPT, size="1536x1024", quality="high")
            RAW.write_bytes(base64.b64decode(r.data[0].b64_json))
            print("OK", RAW.name, m)
            return
        except Exception as e:
            last = e
            print("  model", m, "failed:", str(e)[:200])
    raise last

def crop(y=190, h=630):
    # 원본의 사진 영역(y 188~820)만 잘라 위아래 흰 여백이 안 남게 함. 폭은 빈 왼쪽에서 조금 줄임
    im = Image.open(RAW).convert("RGB")
    w = round(h * 966 / 400)
    im.crop((im.width - w, y, im.width, y + h)).resize((966, 400), Image.LANCZOS).save(OUT)
    print("OK", OUT.name, "y =", y, "h =", h, "w =", w)

if sys.argv[1:2] == ["crop"]:
    crop(*map(int, sys.argv[2:4]))
else:
    generate()
    crop()
