# ==========================================
# 1. 클래스 ID, 영문 코드, 한글 이름 매핑
# ==========================================

CLASS_MAPPING = {
    0: {"code": "c_1", "name": "종이"},
    1: {"code": "c_2_01", "name": "종이팩"},
    2: {"code": "c_2_02", "name": "종이컵"},
    3: {"code": "c_3", "name": "캔류"},
    4: {"code": "c_4_01_02", "name": "재사용 유리(소주병 + 맥주병)"},
    5: {"code": "c_4_02_01_02", "name": "갈색 유리"},
    6: {"code": "c_4_02_02_02", "name": "녹색 유리"},
    7: {"code": "c_4_02_03_02", "name": "백색 유리"},
    8: {"code": "c_4_03", "name": "기타 유리"},
    9: {"code": "c_5_02", "name": "페트"},
    10: {"code": "c_6", "name": "플라스틱"},
    11: {"code": "c_7", "name": "비닐"},
    12: {"code": "c_1_01", "name": "종이 + 이물질"},
    13: {"code": "c_2_02_01", "name": "종이컵 + 이물질"},
    14: {"code": "c_3_01", "name": "캔 + 이물질"},
    15: {"code": "c_4_03_01", "name": "기타유리 + 이물질"},
    16: {"code": "c_5_01_01", "name": "페트 + 이물질 + 다중포장재"},
    17: {"code": "c_5_02_01", "name": "페트 + 이물질"},
    18: {"code": "c_6_01", "name": "플라스틱 + 이물질"},
    19: {"code": "c_7_01", "name": "비닐 + 이물질"},
    20: {"code": "c_4_01_01", "name": "재사용 유리(소주병 + 맥주병) + 다중포장재"},
    21: {"code": "c_4_02_01_01", "name": "갈색 유리 + 다중포장재"},
    22: {"code": "c_4_02_02_01", "name": "녹색 유리 + 다중포장재"},
    23: {"code": "c_4_02_03_01", "name": "백색 유리 + 다중포장재"},
    24: {"code": "c_5_01", "name": "페트 + 다중포장재"},
    25: {"code": "c_8_01", "name": "흰색 스티로폼"},
    26: {"code": "c_8_02", "name": "컬러 스티로폼"},
    27: {"code": "c_8_01_01", "name": "스티로폼 + 이물질"},
    28: {"code": "c_9", "name": "건전지"},
}

# ==========================================
# 2. 기존 변수명 호환
# ==========================================

# 이전 코드에서 CLASS_MAPING을 사용하더라도
# 오류가 발생하지 않도록 호환 유지

CLASS_MAPING = CLASS_MAPPING

# ==========================================
# 3. 클래스 정보 자동 생성
# ==========================================

NUM_CLASSES = len(CLASS_MAPPING)

# 클래스 ID -> 한글 이름
CLASS_NAMES = [
    CLASS_MAPPING[i]["name"]
    for i in range(NUM_CLASSES)
]

# 클래스 ID -> 영문 코드
CLASS_CODES = [
    CLASS_MAPPING[i]["code"]
    for i in range(NUM_CLASSES)
]

# 영문 코드 -> 클래스 ID
CODE_TO_ID = {
    value["code"]: class_id
    for class_id, value in CLASS_MAPPING.items()
}

# 영문 코드 -> 한글 이름
CODE_TO_NAME = {
    value["code"]: value["name"]
    for value in CLASS_MAPPING.values()
}

# ==========================================
# 4. 클래스 ID 기준으로 이름 가져오기
# ==========================================

def get_class_name(class_id):
    return CLASS_MAPPING.get(
        class_id, {}
    ).get("name", "알 수 없는 클래스")

# ==========================================
# 5. 클래스 ID 기준으로 영문 코드 가져오기
# ==========================================

def get_class_code(class_id):
    return CLASS_MAPPING.get(
        class_id, {}
    ).get("code", "unknown")

# ==========================================
# 6. 영문 코드 기준으로 클래스 ID 가져오기
# ==========================================

def get_class_id(code):
    return CODE_TO_ID.get(code, -1)

# ==========================================
# 7. 영문 코드 기준으로 한글 이름 가져오기
# ==========================================

def get_name_by_code(code):
    return CODE_TO_NAME.get(
        code, "알 수 없는 클래스"
    )

# ==========================================
# 8. 클래스 매핑 유효성 검사
# ==========================================

def validate_class_mapping():

    # 클래스 ID 연속성 확인
    expected_ids = list(range(NUM_CLASSES))
    actual_ids = sorted(CLASS_MAPPING.keys())

    if actual_ids != expected_ids:
        raise ValueError(
            "클래스 ID가 0부터 연속적으로 구성되어 있지 않습니다."
        )

    # 중복 코드 확인
    if len(CODE_TO_ID) != NUM_CLASSES:
        raise ValueError(
            "중복된 클래스 코드가 존재합니다."
        )

    # 필수 데이터 확인
    for class_id, value in CLASS_MAPPING.items():

        if not value.get("code"):
            raise ValueError(
                f"클래스 {class_id}의 코드가 없습니다."
            )

        if not value.get("name"):
            raise ValueError(
                f"클래스 {class_id}의 이름이 없습니다."
            )

    return True

# ==========================================
# 9. 클래스 정보 출력
# ==========================================

def print_class_mapping():

    print("=" * 55)
    print("             클래스 매핑 정보")
    print("=" * 55)

    for class_id, value in CLASS_MAPPING.items():

        print(
            f"ID: {class_id:2d} | "
            f"CODE: {value['code']:15s} | "
            f"NAME: {value['name']}"
        )

    print("=" * 55)
    print(f"전체 클래스 수: {NUM_CLASSES}")

# ==========================================
# 10. 직접 실행 시 테스트
# ==========================================

if __name__ == "__main__":
    validate_class_mapping()
    print_class_mapping()