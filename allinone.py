# -*- coding: utf-8 -*-
"""
한 번에: 지역 + 업체명 + 개수 입력 -> 변기/세면대/싱크대/수전 글 생성 -> 바로 블로그 발행

    py allinone.py
"""
import re
import sys
import random
import datetime
from pathlib import Path

import anthropic

import gen_posts as gp
import naver_autopost as ap

# 주제별 (핵심 키워드, 제목 패턴들). {loc} = "[지역] [동]".
# 제목은 글마다 랜덤으로 골라서 매번 달라져요. 본문에는 핵심 키워드만 1~2번 들어가요.
# 사진 폴더를 고르는 단어(변기/세면대/싱크대/수전)는 꼭 넣고, 다른 주제 단어는 섞지 마세요.
# 제목 형식은 모두 "[지역] [동] [주제] [막힘/뚫음/교체/수리 2개] 업체 (추천/비용)" 로 통일했어요.
TOPICS = {
    "변기": ("변기막힘", [
        "{loc} 변기막힘 뚫음 업체 추천",
        "{loc} 변기막힘 뚫음 업체 비용 안내",
        "{loc} 변기 막힘 수리 업체 추천",
        "{loc} 변기 뚫음 및 막힘 수리 업체",
        "{loc} 변기막힘 뚫음 수리 업체 비용",
        "{loc} 변기 막힘 뚫음 전문 업체",
        "{loc} 변기 수리 및 교체 업체 추천",
    ]),
    "세면대": ("세면대막힘", [
        "{loc} 세면대막힘 뚫음 업체 추천",
        "{loc} 세면대막힘 뚫음 업체 비용 안내",
        "{loc} 세면대 막힘 수리 업체 추천",
        "{loc} 세면대 뚫음 및 막힘 수리 업체",
        "{loc} 세면대막힘 뚫음 수리 업체 비용",
        "{loc} 세면대 막힘 뚫음 전문 업체",
        "{loc} 세면대 배수구 수리 및 교체 업체",
    ]),
    "싱크대": ("싱크대막힘", [
        "{loc} 싱크대막힘 뚫음 업체 추천",
        "{loc} 싱크대막힘 뚫음 업체 비용 안내",
        "{loc} 싱크대 막힘 수리 업체 추천",
        "{loc} 싱크대 뚫음 및 막힘 수리 업체",
        "{loc} 싱크대막힘 뚫음 수리 업체 비용",
        "{loc} 싱크대 막힘 뚫음 전문 업체",
        "{loc} 싱크대 배수구 수리 및 교체 업체",
    ]),
    "수전": ("수전교체", [
        "{loc} 수전교체 수리 업체 추천",
        "{loc} 수전교체 수리 업체 비용 안내",
        "{loc} 수전 고장 수리 및 교체 업체",
        "{loc} 수전 누수 수리 교체 업체 추천",
        "{loc} 수전교체 및 수리 전문 업체",
        "{loc} 수도꼭지 수전 교체 수리 업체",
        "{loc} 주방 수전 교체 및 수리 업체 비용",
    ]),
}

# 7번 글 길이 (5/6번보다 약 20% 길게)
LENGTH_7 = (800, 1150)

BASE = Path(__file__).resolve().parent


def main():
    print("=== 글 생성 + 블로그 발행 한 번에 ===\n")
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

    # 업체명 반영
    gp.BUSINESS = biz
    gp.LENGTH = LENGTH_7
    if biz not in gp.NAMES.values():
        gp.NAMES[biz] = biz

    key = gp.load_key()
    client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()

    if dong_in:
        dongs = [d.strip() for d in re.split(r"[,，\s]+", dong_in) if d.strip()]
    else:
        print("\n동 목록 찾는 중...")
        dongs = gp.get_dongs(client, region)
        if not dongs:
            sys.exit("동 목록을 못 찾았어요. 동 이름을 직접 입력해 주세요.")
        print(f"찾은 동 {len(dongs)}개: {', '.join(dongs)}")

    # 1세트 = 동 1개 x 4주제(변기/세면대/싱크대/수전). 이미 발행한 제목은 빼요.
    done = ap.done_titles()
    random.shuffle(dongs)
    plan = []
    sets = 0
    pools = {k: random.sample(v[1], len(v[1])) for k, v in TOPICS.items()}
    used = {k: 0 for k in TOPICS}
    for d in dongs:
        if sets >= count:
            break
        loc = f"{region} {d}"
        items = []
        for word, pool in pools.items():
            # 이 동에서 이 주제로 이미 발행한 글이 있으면 건너뛰어요 (제목 문구가 달라도)
            if any(loc in t and word in t for t in done):
                continue
            title = pool[used[word] % len(pool)].format(loc=loc)
            used[word] += 1
            items.append((d, title, f"{loc} {TOPICS[word][0]}"))
        if not items:
            continue
        plan += items
        sets += 1
    if sets < count:
        print(f"※ 새로 쓸 수 있는 동이 {sets}개뿐이라 {sets}세트만 만들어요.")
    print(f"이번 동: {', '.join(dict.fromkeys(it[0] for it in plan))}")

    stamp = datetime.datetime.now().strftime("%m%d_%H%M")
    out_dir = BASE / f"{region} 글 {stamp} ({biz})"
    out_dir.mkdir(exist_ok=True)

    print(f"\n업체명: {biz} / {len(plan)}개 생성 → {out_dir.name}")
    made = gp.generate_many(client, region, plan, out_dir)

    if not made:
        sys.exit("\n만든 글이 없어서 발행은 건너뛰어요.")

    # 바로 발행 (4번과 같은 설정, 글 폴더만 이번 폴더로)
    print(f"\n=== 글 {made}개 생성 완료. 블로그 발행을 시작해요 (모드: {ap.MODE}) ===")
    print("크롬 창이 끝날 때까지 마우스/키보드를 건드리지 마세요.\n")
    ap.POSTS_DIR = str(out_dir)
    ap.EXTRA_TAGS = [biz]
    ap.TOP_IMAGES = ["2.png"]   # 1.png 다음에 2.png
    ap.END_IMAGES = ["2.png"]   # 글 맨 마지막에 2.png 한 번 더
    # 중간에 멈추면 4_실행.bat 으로 이어서 올릴 수 있게 글 폴더를 바꿔 둬요
    gp.set_autopost_dir(str(out_dir))
    ap.cmd_run()


if __name__ == "__main__":
    main()
