# -*- coding: utf-8 -*-
"""
7번(allinone.py)과 같은 흐름인데 글은 OpenAI GPT 로 써요.
지역 + 업체명 + 개수 입력 -> 변기/세면대/싱크대/수전 글 생성 -> 바로 블로그 발행

    py allinone_gpt.py
    
API 키는 같은 폴더의 'GPT_API키.txt' 첫 줄에 넣어 두세요 (git 에는 안 올라가요).
환경변수 OPENAI_API_KEY 가 있으면 그걸 먼저 써요.

7번과 다른 점
- 글/동 목록/제목을 GPT 로 만들어요.
- 제목을 훨씬 다양하게 만들고, 모든 제목에 '업체' 가 꼭 들어가요.
"""
import os
import re
import sys
import json
import time
import random
import datetime
from pathlib import Path

import openai

import gen_posts as gp
import dong_lookup
import naver_autopost as ap

# =====================================================================
#  설정
# =====================================================================
# 쓸 GPT 모델. GPT_API키.txt 에 'MODEL=gpt-5-mini' 처럼 한 줄 넣어도 바꿀 수 있어요.
MODEL = "gpt-5"
# 위 모델을 못 쓰는 키면 차례대로 이 모델들로 바꿔서 시도해요.
FALLBACK_MODELS = ["gpt-5-mini", "gpt-4.1", "gpt-4o"]
REASONING = "low"         # gpt-5 계열 생각 정도 (low = 빠르고 저렴)
FLEX = True               # Flex 처리 (같은 모델 50% 할인, 대신 조금 느려요). 붐벼서 안 되면 일반 요금으로 자동 전환
TITLE_MODE = "gpt"        # "gpt" = GPT 가 제목도 지어요 (실패하면 아래 패턴), "pattern" = 패턴만
LENGTH_9 = (800, 1150)    # 글 길이 (7번과 같음)
TITLE_MAX = 40            # 제목 최대 글자 수
# =====================================================================

BASE = Path(__file__).resolve().parent
KEY_FILE = BASE / "GPT_API키.txt"

# 주제별: 핵심 키워드, 제목에 쓸 주제 표현들, 작업 표현들.
# 주제 표현에는 사진 폴더를 고르는 단어(변기/세면대/싱크대/수전)가 꼭 들어가요.
TOPICS = {
    "변기": {
        "keyword": "변기막힘",
        "subj": ["변기막힘", "변기 막힘", "막힌 변기", "변기 물 안 내려감", "변기 역류", "변기"],
        "act": ["뚫음", "뚫는", "수리", "해결", "출장 뚫음", "막힘 해결"],
    },
    "세면대": {
        "keyword": "세면대막힘",
        "subj": ["세면대막힘", "세면대 막힘", "세면대 물 안 빠짐", "세면대 배수구", "막힌 세면대", "세면대"],
        "act": ["뚫음", "뚫는", "수리", "해결", "배수 수리", "막힘 해결"],
    },
    "싱크대": {
        "keyword": "싱크대막힘",
        "subj": ["싱크대막힘", "싱크대 막힘", "싱크대 역류", "싱크대 물 안 빠짐", "주방 싱크대 배수구", "싱크대"],
        "act": ["뚫음", "뚫는", "수리", "해결", "배관 청소", "막힘 해결"],
    },
    "수전": {
        "keyword": "수전교체",
        "subj": ["수전교체", "수전 교체", "수전 고장", "수전 누수", "주방 수전", "욕실 수전", "수도꼭지 수전"],
        "act": ["교체", "수리", "교체 수리", "누수 수리", "설치", "출장 교체"],
    },
}

# 제목 패턴. {loc} = "[지역] [동]", {subj} = 주제 표현, {act} = 작업 표현. 모두 '업체' 포함.
# (파일 이름이 되기 때문에 ? : / 같은 문자는 쓰지 않아요)
TITLE_PATTERNS = [
    "{loc} {subj} {act} 업체 추천",
    "{loc} {subj} {act} 업체 비용 안내",
    "{loc} {subj} {act} 전문 업체",
    "{loc} {subj} {act} 업체 부르기 전 확인할 것",
    "{loc} {subj}, {act} 업체 고르는 기준",
    "{loc} {subj} 셀프로 안 될 때 {act} 업체",
    "{loc} {subj} {act} 업체 작업 순서 정리",
    "{loc} {subj} 원인부터 {act} 업체 작업까지",
    "{loc} {subj} {act} 업체 비용이 달라지는 이유",
    "{loc} {subj} {act} 업체 자주 묻는 질문",
    "{loc} {subj} 반복될 때 {act} 업체 점검",
    "{loc} {subj} 급할 때 {act} 업체 찾는 법",
    "{loc} 집에서 {subj} 생겼다면 {act} 업체",
    "{loc} 주말 {subj} {act} 출장 업체",
    "{loc} {subj} {act} 업체 부르면 이렇게 진행돼요",
    "{subj} {act} 업체 찾는 {loc} 분들께",
    "{loc} 아파트 {subj} {act} 업체 이야기",
    "{loc} 빌라 {subj} {act} 업체 정리",
    "{loc} 상가 {subj} {act} 업체 안내",
    "{loc} {subj} {act} 업체, 이것만 알아두세요",
]

BAD_CHARS = r'[\\/:*?"<>|~]'


# ---------------------------------------------------------------------
#  OpenAI 호출 (gen_posts.call 을 이걸로 바꿔 끼워서 7번 로직을 그대로 써요)
# ---------------------------------------------------------------------
def load_key_and_model():
    global MODEL
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if KEY_FILE.exists():
        for line in KEY_FILE.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.upper().startswith("MODEL="):
                MODEL = (line.split("=", 1)[1].split() or [MODEL])[0]
            elif line.upper().startswith("OPENAI_API_KEY="):
                key = key or line.split("=", 1)[1].strip()
            elif line.startswith("sk-") and not key:
                key = line
    if not key or "여기에" in key:
        sys.exit(f"GPT API 키가 없어요. {KEY_FILE.name} 파일 첫 줄에 sk-... 키를 붙여넣고 저장하세요.")
    return key


_model_state = {"model": None, "no_reasoning": set(), "no_flex": set()}


def _create(client, model, system, user, max_tokens):
    kwargs = dict(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    reasoning = model.startswith(("gpt-5", "o")) and model not in _model_state["no_reasoning"]
    if reasoning:
        kwargs["reasoning_effort"] = REASONING
        kwargs["max_completion_tokens"] = max_tokens + 4000   # 생각하는 토큰 몫
    else:
        kwargs["max_completion_tokens"] = max_tokens
    flex = FLEX and model.startswith(("gpt-5", "o3", "o4")) and model not in _model_state["no_flex"]
    if flex:
        kwargs["service_tier"] = "flex"
        kwargs["timeout"] = 900   # flex 는 느릴 수 있어서 넉넉히
    try:
        return client.chat.completions.create(**kwargs)
    except openai.BadRequestError as e:
        msg = str(e).lower()
        if flex and ("service_tier" in msg or "flex" in msg):
            _model_state["no_flex"].add(model)   # 이 모델은 flex 안 됨 -> 일반 요금
            return _create(client, model, system, user, max_tokens)
        if reasoning and "reasoning" in msg:
            _model_state["no_reasoning"].add(model)
            return _create(client, model, system, user, max_tokens)
        raise
    except openai.RateLimitError as e:
        msg = str(e).lower()
        if flex and "quota" not in msg and "billing" not in msg:
            # flex 자리가 없을 때 -> 이번 요청만 일반 요금으로
            kwargs.pop("service_tier", None)
            kwargs.pop("timeout", None)
            return client.chat.completions.create(**kwargs)
        raise


def gpt_call(client, system, user, max_tokens=8000):
    """gen_posts.call 대신 쓰는 함수. 실패하면 RuntimeError(다시 시도) 또는 gp.Fatal(중단)."""
    models = [_model_state["model"]] if _model_state["model"] else [MODEL] + [m for m in FALLBACK_MODELS if m != MODEL]
    last = None
    for model in models:
        for attempt in range(4):
            try:
                resp = _create(client, model, system, user, max_tokens)
            except openai.AuthenticationError:
                raise gp.Fatal(f"GPT API 키가 잘못됐어요. {KEY_FILE.name} 을 확인하세요.")
            except openai.PermissionDeniedError as e:
                last = e
                break   # 이 모델 권한 없음 -> 다음 모델
            except openai.NotFoundError as e:
                last = e
                break   # 이 모델 없음 -> 다음 모델
            except openai.RateLimitError as e:
                msg = str(e).lower()
                if "quota" in msg or "billing" in msg:
                    raise gp.Fatal("GPT API 크레딧(사용 한도)이 부족해요. platform.openai.com 에서 결제/한도를 확인하세요.")
                last = e
                time.sleep(5 * (attempt + 1))
                continue
            except (openai.APIConnectionError, openai.APITimeoutError) as e:
                last = e
                time.sleep(3 * (attempt + 1))
                continue
            except openai.APIStatusError as e:
                last = e
                time.sleep(3 * (attempt + 1))
                continue
            if _model_state["model"] != model:
                _model_state["model"] = model
                gp.say(f"(사용 모델: {model})")
            choice = resp.choices[0]
            text = (choice.message.content or "").strip()
            if getattr(choice.message, "refusal", None):
                raise RuntimeError("모델이 작성을 거절했어요")
            if not text:
                raise RuntimeError("빈 답이 왔어요 (길이 제한)")
            return text
    raise RuntimeError(f"GPT 호출 실패: {last}")


# ---------------------------------------------------------------------
#  제목
# ---------------------------------------------------------------------
def title_ok(title, loc, word, used):
    if not title or "업체" not in title or loc not in title or word not in title:
        return False
    if any(w in title for w in TOPICS if w != word):
        return False
    if len(title) > TITLE_MAX or re.search(BAD_CHARS, title):
        return False
    return title not in used


def pattern_title(loc, word, used):
    t = TOPICS[word]
    for _ in range(200):
        title = random.choice(TITLE_PATTERNS).format(loc=loc, subj=random.choice(t["subj"]), act=random.choice(t["act"]))
        title = re.sub(r"\s+", " ", re.sub(BAD_CHARS, "", title)).strip()
        if title_ok(title, loc, word, used):
            return title
    return f"{loc} {t['keyword']} {random.choice(t['act'])} 업체 {len(used) + 1}"


def gpt_titles(client, jobs):
    """jobs = [(loc, word), ...] -> GPT 가 지은 제목 목록 (못 지으면 빈 문자열)"""
    lines = "\n".join(f"{i + 1}. 지역: {loc} / 주제: {TOPICS[w]['keyword']}" for i, (loc, w) in enumerate(jobs))
    system = "너는 네이버 블로그 제목을 짓는 카피라이터야. JSON 배열만 답해."
    user = f"""아래 각 줄마다 블로그 글 제목을 하나씩 지어줘. 줄 순서대로 JSON 문자열 배열로만 답해.

규칙
- 모든 제목에 '업체' 라는 단어를 꼭 넣어.
- 줄에 적힌 지역(예: '파주 운정 야당동')을 띄어쓰기까지 그대로 넣어.
- 주제 단어(변기, 세면대, 싱크대, 수전 중 그 줄의 것)를 꼭 넣고, 다른 주제 단어는 넣지 마.
- {TITLE_MAX}자 이내. 물음표, 따옴표, 이모지, 물결표, 슬래시, 콜론은 쓰지 마.
- 제목끼리 문장 구조와 표현이 최대한 겹치지 않게 다양하게. 정보형, 상황형, 비교형, 질문형(물음표 없이), 체크리스트형 등을 섞어.
- '추천', '비용' 같은 단어는 일부 제목에만. 최저가, 100%, 1등 같은 과장 표현은 쓰지 마.

{lines}"""
    try:
        text = gpt_call(client, system, user, max_tokens=3000)
        m = re.search(r"\[.*\]", text, re.S)
        arr = json.loads(m.group()) if m else []
    except (RuntimeError, json.JSONDecodeError):
        return [""] * len(jobs)
    arr = [re.sub(r"\s+", " ", str(x)).strip() for x in arr]
    return (arr + [""] * len(jobs))[:len(jobs)]


def make_titles(client, jobs, done):
    used = set(done)
    titles = gpt_titles(client, jobs) if TITLE_MODE == "gpt" else [""] * len(jobs)
    out, from_gpt = [], 0
    for (loc, word), t in zip(jobs, titles):
        if title_ok(t, loc, word, used):
            from_gpt += 1
        else:
            t = pattern_title(loc, word, used)
        used.add(t)
        out.append(t)
    if TITLE_MODE == "gpt" and from_gpt < len(jobs):
        print(f"(제목 {len(jobs)}개 중 {len(jobs) - from_gpt}개는 규칙에 안 맞아서 패턴 제목으로 바꿨어요)")
    return out


# ---------------------------------------------------------------------
def main():
    print("=== [GPT] 글 생성 + 블로그 발행 한 번에 ===\n")
    key = load_key_and_model()
    region = gp.ask("지역 (예: 영등포구, 운정, 일산): ")
    if not region:
        sys.exit("지역을 입력해야 해요.")
    biz = gp.ask("업체명 [Enter = 토일케어]: ", "토일케어")
    try:
        count = int(gp.ask("몇 세트 만들까요? (1 = 변기/세면대/싱크대/수전 각 1개씩 총 4개): ", "0"))
    except ValueError:
        count = 0
    if count <= 0:
        sys.exit("개수를 숫자로 입력해야 해요.")
    dong_in = gp.ask("동 이름 직접 입력 (쉼표로 구분, Enter = 자동으로 찾기): ")

    # 7번 로직을 GPT 로: gen_posts 의 API 호출만 바꿔 끼워요
    gp.call = gpt_call
    gp.BUSINESS = biz
    gp.LENGTH = LENGTH_9
    if biz not in gp.NAMES.values():
        gp.NAMES[biz] = biz
    client = openai.OpenAI(api_key=key, timeout=180, max_retries=1)

    try:
        if dong_in:
            dongs = [d.strip() for d in re.split(r"[,，\s]+", dong_in) if d.strip()]
        else:
            print("\n동 목록 찾는 중...")
            # 공식 법정동 목록에서 찾아요. 목록에 없는 지역일 때만 예전처럼 AI 에게 물어봐요.
            dongs = dong_lookup.find_dongs(region)
            if not dongs:
                print("(법정동 목록에서 못 찾아서 AI 에게 물어봐요)")
                dongs = gp.get_dongs(client, region)
            if not dongs:
                sys.exit("동 목록을 못 찾았어요. 동 이름을 직접 입력해 주세요.")
            print(f"찾은 동 {len(dongs)}개: {', '.join(dongs)}")

        # 1세트 = 동 1개 x 4주제. 이 동에서 이 주제로 이미 발행한 글이 있으면 빼요.
        done = ap.done_titles()
        random.shuffle(dongs)
        jobs, sets = [], 0
        for d in dongs:
            if sets >= count:
                break
            loc = f"{region} {d}"
            items = [(d, loc, w) for w in TOPICS if not any(loc in t and w in t for t in done)]
            if not items:
                continue
            jobs += items
            sets += 1
        if sets < count:
            print(f"※ 새로 쓸 수 있는 동이 {sets}개뿐이라 {sets}세트만 만들어요.")
        if not jobs:
            sys.exit("새로 쓸 글이 없어요.")
        print(f"이번 동: {', '.join(dict.fromkeys(j[0] for j in jobs))}")

        print("\n제목 짓는 중...")
        titles = make_titles(client, [(loc, w) for _, loc, w in jobs], done)
        plan = [(d, t, f"{loc} {TOPICS[w]['keyword']}") for (d, loc, w), t in zip(jobs, titles)]
        for t in titles:
            print(f"  - {t}")
    except (gp.Fatal, RuntimeError) as e:
        sys.exit(str(e))

    stamp = datetime.datetime.now().strftime("%m%d_%H%M")
    out_dir = BASE / f"{region} 글 {stamp} ({biz}) GPT"
    out_dir.mkdir(exist_ok=True)

    print(f"\n업체명: {biz} / {len(plan)}개 생성 → {out_dir.name}")
    made = gp.generate_many(client, region, plan, out_dir)

    if not made:
        sys.exit("\n만든 글이 없어서 발행은 건너뛰어요.")

    # 바로 발행 (7번과 같은 설정)
    print(f"\n=== 글 {made}개 생성 완료. 블로그 발행을 시작해요 (모드: {ap.MODE}) ===")
    print("크롬 창이 끝날 때까지 마우스/키보드를 건드리지 마세요.\n")
    ap.POSTS_DIR = str(out_dir)
    ap.EXTRA_TAGS = [biz]
    ap.TOP_IMAGES = ["2.png"]
    ap.END_IMAGES = ["2.png"]
    gp.set_autopost_dir(str(out_dir))
    ap.cmd_run()


if __name__ == "__main__":
    main()
