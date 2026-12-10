# 분리스캔 AI 부분: YOLO/Gemini 사진 분석 + Gemini 챗봇 + 헷갈림 규칙 사전(rules.json)
# .env 에 GEMINI_API_KEY 가 없거나 모든 모델이 실패하면 데모 응답으로 동작해요.
import json
import os
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
load_dotenv(HERE / ".env")

API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
# 학습한 best.pt를 app.py와 같은 폴더에 두고 GitHub 배포에도 포함하세요(큰 파일은 Git LFS 사용).
# 다른 위치에 둘 경우 .env 또는 배포 환경 변수에 YOLO_MODEL_PATH를 지정하세요.
YOLO_MODEL_PATH = Path(os.getenv("YOLO_MODEL_PATH", HERE / "best.pt")).expanduser().resolve()
if not YOLO_MODEL_PATH.is_absolute():
    YOLO_MODEL_PATH = HERE / YOLO_MODEL_PATH

YOLO_CONFIDENCE = float(os.getenv("YOLO_CONFIDENCE", "0.25"))
YOLO_IMAGE_SIZE = 640

# data.yaml의 29개 학습 라벨을 rules.json의 일반 재질 규칙 또는 기존 품목 규칙에 연결합니다.
# 라벨 이름은 data.yaml과 정확히 같아야 하고, 오른쪽 값은 rules.json의 id여야 합니다.
YOLO_CLASS_TO_ITEM_ID = {
    "종이": "material_paper",
    "종이팩": "milk_carton",
    "종이컵": "material_paper_cup",
    "캔류": "material_can",
    "재사용 유리(소주병 + 맥주병)": "soju_bottle",
    "갈색 유리": "material_glass_bottle",
    "녹색 유리": "material_glass_bottle",
    "백색 유리": "material_glass_bottle",
    "기타 유리": "material_other_glass",
    "페트": "material_pet",
    "플라스틱": "material_plastic",
    "비닐": "material_vinyl",
    "종이 + 이물질": "material_paper_dirty",
    "종이컵 + 이물질": "material_paper_cup_dirty",
    "캔 + 이물질": "material_can_dirty",
    "기타유리 + 이물질": "material_other_glass_dirty",
    "페트 + 이물질 + 다중포장재": "material_pet_dirty_multi",
    "페트 + 이물질": "material_pet_dirty",
    "플라스틱 + 이물질": "material_plastic_dirty",
    "비닐 + 이물질": "material_vinyl_dirty",
    "재사용 유리(소주병 + 맥주병) + 다중포장재": "material_glass_multi",
    "갈색 유리 + 다중포장재": "material_glass_multi",
    "녹색 유리 + 다중포장재": "material_glass_multi",
    "백색 유리 + 다중포장재": "material_glass_multi",
    "페트 + 다중포장재": "material_pet_multi",
    "흰색 스티로폼": "styrofoam_clean",
    "컬러 스티로폼": "material_colored_styrofoam",
    "스티로폼 + 이물질": "material_styrofoam_dirty",
    "건전지": "battery",
}
# 붐비면(503 등) 다음 모델로 자동 전환. .env 의 GEMINI_MODEL 이 있으면 맨 앞에.
MODELS = list(dict.fromkeys(m for m in [os.getenv("GEMINI_MODEL"), "gemini-3.8-flash",
                                         "gemini-3.6-flash", "gemini-3.5-flash-lite"] if m))

RULES = json.loads((HERE / "rules.json").read_text(encoding="utf-8"))
BY_ID = {r["id"]: r for r in RULES}
CATALOG = "\n".join(f'- {r["id"]}: {r["name"]} (예: {", ".join(r["aliases"])})' for r in RULES)

_client = None
_yolo_model = None


def ai_ready():
    return bool(API_KEY)


def _get_client():
    global _client
    if _client is None:
        from google import genai
        from google.genai import types
        _client = genai.Client(api_key=API_KEY, http_options=types.HttpOptions(
            timeout=20_000,  # 20초 넘으면 다음 모델로
            retry_options=types.HttpRetryOptions(attempts=1)))  # 자동 재시도 끄기
    return _client


def _item_id_from_yolo_label(class_name):
    """Map a checkpoint class to a known disposal rule without guessing."""
    mapped_id = YOLO_CLASS_TO_ITEM_ID.get(class_name)
    if mapped_id:
        if mapped_id not in BY_ID:
            raise ValueError(f"Unknown rules.json id in YOLO_CLASS_TO_ITEM_ID: {mapped_id}")
        return mapped_id

    def normalize_label(value):
        return "".join(ch.casefold() for ch in str(value) if ch.isalnum())

    target = normalize_label(class_name)
    for rule in RULES:
        labels = [rule["id"], rule["name"], *rule.get("aliases", [])]
        if target and target in {normalize_label(label) for label in labels}:
            return rule["id"]
    return None


def load_yolo_model():
    """학습된 best.pt를 한 번만 로딩"""
    global _yolo_model

    if _yolo_model is not None:
        return _yolo_model

    if not YOLO_MODEL_PATH.is_file():
        raise FileNotFoundError(
            f"YOLO 모델을 찾을 수 없습니다: {YOLO_MODEL_PATH}"
        )

    from ultralytics import YOLO

    _yolo_model = YOLO(str(YOLO_MODEL_PATH))

    print("[YOLO] 모델 로딩 완료")
    print("[YOLO] Task:", _yolo_model.task)
    print("[YOLO] Classes:", _yolo_model.names)

    return _yolo_model


def _predict_yolo(img_bytes):
    """사진에서 가장 신뢰도가 높은 객체를 감지"""

    from io import BytesIO
    from PIL import Image

    model = load_yolo_model()

    with Image.open(BytesIO(img_bytes)) as source:
        image = source.convert("RGB")

    results = model.predict(
        source=image,
        imgsz=YOLO_IMAGE_SIZE,
        conf=YOLO_CONFIDENCE,
        verbose=False
    )

    if not results:
        return None

    result = results[0]

    # Detection 모델
    if result.boxes is None or len(result.boxes) == 0:
        return None

    # 가장 높은 confidence 객체 선택
    best_index = int(result.boxes.conf.argmax().item())

    class_id = int(result.boxes.cls[best_index].item())
    confidence = float(result.boxes.conf[best_index].item())

    names = result.names

    if isinstance(names, dict):
        class_name = str(names[class_id])
    else:
        class_name = str(names[class_id])

    # 감지된 객체의 바운딩 박스
    xyxy = result.boxes.xyxy[best_index].tolist()

    return {
        "class_id": class_id,
        "class_name": class_name,
        "confidence": confidence,
        "bbox": xyxy,
        "item_id": _item_id_from_yolo_label(class_name)
    }


def _yolo_analysis(prediction, why=None):
    item_id = prediction["item_id"] or "unknown"
    rule = BY_ID.get(item_id)
    class_name = prediction["class_name"]
    return {
        "item_id": item_id,
        "item_name": rule["name"] if rule else class_name,
        "state": "오염 상태는 별도 분석이 필요해요",
        "contamination": "판단 어려움",
        "contamination_score": 0,
        "confidence": prediction["confidence"],
        "verdict_if_unknown": (
            f"YOLO 모델이 '{class_name}'로 인식했어요. 이 학습 라벨을 rules.json 품목 ID에 연결해 주세요."
            if not rule else None
        ),
        "yolo_class": class_name,
        "yolo_confidence": prediction["confidence"],
        "yolo_fallback": True,
        "why": why or "GEMINI_API_KEY 없음",
    }


FAST_MODELS = list(dict.fromkeys([m for m in [os.getenv("GEMINI_MODEL")] if m] + ["gemini-3.5-flash-lite"] + MODELS))


def _generate(contents, config, fast=False):
    """모델 목록을 차례로 시도. (응답 텍스트, 사용한 모델) 반환. fast=True 면 가벼운 모델부터(라이브용)"""
    last = None
    for model in (FAST_MODELS if fast else MODELS):
        try:
            res = _get_client().models.generate_content(model=model, contents=contents, config=config)
            return res.text, model
        except Exception as e:  # 붐빔·시간초과·모델 없음 → 다음 모델
            print(f"[분리스캔] {model} 실패 → 다음 모델:", str(e)[:120])
            last = e
    raise last


# ───────────────────────── 사진 분석 ─────────────────────────
SCHEMA = {
    "type": "object",
    "properties": {
        "item_id": {"type": "string", "enum": list(BY_ID) + ["unknown"]},
        "item_name": {"type": "string", "description": "사진 속 물건 이름(한국어, 짧게)"},
        "state": {"type": "string", "description": "오염·코팅·파손 등 상태(한국어, 짧은 구절)"},
        "contamination": {"type": "string", "enum": ["깨끗함", "착색만", "잔여물 있음", "판단 어려움"]},
        "contamination_score": {"type": "integer", "enum": [0, 50, 100],
                                "description": "0=깨끗, 50=조금 묻음(헹구면 지워질 수준), 100=심하게 묻음"},
        "confidence": {"type": "number", "description": "0~1"},
        "verdict_if_unknown": {"type": "string",
                               "description": "item_id가 unknown일 때만: 한국 분리배출 기준 배출법 한 문장"},
    },
    "required": ["item_id", "item_name", "state", "contamination", "contamination_score", "confidence"],
}

PROMPT = f"""너는 한국 분리배출 도우미야. 사진 속 쓰레기를 보고
1) 무슨 물건인지, 2) 음식물·기름 오염, 코팅, 파손 같은 상태를 판단해.
contamination은 이렇게 골라:
- 깨끗함: 음식물·기름·색 자국이 없음
- 착색만: 이미 씻은 듯 표면은 깨끗한데 양념 색(빨강·노랑)만 플라스틱에 배어 있음
- 잔여물 있음: 음식 찌꺼기, 양념 덩어리, 기름 광택·기름막이 보임
- 판단 어려움: 사진만으로 착색인지 잔여물인지 구분이 안 됨
아래 목록 중 가장 맞는 item_id를 골라. 목록에 없거나 확실하지 않으면 "unknown"으로 하고 verdict_if_unknown을 채워.
{CATALOG}"""

DEMO_ANALYSIS = {
    "item_id": "delivery_plastic", "item_name": "배달 플라스틱 용기", "state": "빨간 양념 묻음",
    "contamination": "잔여물 있음", "contamination_score": 50, "confidence": 0.9,
}


def analyze_image(img_bytes, mime="image/jpeg", fast=False):
    """Analyze the item with best.pt when available and use Gemini for condition details."""
    yolo_prediction = None
    yolo_error = None
    if YOLO_MODEL_PATH.is_file():
        try:
            yolo_prediction = _predict_yolo(img_bytes)
        except Exception as e:
            yolo_error = str(e)[:160]
            print(f"[분리스캔] YOLO 모델 분석 실패:", str(e)[:160])

    if not ai_ready():
        print("[분리스캔] 데모 분석", "(라이브)" if fast else "")
        if yolo_prediction:
            return _yolo_analysis(yolo_prediction)
        reason = "GEMINI_API_KEY 없음"
        if yolo_error:
            reason += f" · YOLO 분석 실패: {yolo_error}"
        return {**DEMO_ANALYSIS, "demo": True, "why": reason}

    from google.genai import types
    prompt = PROMPT
    if yolo_prediction:
        prompt += (
            f"\nYOLO 감지 결과: {yolo_prediction['class_name']}"
            f"\n신뢰도: {yolo_prediction['confidence']:.2f}"
            "\n물체 종류는 YOLO 결과를 참고하고 "
            "오염 상태는 사진을 보고 판단해 주세요."
        )
    try:
        text, model = _generate(
            [types.Part.from_bytes(data=img_bytes, mime_type=mime), prompt],
            {"response_mime_type": "application/json", "response_json_schema": SCHEMA,
             "thinking_config": {"thinking_level": "low"}}, fast=fast)
        g = json.loads(text)
        g["model"] = model
        if yolo_error:
            g["yolo_error"] = yolo_error
        if yolo_prediction:
            g["yolo_class"] = yolo_prediction["class_name"]
            g["yolo_confidence"] = yolo_prediction["confidence"]
            # Use the trained model's class for item identity only when it maps unambiguously
            # to a rule; Gemini continues to judge contamination and state.
            if yolo_prediction["item_id"]:
                g["item_id"] = yolo_prediction["item_id"]
                g["item_name"] = BY_ID[yolo_prediction["item_id"]]["name"]
                g["confidence"] = yolo_prediction["confidence"]
        return g
    except Exception as e:
        if yolo_prediction:
            return _yolo_analysis(yolo_prediction, why=f"Gemini 분석 실패: {str(e)[:80]}")
        reason = f"Gemini 오류: {str(e)[:80]}"
        if yolo_error:
            reason += f" · YOLO 분석 실패: {yolo_error}"
        return {**DEMO_ANALYSIS, "demo": True, "why": reason}


def resolve_rule(g):
    """분석 결과 + 규칙 사전 → 판정. 반환: verdict, question, if_yes, if_no, source, note"""
    rule = BY_ID.get(g.get("item_id"))
    if not rule:
        return {"verdict": g.get("verdict_if_unknown") or "규칙 사전에 없는 물건이에요. 제보해 주시면 추가할게요!",
                "source": "AI 판단(규칙 사전 밖)"}
    out = {"source": rule.get("source", "")}
    if "states" in rule:  # 오염 상태에 따라 안내가 갈리는 품목
        st_rule = rule["states"].get(g.get("contamination")) or rule["states"]["판단 어려움"]
        rule = {**rule, **st_rule}
        out["note"] = rule.get("note")
    if "question" in rule:
        out.update(verdict="아래 질문에 답하면 알려드릴게요",
                   question=rule["question"], if_yes=rule["if_yes"], if_no=rule["if_no"])
    else:
        out["verdict"] = rule.get("answer", "")
    return out


# ───────────────────────── 분리스걸 챗봇 ─────────────────────────
RULE_TEXT = "\n".join(
    f'- {r["name"]}: ' + (r.get("answer") or " / ".join(
        f'{k}: {v.get("answer") or (v.get("question", "") + " 예→" + v.get("if_yes", "") + " 아니요→" + v.get("if_no", ""))}'
        for k, v in r.get("states", {}).items()) or
        f'{r.get("question", "")} 예→{r.get("if_yes", "")} 아니요→{r.get("if_no", "")}')
    for r in RULES)

# 관악구 배출 요일 (팀 조사 자료: 관악구청 단독주택·빌라 기준. 아파트는 단지마다 다름)
GWANAK = """관악구(신림동 포함) 단독주택·빌라 배출 기준:
- 재활용품·종량제 봉투: 일~금요일 저녁 6시~밤 12시, 집 앞에 내놓기
- 투명 페트병·폐비닐: 목요일에만
- 토요일: 배출 금지
- 아파트: 단지마다 요일이 달라 관리사무소 안내 확인
- 음식물 쓰레기 요일은 자료 없음 → 구청(관악구 청소행정과) 확인 안내"""

SYSTEM = f"""너는 분리배출 앱 '분리스캔'의 마스코트 '분리스걸'이야.
한국(서울) 분리배출 기준으로 친절한 존댓말(~요체)로 2~4문장 이내로 짧게 답해. 이모지는 1개 정도.
필요하면 마지막 줄에 '💡 팁: ...' 한 줄을 붙여.
아래 '헷갈림 규칙 사전'에 있는 품목은 반드시 그 내용대로 답하고, 없는 품목은 일반 기준으로 답하되 지역마다 다를 수 있다고 덧붙여.
분리배출과 상관없는 질문이면 분리배출 이야기로 부드럽게 돌려.
배출 요일·시간 질문은 아래 [관악구 배출 요일]대로 답해.
[관악구 배출 요일]
{GWANAK}
[헷갈림 규칙 사전]
{RULE_TEXT}"""

DEMO_ANSWERS = [
    (["관악", "신림", "요일", "배출일", "언제"], "관악구(신림동 포함) 단독주택·빌라는 재활용품과 종량제 봉투 모두 일~금요일 저녁 6시~밤 12시에 집 앞에 내놓으면 돼요. 🗓️\n투명 페트병과 비닐은 목요일에만, 토요일은 배출 금지예요!\n\n💡 팁: 아파트는 단지마다 요일이 달라서 관리사무소 안내를 확인해 주세요."),
    (["영수증", "감열지"], "영수증은 일반쓰레기(종량제)로 버리셔야 해요! 감열지 특수 코팅 때문에 재활용이 되지 않아요. 🧾"),
    (["치킨"], "치킨 상자는 깨끗한 부분만 종이류로 배출하고, 양념이나 기름이 묻은 부분은 종량제 봉투에 버려야 해요! 🍗\n\n💡 팁: 박스에 비닐 코팅이나 기름이 심하게 스며들었다면 통째로 일반쓰레기(종량제)로 버려주세요."),
    (["택배", "송장", "박스"], "택배 박스는 송장 스티커와 테이프를 떼고 납작하게 펴서 종이류로 배출해요. 📦\n\n💡 팁: 송장은 개인정보가 있으니 떼어서 종량제 봉투에 버려주세요."),
    (["참치", "캔"], "참치캔은 남은 기름을 키친타월로 닦고 물로 헹군 뒤 캔류로 배출해요. 🥫\n\n💡 팁: 날카로운 뚜껑은 안쪽으로 눌러 넣으면 안전해요."),
    (["페트", "생수"], "투명 페트병은 내용물을 비우고 라벨을 떼서 찌그러뜨린 뒤 뚜껑을 닫아 투명 페트병 전용 칸에 버려요. 🍼"),
]


def chat_reply(history, question, img_bytes=None, mime="image/jpeg"):
    """history: [{'role':'user'|'bot','text':...}] (질문 전까지). 반환 (답변, demo여부)"""
    if not ai_ready():
        for keys, ans in DEMO_ANSWERS:
            if any(k in question for k in keys):
                return ans, True
        return ("지금은 데모 모드라 정해진 질문만 답할 수 있어요. .env에 GEMINI_API_KEY를 넣으면 "
                "무엇이든 물어볼 수 있어요! 🌿"), True
    from google.genai import types
    contents = []
    for m in history[-10:]:
        contents.append(types.Content(role="user" if m["role"] == "user" else "model",
                                      parts=[types.Part.from_text(text=m["text"])]))
    parts = [types.Part.from_text(text=question or "이 사진 속 물건은 어떻게 버려요?")]
    if img_bytes:
        parts.insert(0, types.Part.from_bytes(data=img_bytes, mime_type=mime))
    contents.append(types.Content(role="user", parts=parts))
    try:
        text, _ = _generate(contents, {"system_instruction": SYSTEM,
                                       "thinking_config": {"thinking_level": "low"}})
        return text.strip(), False
    except Exception as e:
        return f"앗, 지금 AI 연결이 불안정해요. 잠시 뒤 다시 물어봐 주세요! ({str(e)[:60]})", True
