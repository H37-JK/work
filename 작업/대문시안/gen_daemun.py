# -*- coding: utf-8 -*-
# 우리동네설비 블로그 대문 이미지 시안 3장 (OpenAI 이미지 모델)
import base64, sys, traceback
from pathlib import Path
from openai import OpenAI
HERE = Path(__file__).resolve().parent
WORK = HERE.parent.parent
key = (WORK / "GPT_API키.txt").read_text(encoding="utf-8").strip().splitlines()[0].strip()
client = OpenAI(api_key=key)
MODELS = ["gpt-image-2", "gpt-image-1.5", "gpt-image-1"]
only = set(sys.argv[1:])

TEXT = ("Render ALL Korean text exactly and crisply, spelled exactly as given, and add no other text: "
 "company name '우리동네설비' (largest, bold, like a logo), "
 "slogan '막힘·누수·교체, 우리동네설비가 바로 해결합니다', "
 "four service labels each with a simple line icon: '변기 막힘', '싱크대 막힘', '세면대 교체', '수전 교체', "
 "three short badges '24시간 출동', '합리적 비용', '친절 상담', "
 "and a very large phone number '010-8681-6763' (exactly these digits) next to a phone handset icon. ")
COMMON = ("Wide 3:2 landscape header banner image for a Korean local plumbing service company's Naver blog main page, "
 "photorealistic photo combined with clean, professional Korean advertising graphic design, high readability, no watermark. ")
SIANS = {
 "대문_시안1_블루신뢰": "Scene: a bright clean modern Korean apartment bathroom. A friendly Korean plumber in his 30s in a navy work uniform and cap, smiling at the camera with arms crossed, toolbox beside him; behind him a sparkling toilet and washbasin. Design: white and trustworthy blue color scheme, company name and slogan on the left, plumber on the right, four service icons in a row of white rounded cards, phone number white on a bold blue band along the bottom.",
 "대문_시안2_다크오렌지": "Scene: close-up action shots: a Korean plumber's gloved hands using a drain auger on a kitchen sink drain, and installing a new chrome faucet, dramatic lighting. Design: dark charcoal background with vivid orange accent color, very large bold company name at the top center, photos in two rounded frames, service labels as orange circle icons, phone number huge in an orange pill button at the bottom, energetic and urgent feeling.",
 "대문_시안3_민트동네": "Scene: a warm friendly neighborhood feel: a Korean plumber in a green work uniform holding a toolbox at the front door of a Korean apartment, greeting a smiling Korean homeowner, with a small illustrated neighborhood skyline (low houses and apartments) in the background. Design: soft mint and teal color scheme with white rounded cards, cozy and approachable, company name with a small house-and-water-drop icon at top left, phone number in a dark teal rounded bar at the bottom right.",
}

def try_models(fn):
    last = None
    for m in MODELS:
        try:
            return fn(m), m
        except Exception as e:
            last = e
            print("  model", m, "failed:", str(e)[:200])
    raise last

def gen(name, scene):
    prompt = COMMON + scene + " " + TEXT
    def run(m):
        r = client.images.generate(model=m, prompt=prompt, size="1536x1024", quality="high")
        return r.data[0].b64_json
    b64, m = try_models(run)
    (HERE / f"{name}.png").write_bytes(base64.b64decode(b64))
    print("OK", name, m)

for n, s in SIANS.items():
    if only and n not in only: continue
    try: gen(n, s)
    except Exception: traceback.print_exc()
print("DONE")
