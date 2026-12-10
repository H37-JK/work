# -*- coding: utf-8 -*-
"""
지역 이름 -> 동(법정동) 목록을 공식 자료에서 찾아요. AI 를 쓰지 않아서 매번 같은 결과가 나와요.

- 법정동목록.txt    : 행정표준코드관리시스템 법정동 전체 (동/읍/면)
- 행정동_법정동.txt : 행정안전부 행정동 -> 법정동 대응표

예)
  '김포', '파주', '서울 서대문구', '일산', '수원 영통구'  -> 그 시/구의 법정동 전체
  '파주 운정', '운정', '화성 동탄'                        -> 운정1~6동(행정동)이 관할하는 법정동 전체
  '파주 야당동'                                           -> 야당동 하나
"""
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA_FILE = BASE / "법정동목록.txt"
MAP_FILE = BASE / "행정동_법정동.txt"

_SUFFIX = re.compile(r"(특별자치시|특별자치도|통합특별시|특별시|광역시|도|시|군|구)$")


def _short(name):
    s = _SUFFIX.sub("", name)
    return s if len(s) >= 2 else name


def _lines(path):
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.strip() and not line.startswith("#"):
            yield line.split("\t")


def load_rows():
    """법정동: [{'admin': ['경기도', '파주시'], 'dong': '야당동'}, ...]"""
    rows = []
    for code, name in _lines(DATA_FILE):
        parts = name.split()
        rows.append({"admin": parts[:-1], "dong": parts[-1]})
    return rows


def load_hmap():
    """행정동: [{'admin': ['경기도', '파주시'], 'hdong': '운정1동', 'dongs': [...]}, ...]"""
    if not MAP_FILE.exists():
        return []
    return [{"admin": a.split(), "hdong": h, "dongs": b.split(",")} for a, h, b in _lines(MAP_FILE)]


def _admin_match(token, admin):
    """token 이 시도/시/군/구 이름과 맞는지 ('파주'->파주시, '일산'->일산동구/일산서구, '서울'->서울특별시)"""
    for i, a in enumerate(admin):
        if token == a or token == _short(a):
            return True
        if len(token) >= 2 and a.startswith(token) and (i == 0 or a[-1] in "구시군"):
            return True
    return False


def _hdong_match(token, hdong):
    """'운정' -> 운정1동~운정6동, '동탄' -> 동탄1동~, '장기동' -> 장기동"""
    t = token[:-1] if token.endswith("동") and len(token) > 2 else token
    return hdong == token or re.fullmatch(re.escape(t) + r"\d*동", hdong) is not None


def _dong_match(token, dong):
    return token == dong or dong == token + "동"


def find_dongs(region, say=print):
    """region 의 법정동 이름 목록. 못 찾으면 빈 목록."""
    rows, hmap = load_rows(), load_hmap()
    cand = rows          # 아직 걸러지지 않은 법정동
    narrowed = False
    unknown = []
    for tok in re.sub(r"\s+", " ", region).strip().split():
        m = [r for r in cand if _admin_match(tok, r["admin"])]
        if not m:
            # 생활권/행정동 이름: 그 이름의 행정동들이 관할하는 법정동
            city = {a for r in cand for a in r["admin"]} if narrowed else None
            hits = [h for h in hmap if _hdong_match(tok, h["hdong"])
                    and (city is None or any(a in city for a in h["admin"]))]
            if hits:
                keep = {(h["admin"][1] if len(h["admin"]) > 1 else h["admin"][0], d) for h in hits for d in h["dongs"]}
                m = [r for r in cand if any(c in r["admin"] and r["dong"] == d for c, d in keep)]
                if m:
                    say(f"('{tok}' = 행정동 {', '.join(h['hdong'] for h in hits)})")
        if not m:
            m = [r for r in cand if _dong_match(tok, r["dong"])]
        if m:
            cand, narrowed = m, True
        else:
            unknown.append(tok)
    if not narrowed:
        return []
    if unknown:
        say(f"(공식 목록에 없는 말이라 무시했어요: {', '.join(unknown)})")
    areas = sorted({" ".join(r["admin"]) for r in cand})
    say(f"(찾은 곳: {', '.join(areas[:4])}{' 외' if len(areas) > 4 else ''})")
    return list(dict.fromkeys(r["dong"] for r in cand))
