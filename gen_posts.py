# -*- coding: utf-8 -*-
"""
지역 + 키워드 + 개수를 입력받아 홍보글(.txt)을 Claude API로 새로 써요.
만든 글은 '네이버자동발행 / [지역] [키워드] 글'  폴더에 저장되고,
원하면 naver_autopost.py 의 POSTS_DIR 를 그 폴더로 바꿔줘요.

    py gen_posts.py
"""
import os
import re
import sys
import json
import random
import threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import anthropic

# =====================================================================
#  설정
# =====================================================================
MODEL = "claude-sonnet-5"     # 더 싸게: "claude-sonnet-5-5" (품질 약간 낮음, 비용 절반)
EFFORT = "low"                # 글쓰기라 low 로 충분 (비용 절약)
WORKERS = 4                   # 동시에 쓰는 글 수 (높을수록 빠름, 너무 높으면 요청 제한에 걸려요)
BUSINESS = "토일케어"          # 마지막 문단에 넣을 업체명 (실행할 때 py gen_posts.py 홈케어 처럼 바꿀 수 있어요)
NAMES = {"homecare": "홈케어", "toilcare": "토일케어"}   # bat 에서 영어로 넘겨서 한글 깨짐 방지
if len(sys.argv) > 1 and sys.argv[1].strip():
    BUSINESS = NAMES.get(sys.argv[1].strip().lower(), sys.argv[1].strip())
DEFAULT_SUFFIX = ""           # 비워 두면 제목 패턴을 글마다 랜덤으로 골라요 (검색 누락 방지)
LENGTH = (650, 950)           # 글 길이(공백 포함 글자 수) 범위. 글마다 이 안에서 랜덤
KEYWORD_MAX = 2               # 본문에 키워드를 그대로 넣는 최대 횟수 (많으면 키워드 남용으로 보여요)
SIMILAR_LIMIT = 0.16          # 같은 묶음의 다른 글과 이만큼 이상 겹치면 다시 써요 (예전 글끼리는 0.12~0.19였어요)
# =====================================================================

BASE = Path(__file__).resolve().parent
KEY_FILE = BASE / "API키.txt"
SAMPLE_FILE = BASE / "예시글.txt"
AUTOPOST = BASE / "naver_autopost.py"

# 글마다 다른 상황을 주려고 랜덤으로 섞어 쓰는 관점들
ANGLES = [
    "이사 직후 새 집", "혼자 사는 원룸·오피스텔", "아이가 있는 집", "어르신이 사는 집",
    "오래된 빌라·구축 아파트", "신축 아파트 입주 초기", "사무실·오피스 공용 화장실",
    "상가·식당 화장실", "학원·병원 등 다중이용시설", "명절·손님 방문 직후",
    "겨울철 한파", "장마철·여름철", "늦은 밤·주말 갑작스러운 막힘", "임대 주택 세입자",
    "셀프로 뚫다가 더 심해진 경우", "반복해서 자주 막히는 경우", "공사·리모델링 후",
    "카페·편의점 등 매장", "고층 아파트", "단독주택·다가구 주택",
]


def ask(prompt, default=""):
    v = input(prompt).strip()
    return v or default


def load_key():
    if os.environ.get("ANTHROPIC_API_KEY"):
        return None  # SDK 가 환경변수에서 읽음
    if KEY_FILE.exists():
        k = KEY_FILE.read_text(encoding="utf-8-sig").strip().splitlines()
        if k and k[0].strip().startswith("sk-") and "여기에" not in k[0]:
            return k[0].strip()
    sys.exit(f"API 키가 없어요. {KEY_FILE.name} 파일 첫 줄에 sk-ant-... 키를 붙여넣고 저장하세요.")


def call(client, system, user, max_tokens=8000):
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        output_config={"effort": EFFORT},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("모델이 작성을 거절했어요")
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def get_dongs(client, region):
    text = call(client,
                "너는 한국 행정구역 전문가야. 요청한 지역에 실제로 있는 동 이름만 JSON 배열로 답해. 다른 말은 쓰지 마.",
                f"'{region}'에 있는 동(행정동 또는 법정동) 이름을 모두 알려줘. "
                f"예: [\"당산동\", \"문래동\"]. 지역 이름은 빼고 동 이름만.",
                max_tokens=2000)
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        return []
    try:
        names = json.loads(m.group())
    except json.JSONDecodeError:
        return []
    out = []
    for n in names:
        n = str(n).strip()
        if n and n not in out and len(n) <= 10:
            out.append(n)
    return out


# ---------------------------------------------------------------------
#  글마다 다르게: 구성 / 도입 / 말투 / 문단 길이 / 마무리 / 소제목 수 / 길이 를 랜덤으로 섞어요.
#  (동네 이름만 바뀐 비슷한 글이 반복되면 네이버가 유사문서로 보고 검색에서 빼요)
# ---------------------------------------------------------------------
STRUCTURES = [
    "문제 상황 → 원인 → 집에서 해볼 수 있는 것 → 전문 작업 → 예방 순서",
    "자주 받는 질문 3~4개에 하나씩 답하는 형식 (각 질문을 소제목으로)",
    "현장에서 자주 보는 사례 하나를 따라가며 설명하는 이야기형 (특정 고객 후기처럼 지어내지 말고 '이런 경우가 많아요' 식으로)",
    "셀프로 해결해도 되는 경우와 바로 업체를 불러야 하는 경우를 비교하는 형식",
    "작업 과정(점검 → 원인 확인 → 작업 → 마무리 확인)을 단계별로 보여주는 형식",
    "막힘을 부르는 생활 습관과 예방법 위주, 막혔을 때 대처는 짧게",
    "비용이 달라지는 요인(막힌 위치, 원인, 장비, 시간대)을 하나씩 풀어 주는 형식",
    "흔한 오해나 잘못 알려진 방법을 하나씩 바로잡는 형식",
    "증상별(소리, 물 빠짐 속도, 냄새, 역류 등)로 원인을 짚어 주는 형식",
    "그 동네 건물 특징 때문에 생기기 쉬운 문제를 중심으로 풀어 가는 형식",
]
INTROS = [
    "독자에게 질문을 던지며 시작해",
    "짧은 한 문장으로 막힌 순간을 바로 묘사하며 시작해",
    "그 동네 생활 모습이나 건물 특징 이야기로 시작해",
    "많은 분들이 하는 실수 하나로 시작해",
    "계절이나 시기 이야기로 시작해",
    "가장 중요한 팁(결론)을 먼저 말하고 시작해",
    "현장에서 자주 듣는 말 한마디로 시작해",
    "의외로 잘 모르는 사실 하나로 시작해",
]
VOICES = [
    "현장 기사님이 직접 설명해 주는 말투",
    "꼼꼼하게 정리해 주는 정보 블로그 말투",
    "이웃에게 알려 주듯 편한 말투",
    "상담 전화에 답해 주듯 차분한 말투",
]
PARAGRAPHS = [
    "한 문단은 한 문장 위주로 짧게",
    "한 문단에 두세 문장씩",
    "짧은 한 문장 문단과 두세 문장 문단을 섞어서",
]
ENDINGS = [
    "핵심을 한 번 더 짧게 짚고 마무리해",
    "예방 팁 하나로 마무리해",
    "언제 연락하면 좋은지 짧게 안내하고 마무리해",
    "독자를 안심시키는 말로 마무리해",
    "다음에 같은 일이 없도록 점검할 것 하나를 알려 주며 마무리해",
]


def make_recipe():
    """이번 글의 구성 레시피 (글마다 새로 뽑아요)"""
    structure = random.choice(STRUCTURES)
    subs = random.randint(3, 4) if "질문" in structure else random.randint(2, 5)
    return {
        "structure": structure,
        "intro": random.choice(INTROS),
        "voice": random.choice(VOICES),
        "paragraph": random.choice(PARAGRAPHS),
        "ending": random.choice(ENDINGS),
        "subs": subs,
        "length": random.randrange(LENGTH[0], LENGTH[1] + 1, 10),
        "kw_times": random.randint(1, KEYWORD_MAX),
    }


def system_prompt():
    return f"""너는 네이버 블로그에 배관(막힘·누수) 정보를 쓰는 작가야. 같은 주제의 글이 여러 개 올라가도
서로 전혀 다른 글처럼 보이게 쓰는 게 가장 중요해. 아래 규칙을 꼭 지켜.

공통 규칙
- 말투는 친근한 ~해요체.
- 문단과 문단 사이에는 빈 줄 하나.
- 소제목은 한 줄로 짧게(20자 이내) 쓰고 앞뒤에 빈 줄. 소제목 끝에 마침표, 물음표, '요/다/죠'를 붙이지 마.
- 마크다운 기호(#, *, -, 번호 목록), 이모지, 따옴표 강조, 제목 줄은 쓰지 마. 본문만 써.
- 물결표(~)는 쓰지 마.
- '추천', '최고', '업체 추천' 같은 광고 문구를 반복하지 마. 정보 글처럼 써.
- 구체적인 금액, 전화번호, 할인, 과장 광고(최저가, 100% 등)는 쓰지 마. 비용은 상황에 따라 달라진다는 식으로만.
- 지역 이름과 그 동네 특징(주거 형태, 상권, 건물 연식 등)을 자연스럽게 녹여. 확실하지 않은 사실은 지어내지 마.
- 실제 고객 이름, 날짜, 후기처럼 꾸민 내용은 지어내지 마.
- 흔한 블로그 상투어('오늘은 ~에 대해 알아볼게요', '많은 분들이 궁금해하시는')로 시작하지 마.
"""


def write_post(client, region, dong, title, keyword, angle, avoid, recipe):
    r = recipe
    user = f"""글 제목(참고용, 본문에 그대로 반복하지 마): {title}
핵심 키워드: {keyword}
지역: {region} {dong}
이번 글의 상황/관점: {angle}

이번 글의 구성
- 구성: {r['structure']}
- 도입: {r['intro']}
- 말투 느낌: {r['voice']}
- 문단 길이: {r['paragraph']}
- 소제목 수: {r['subs']}개 (소제목 문구는 이 글만의 표현으로 새로 지어)
- 마무리: {r['ending']}
- 길이: 공백 포함 약 {r['length']}자

키워드와 업체명
- 핵심 키워드 문구 '{keyword}' 를 본문에 정확히 그대로 {r['kw_times']}번만 넣어. 나머지는 자연스럽게 바꿔 말해.
- 글 마지막 부분에서 '{BUSINESS}' 업체명을 한 번만 자연스럽게 언급해. 다른 업체명은 쓰지 마.
"""
    if avoid:
        user += f"\n이미 같은 묶음에서 쓴 표현이야. 이것과 비슷한 소제목·첫 문장은 쓰지 마:\n{avoid}\n"
    return call(client, system_prompt(), user, max_tokens=3000)


# 제목 패턴 (5번에서 '키워드 뒤 문구'를 비워 두면 글마다 여기서 랜덤). {loc} = 지역 동, {kw} = 키워드
TITLE_PATTERNS = [
    "{loc} {kw} 및 {fix}해결 업체 추천",
    "{loc} {kw}, 먼저 확인할 것들",
    "{loc} {kw} 원인별로 정리했어요",
    "{loc} {kw} 궁금하다면 원인부터 보세요",
    "{loc} {kw} 달라지는 이유",
    "{kw} 알아보는 {loc} 분들께",
    "{kw} 고민될 때 {loc} 작업 순서",
    "{loc} {kw} 셀프로 될 때와 안 될 때",
    "{loc} {kw} 자주 묻는 질문 정리",
    "{loc} {fix} 문제, {kw} 이렇게 정해져요",
]


def make_title(loc, keyword, suffix="", pattern=None):
    if suffix:
        return f"{loc} {keyword} {suffix}".strip()
    fix = "누수" if any(w in keyword for w in ("수전", "누수", "교체")) else "막힘"
    pat = pattern or random.choice(TITLE_PATTERNS)
    return re.sub(r'[\\/:*?"<>|]', "", pat.format(loc=loc, kw=keyword, fix=fix)).strip()


def clean(text):
    text = text.replace("\r\n", "\n").replace("~", "∼")
    lines = []
    for line in text.split("\n"):
        line = re.sub(r"^\s*(#+|\*+|-|\d+\.)\s*", "", line).replace("**", "").strip()
        lines.append(line)
    blocks = [b.strip() for b in re.split(r"\n\s*\n", "\n".join(lines)) if b.strip()]
    return "\r\n\r\n".join(blocks) + "\r\n"


def shingles(text, n=6):
    t = re.sub(r"\s+", "", text)
    return {t[i:i + n] for i in range(max(0, len(t) - n + 1))}


def similarity(a, b):
    """두 글이 얼마나 겹치는지 (0 = 전혀 다름, 1 = 같음)"""
    sa, sb = shingles(a), shingles(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / min(len(sa), len(sb))


def check(text, keyword, title, others=()):
    problems = []
    n = text.count(keyword)
    if n < 1:
        problems.append("키워드 없음")
    elif n > KEYWORD_MAX:
        problems.append(f"키워드 {n}번 (너무 많음)")
    if title != keyword and text.count(title) > 0:
        problems.append("제목 문장을 본문에 반복")
    if text.count(BUSINESS) != 1:
        problems.append(f"업체명 {text.count(BUSINESS)}번")
    for other in NAMES.values():
        if other != BUSINESS and other in text.replace(BUSINESS, ""):
            problems.append(f"다른 업체명({other}) 들어감")
    if len(text) < 500:
        problems.append("너무 짧음")
    for o in others:
        sim = similarity(text, o)
        if sim >= SIMILAR_LIMIT:
            problems.append(f"다른 글과 {sim:.0%} 겹침")
            break
    return problems


class Fatal(Exception):
    pass


_print_lock = threading.Lock()


def say(msg):
    with _print_lock:
        print(msg, flush=True)


def first_lines(text):
    """소제목과 첫 문장 (다음 글이 비슷하게 쓰지 않게 알려 주려고)"""
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    subs = [b for b in blocks if "\n" not in b and len(b) <= 25 and not re.search(r"[.!?]$|[요다죠]$", b)]
    return ([blocks[0][:60]] if blocks else []) + subs


_written = []          # 이번 실행에서 쓴 글 (유사도 비교용)
_written_lock = threading.Lock()


def generate_one(client, region, dong, title, keyword, angle, others=()):
    text = ""
    for attempt in range(3):
        with _written_lock:
            done = list(_written) + list(others)
        avoid = "\n".join(dict.fromkeys(l for t in done[-12:] for l in first_lines(t)))
        try:
            text = clean(write_post(client, region, dong, title, keyword, angle, avoid, make_recipe()))
        except anthropic.AuthenticationError:
            raise Fatal("API 키가 잘못됐어요. API키.txt 를 확인하세요.")
        except anthropic.PermissionDeniedError:
            raise Fatal("API 키 권한이 없어요. 콘솔에서 키를 확인하세요.")
        except anthropic.RateLimitError:
            say(f"  [{title}] 요청이 많아 잠시 막혔어요. 다시 시도해요...")
            continue
        except anthropic.APIStatusError as e:
            if "credit" in str(e).lower() or "billing" in str(e).lower():
                raise Fatal("API 크레딧이 부족해요. console.anthropic.com 에서 충전하세요.")
            say(f"  [{title}] API 오류({e.status_code}), 다시 시도해요...")
            continue
        except anthropic.APIConnectionError:
            say(f"  [{title}] 인터넷 연결 오류, 다시 시도해요...")
            continue
        except RuntimeError as e:
            say(f"  [{title}] {e}")
            continue
        problems = check(text, keyword, title, done)
        if not problems:
            break
        say(f"  [{title}] 다시 쓰는 중 ({', '.join(problems)})")
    if text:
        with _written_lock:
            _written.append(text)
    return text


def recent_posts(out_dir, limit=30):
    """이미 있는 글 (새 글이 이것들과 비슷하지 않게 비교해요)"""
    files = sorted(out_dir.glob("*.txt"), key=lambda p: p.stat().st_mtime)[-limit:]
    out = []
    for p in files:
        try:
            out.append(p.read_text(encoding="utf-8-sig"))
        except UnicodeDecodeError:
            pass
    return out


def generate_many(client, region, items, out_dir):
    """items = [(dong, 제목, 핵심키워드), ...] 를 WORKERS 개씩 동시에 써서 out_dir 에 저장. 만든 개수 반환."""
    angles = random.sample(ANGLES, len(ANGLES))
    jobs = [(d, t, kw, angles[i % len(angles)]) for i, (d, t, kw) in enumerate(items)]
    others = recent_posts(out_dir)
    made = 0
    say(f"\n{len(jobs)}개 작성 시작 (동시에 {WORKERS}개씩)")

    def work(job):
        d, t, kw, ang = job
        text = generate_one(client, region, d, t, kw, ang, others)
        if text:
            (out_dir / f"{t}.txt").write_text(text, encoding="utf-8", newline="")
        return t, text

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futures = [ex.submit(work, j) for j in jobs]
        try:
            for f in futures:
                t, text = f.result()
                if text:
                    made += 1
                    say(f"[{made}/{len(jobs)}] 저장 완료: {t} ({len(text)}자)")
                else:
                    say(f"실패해서 건너뛰어요: {t}")
        except Fatal as e:
            for f in futures:
                f.cancel()
            sys.exit(str(e))
    return made


def set_autopost_dir(folder):
    s = AUTOPOST.read_text(encoding="utf-8")
    s2 = re.sub(r'^POSTS_DIR = .*$', lambda m: f'POSTS_DIR = r"{folder}"', s, count=1, flags=re.M)
    AUTOPOST.write_text(s2, encoding="utf-8")


def main():
    print(f"=== 홍보글 자동 생성 (업체명: {BUSINESS}) ===\n")
    region = ask("지역 (예: 영등포구, 운정, 수원 영통구): ")
    if not region:
        sys.exit("지역을 입력해야 해요.")
    keyword = ask("키워드 (예: 변기뚫는비용, 세면대막힘 비용): ")
    if not keyword:
        sys.exit("키워드를 입력해야 해요.")
    suffix = ask("키워드 뒤 문구 [Enter = 글마다 제목 패턴 랜덤 (추천)]: ", DEFAULT_SUFFIX)
    try:
        count = int(ask("몇 개 만들까요? (숫자): ", "0"))
    except ValueError:
        count = 0
    if count <= 0:
        sys.exit("개수를 숫자로 입력해야 해요.")
    dong_in = ask("동 이름 직접 입력 (쉼표로 구분, Enter = 자동으로 찾기): ")

    key = load_key()
    client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()

    if dong_in:
        dongs = [d.strip() for d in re.split(r"[,，\s]+", dong_in) if d.strip()]
    else:
        print("\n동 목록 찾는 중...")
        dongs = get_dongs(client, region)
        if not dongs:
            sys.exit("동 목록을 못 찾았어요. 동 이름을 직접 입력해 주세요.")
        print(f"찾은 동 {len(dongs)}개: {', '.join(dongs)}")

    out_dir = BASE / (f"{region} {keyword} 글" if BUSINESS == "토일케어" else f"{region} {keyword} 글 ({BUSINESS})")
    out_dir.mkdir(exist_ok=True)
    exists = [f" {p.stem} " for p in out_dir.glob("*.txt")]
    random.shuffle(dongs)
    patterns = random.sample(TITLE_PATTERNS, len(TITLE_PATTERNS))
    todo = []
    for d in dongs:
        if any(f" {d} " in e for e in exists):   # 이 동은 이미 썼어요
            continue
        loc = f"{region} {d}"
        title = make_title(loc, keyword, suffix, patterns[len(todo) % len(patterns)])
        todo.append((d, title, f"{loc} {keyword}"))
    if len(todo) < count:
        print(f"※ 새로 쓸 수 있는 동이 {len(todo)}개뿐이라 {len(todo)}개만 만들어요.")
    todo = todo[:count]

    made = generate_many(client, region, todo, out_dir)

    print(f"\n완료: {made}개 → {out_dir}")
    if made and AUTOPOST.exists():
        if ask("\n자동발행 글 폴더(POSTS_DIR)를 이 폴더로 바꿀까요? (Y/n): ", "y").lower().startswith("y"):
            set_autopost_dir(str(out_dir))
            print("바꿨어요. 이제 3_미리보기.bat → 4_실행.bat 을 실행하면 돼요.")


if __name__ == "__main__":
    main()
