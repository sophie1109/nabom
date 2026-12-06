# tools.py  -  도구 레이어
# 14주차 예제의 tools.py(PDF 업로드)를 다이어트용 도구로 바꿨습니다.
#   1) 음식 사진 분석 (10주차: 이미지 Base64 + responses.parse 구조화 출력)
#   2) 칼로리 계산 (기초대사량, 목표 섭취량, 칼로리 수지)
#   3) 스마트워치 운동 기록 CSV 읽기
#   4) 날짜별 기록 저장/불러오기 (JSON 파일)
import base64
import calendar
import io
import json
import os
from datetime import date

import pandas as pd
import requests
from pydantic import BaseModel, Field

from config import openai_client, MODEL_NAME, DATA_DIR, LOG_FILE


# =========================================================
# 1. 음식 사진 분석
# =========================================================
# AI가 자유롭게 대답하지 않고 '빈칸 채우기 양식'대로 답하게 만드는 틀 (Pydantic)
class FoodItem(BaseModel):
    name: str = Field(description="음식 이름 (한국어)")
    amount: str = Field(description="추정 양 (예: 1공기, 200g, 1조각)")
    kcal: int = Field(description="추정 칼로리 (kcal, 정수)")
    carbs_g: int = Field(description="탄수화물 (g)")
    protein_g: int = Field(description="단백질 (g)")
    fat_g: int = Field(description="지방 (g)")
    sodium_mg: int = Field(description="나트륨 (mg)")
    sugar_g: int = Field(description="당류 (g)")
    fiber_g: int = Field(description="식이섬유 (g)")


class FoodAnalysis(BaseModel):
    foods: list[FoodItem] = Field(description="사진 속 음식 목록")
    total_kcal: int = Field(description="사진 속 음식 총 칼로리 합계")
    comment: str = Field(description="다이어트 관점의 한두 줄 코멘트")


FOOD_INSTRUCTION = """당신은 음식 사진으로 칼로리를 추정하는 꼼꼼한 영양사입니다.
사진 속 음식을 하나씩 찾아 이름, 대략적인 양, 칼로리, 탄수화물/단백질/지방(g), 나트륨(mg), 당류(g), 식이섬유(g)를 추정하세요.
comment에는 이 식사에서 과한 영양소와 부족한 영양소를 짚고, 보충할 음식을 한 가지 제안하세요.
한국 음식은 한국 기준 1인분 양을 기준으로 추정하세요.
음식이 아닌 사진이면 foods를 빈 목록으로, total_kcal을 0으로 하고 comment에 이유를 적으세요."""


def encode_uploaded_image(uploaded_file):
    """Streamlit에 업로드한 사진을 AI가 읽을 수 있는 Base64 데이터 주소로 바꿉니다."""
    encoded = base64.b64encode(uploaded_file.getvalue()).decode("utf-8")
    mime_type = uploaded_file.type or "image/jpeg"  # 예: image/png, image/jpeg
    return f"data:{mime_type};base64,{encoded}"


def analyze_food_image(uploaded_file, meal_name="식사", use_mock=False):
    """음식 사진을 분석해서 FoodAnalysis 결과를 돌려줍니다."""
    if use_mock or openai_client is None:
        # API 키 없이 화면 흐름을 테스트하기 위한 가짜 결과
        return FoodAnalysis(
            foods=[
                FoodItem(name="현미밥", amount="1공기(210g)", kcal=310, carbs_g=66, protein_g=6, fat_g=2,
                         sodium_mg=5, sugar_g=0, fiber_g=3),
                FoodItem(name="닭가슴살 샐러드", amount="1접시", kcal=220, carbs_g=10, protein_g=28, fat_g=7,
                         sodium_mg=450, sugar_g=4, fiber_g=4),
                FoodItem(name="김치", amount="1종지", kcal=15, carbs_g=3, protein_g=1, fat_g=0,
                         sodium_mg=400, sugar_g=1, fiber_g=1),
            ],
            total_kcal=545,
            comment="(Mock) 단백질이 충분한 균형 잡힌 식사예요. 밥 양을 2/3로 줄이면 더 좋아요.",
        )

    prompt = f"이 사진은 오늘의 '{meal_name}'입니다. 음식별 칼로리와 영양소를 추정해 주세요."
    response = openai_client.responses.parse(
        model=MODEL_NAME,
        instructions=FOOD_INSTRUCTION,
        input=[
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt},
                    {"type": "input_image", "image_url": encode_uploaded_image(uploaded_file)},
                ],
            }
        ],
        text_format=FoodAnalysis,  # 양식(FoodAnalysis)대로만 대답하도록 강제
    )
    return response.output_parsed


def analyze_food_text(food_text, meal_name="식사", use_mock=False):
    """사진 없이 글로 적은 음식(예: '김치찌개 1인분, 공기밥 반 공기')의 칼로리를 추정합니다."""
    if use_mock or openai_client is None:
        names = [x.strip() for x in food_text.replace("\n", ",").split(",") if x.strip()]
        foods = [FoodItem(name=n, amount="1인분(추정)", kcal=250, carbs_g=30, protein_g=10, fat_g=8,
                              sodium_mg=900, sugar_g=5, fiber_g=2) for n in names]
        return FoodAnalysis(foods=foods, total_kcal=250 * len(foods),
                            comment="(Mock) 음식마다 250kcal로 가정한 예시 결과예요.")

    response = openai_client.responses.parse(
        model=MODEL_NAME,
        instructions=FOOD_INSTRUCTION,
        input=f"오늘의 '{meal_name}'으로 먹은 음식입니다. 음식별 칼로리와 영양소를 추정해 주세요.\n{food_text}",
        text_format=FoodAnalysis,
    )
    return response.output_parsed


# =========================================================
# 2. 칼로리 계산 (공식 기반이라 API 없이도 동작)
# =========================================================
def calc_bmr(sex, age, height_cm, weight_kg):
    """기초대사량(BMR) - Mifflin-St Jeor 공식"""
    base = 10 * weight_kg + 6.25 * height_cm - 5 * age
    return round(base + 5 if sex == "남성" else base - 161)


def calc_daily_plan(profile, weight_kg, exercise_kcal, measured_bmr=None):
    """오늘의 목표 섭취 칼로리와 물 목표량을 계산합니다.
    인바디에서 잰 기초대사량(measured_bmr)이 있으면 공식 대신 그 값을 씁니다."""
    bmr = measured_bmr or calc_bmr(profile["sex"], profile["age"], profile["height"], weight_kg)
    daily_burn = round(bmr * 1.2)  # 운동을 뺀 일상 활동(앉아서 생활하는 수준) 소모량
    total_burn = daily_burn + exercise_kcal  # 운동 소모량은 따로 더함

    goal_gap = {"감량": -500, "유지": 0, "근육 증가": 300}[profile["goal"]]
    target_intake = max(total_burn + goal_gap, bmr)  # 기초대사량보다 적게 먹지 않도록
    water_goal_ml = round(weight_kg * 33)  # 체중 1kg당 약 30~35ml
    protein_goal_g = round(weight_kg * 1.4)
    return {
        "bmr": bmr,
        "daily_burn": daily_burn,
        "total_burn": total_burn,
        "target_intake": target_intake,
        "water_goal_ml": water_goal_ml,
        "protein_goal_g": protein_goal_g,
    }


def calc_bmi(height_cm, weight_kg):
    return round(weight_kg / ((height_cm / 100) ** 2), 1)


# =========================================================
# 3. 스마트워치 운동 기록 CSV 읽기
# =========================================================
def standard_weight(sex, height_cm):
    """키로 본 표준 체중 범위 (대한비만학회 BMI 기준: 18.5~22.9 정상)"""
    h = height_cm / 100
    return {
        "low": round(18.5 * h * h, 1),   # BMI 18.5 (저체중 경계)
        "high": round(22.9 * h * h, 1),  # BMI 22.9 (정상 상한)
        "ideal": round((21 if sex == "여성" else 22) * h * h, 1),  # 표준체중 = 키(m)² × 21(여)/22(남)
    }


def calorie_basis(profile, summary):
    """목표 섭취 칼로리를 어떻게 계산했는지 단계별로 돌려줍니다."""
    gap = {"감량": -500, "유지": 0, "근육 증가": 300}[profile["goal"]]
    raw = summary["total_burn"] + gap
    steps = [
        ("① 기초대사량", f"{summary['bmr']} kcal",
         "인바디 측정값" if summary["bmr_source"] == "인바디 측정값"
         else f"Mifflin-St Jeor 공식 ({profile['sex']}, {profile['age']}세, {profile['height']}cm, {summary['weight']}kg)"),
        ("② 일상 활동 포함", f"{summary['daily_burn']} kcal", "기초대사량 × 1.2 (주로 앉아서 생활하는 수준)"),
        ("③ 운동 소모 더하기", f"+{summary['exercise_kcal']} kcal", "오늘 기록한 운동"),
        ("④ 목표 반영", f"{gap:+} kcal", f"'{profile['goal']}' 목표 (감량 -500, 유지 0, 근육 증가 +300)"),
    ]
    floored = raw < summary["bmr"]
    steps.append(("⑤ 오늘 목표 섭취", f"{summary['target_intake']} kcal",
                  f"계산값 {raw}kcal가 기초대사량보다 낮아서, 안전을 위해 기초대사량으로 맞췄어요"
                  if floored else "②+③+④"))
    return steps, floored


def calorie_basis_text(profile, summary):
    steps, floored = calorie_basis(profile, summary)
    return " → ".join(f"{a} {b}" for a, b, _ in steps) + (" (기초대사량 하한 적용)" if floored else "")


# 워치가 없을 때: 운동 강도(MET)로 소모 칼로리 추정
# 출처: 신체활동 목록표(Compendium of Physical Activities)의 대표값을 단순화
MET_TABLE = {  # 운동: (가볍게, 보통, 힘들게)
    "걷기": (3.0, 3.5, 4.3),
    "달리기": (7.0, 9.0, 11.0),
    "실내 사이클": (3.5, 6.8, 8.8),
    "수영": (5.8, 7.0, 9.8),
    "근력 운동": (3.5, 5.0, 6.0),
    "요가/스트레칭": (2.3, 2.5, 4.0),
}
INTENSITIES = ["가볍게", "보통", "힘들게"]


def estimate_exercise_kcal(ex_type, minutes, weight_kg, intensity="보통"):
    """소모 칼로리(kcal) = MET × 체중(kg) × 운동 시간(시간). (MET, kcal)을 돌려줍니다."""
    mets = MET_TABLE.get(ex_type, (3.0, 4.5, 6.0))  # 표에 없는 운동은 일반적인 값 사용
    met = mets[INTENSITIES.index(intensity)]
    return met, round(met * weight_kg * minutes / 60)


def read_watch_csv(uploaded_csv):
    """스마트워치 앱에서 내보낸 CSV(또는 직접 만든 CSV)를 운동 목록으로 바꿉니다.
    필요한 열: 운동종류, 운동시간(분), 소모칼로리(kcal)  /  선택: 날짜, 걸음수"""
    df = pd.read_csv(io.BytesIO(uploaded_csv.getvalue()))
    exercises = []
    for _, row in df.iterrows():
        exercises.append({
            "type": str(row["운동종류"]),
            "minutes": int(row["운동시간(분)"]),
            "kcal": int(row["소모칼로리(kcal)"]),
            "steps": int(row["걸음수"]) if "걸음수" in df.columns else 0,
            "source": "스마트워치 CSV",
        })
    return exercises


# =========================================================
# 4. 날짜별 기록 저장 / 불러오기
# =========================================================
def empty_day():
    return {"weight": None, "body_fat": None, "water_ml": 0, "meals": [], "exercises": []}


# 클라우드(여러 사람이 같은 주소로 접속)에서는 기록을 파일에 저장하지 않고
# 접속한 사람의 화면(세션)에만 둡니다. 그래서 들어올 때마다 빈 상태로 시작해요.
SESSION_ONLY = False


def load_log():
    """data/diet_log.json 파일에서 전체 기록을 불러옵니다."""
    if SESSION_ONLY or not os.path.exists(LOG_FILE):
        return {"profile": None, "days": {}}
    with open(LOG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_log(log):
    if SESSION_ONLY:  # 클라우드: 파일에 쓰지 않음 (백업 파일로만 보관)
        return
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(LOG_FILE, "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=2)


NUTRIENTS = {  # 키: (이름, 단위)
    "carbs_g": ("탄수화물", "g"), "protein_g": ("단백질", "g"), "fat_g": ("지방", "g"),
    "sodium_mg": ("나트륨", "mg"), "sugar_g": ("당류", "g"), "fiber_g": ("식이섬유", "g"),
}


def nutrition_balance(day, summary):
    """오늘 먹은 음식의 영양소 합계를 하루 권장량과 비교합니다.
    권장량 기준(일반 성인): 탄수화물 섭취 칼로리의 50%, 지방 25%, 단백질 체중x1.4g,
    나트륨 2,000mg 이하, 당류 50g 이하, 식이섬유 25g 이상"""
    target_kcal = summary["target_intake"]
    goals = {
        "carbs_g": (round(target_kcal * 0.50 / 4), "적정"),
        "protein_g": (summary["protein_goal_g"], "이상"),
        "fat_g": (round(target_kcal * 0.25 / 9), "적정"),
        "sodium_mg": (2000, "이하"),
        "sugar_g": (50, "이하"),
        "fiber_g": (25, "이상"),
    }
    rows = []
    for key, (goal, kind) in goals.items():
        total = sum(m.get(key, 0) for m in day["meals"])
        ratio = total / goal if goal else 0
        if kind == "이하":
            status = "⚠️ 과다" if ratio > 1 else ("🟡 주의" if ratio > 0.8 else "✅ 적정")
        elif kind == "이상":
            status = "🔻 부족" if ratio < 0.6 else ("🟡 조금 부족" if ratio < 1 else "✅ 충분")
        else:
            status = "⚠️ 과다" if ratio > 1.1 else ("✅ 적정" if ratio > 0.6 else "🔵 여유")
        name, unit = NUTRIENTS[key]
        rows.append({"영양소": name, "오늘 섭취": f"{total}{unit}", "하루 권장": f"{goal}{unit} {kind}",
                     "달성률": f"{ratio:.0%}", "상태": status})
    return rows


NUTRIENT_TIPS = {
    ("나트륨", "과다"): "국물은 반만 먹고, 다음 끼니는 김치·젓갈·가공육을 줄여 보세요. 바나나·시금치처럼 칼륨이 많은 음식이 도움이 돼요.",
    ("당류", "과다"): "음료와 디저트를 물·무가당 차로 바꿔 보세요.",
    ("지방", "과다"): "튀김·볶음 대신 찜·구이로, 소스는 따로 찍어 드세요.",
    ("탄수화물", "과다"): "다음 끼니 밥은 반 공기로 줄이고 채소와 단백질을 늘려 보세요.",
    ("단백질", "부족"): "닭가슴살, 달걀, 두부, 그릭요거트, 생선을 한 가지 더해 보세요.",
    ("식이섬유", "부족"): "채소 반찬, 현미·잡곡밥, 사과·베리류, 해조류를 추가해 보세요.",
}


def nutrition_tips(rows):
    """과다/부족 영양소에 대한 간단한 조언 목록 (API 없이도 동작)"""
    tips = []
    for r in rows:
        for (name, word), tip in NUTRIENT_TIPS.items():
            if r["영양소"] == name and word in r["상태"]:
                tips.append(f"**{name} {word}** · {tip}")
    return tips


def summarize_day(profile, day):
    """오늘의 기록을 숫자로 정리합니다. (화면 표시 + AI에게 전달할 때 사용)"""
    intake = sum(m["kcal"] for m in day["meals"])
    exercise_kcal = sum(e["kcal"] for e in day["exercises"])
    protein = sum(m.get("protein_g", 0) for m in day["meals"])
    weight = day["weight"] or profile["weight"]
    plan = calc_daily_plan(profile, weight, exercise_kcal, day.get("bmr"))
    return {
        "weight": weight,
        "body_fat": day["body_fat"],
        "bmi": day.get("bmi") or calc_bmi(profile["height"], weight),
        "muscle": day.get("muscle"),          # 골격근량 (kg)
        "fat_mass": day.get("fat_mass"),      # 체지방량 (kg)
        "body_water": day.get("body_water"),  # 체수분 (L)
        "bmr_source": "인바디 측정값" if day.get("bmr") else "공식 추정값",
        "water_ml": day["water_ml"],
        "intake": intake,
        "protein": protein,
        "exercise_kcal": exercise_kcal,
        # 식사를 하나도 기록하지 않은 날은 '0kcal 먹음'이 아니라 '미기록'이라서 수지를 계산하지 않아요.
        "meals_logged": bool(day["meals"]),
        "ex_logged": bool(day["exercises"]),
        "balance": intake - plan["total_burn"] if day["meals"] else None,  # +면 남은 칼로리, -면 적자
        "remaining": plan["target_intake"] - intake,  # 오늘 더 먹어도 되는 양
        **plan,
    }


def day_to_text(profile, day, summary, weather=None, cycle=None, body_text="기록 없음", goal_text="설정 안 함",
                diary="기록 없음"):
    """AI 코치에게 넘겨줄 '오늘의 기록' 텍스트를 만듭니다."""
    meals = "\n".join(f"- {m['meal']}: {m['name']} ({m['kcal']}kcal)" for m in day["meals"]) or "- 기록 없음"
    exs = "\n".join(
        f"- {e['type']} {e['minutes']}분 ({e['kcal']}kcal, {e['source']})" for e in day["exercises"]
    ) or "- 기록 없음"
    weather_text = (f"{weather['city']} {weather['temp']}°C, {weather['sky']}, {weather['season']}"
                    if weather else "미입력")
    cycle_text = (f"주기 {cycle['day']}일째, {cycle['phase']} (참고: {cycle['tip']})"
                  if cycle else "미입력 또는 해당 없음")
    nutri = "\n".join(f"- {r['영양소']}: {r['오늘 섭취']} / 권장 {r['하루 권장']} ({r['상태']})"
                      for r in nutrition_balance(day, summary)) if day["meals"] else "- 음식 기록 없음"
    if summary["meals_logged"]:
        kcal_text = (f"섭취 {summary['intake']}kcal(기록한 식사 기준) / 목표 섭취 {summary['target_intake']}kcal, "
                     f"오늘 더 먹어도 되는 양 {summary['remaining']}kcal, 총 소모 추정 {summary['total_burn']}kcal, "
                     f"칼로리 수지 {summary['balance']:+}kcal (음수면 적자), "
                     f"단백질 {summary['protein']}g / 목표 {summary['protein_goal_g']}g")
    else:
        kcal_text = (f"식사 기록 없음 (아직 기록하지 않은 것이며 0kcal를 먹었다는 뜻이 아님. "
                     f"칼로리 적자·영양 부족으로 판단하지 말 것) / 목표 섭취 {summary['target_intake']}kcal")
    kcal_text += (f", 운동 소모 {summary['exercise_kcal']}kcal" if summary["ex_logged"]
                  else ", 운동 기록 없음 (아직 기록하지 않음, 운동을 안 했다고 단정하지 말 것)")
    water_text = (f"{summary['water_ml']}ml / 목표 {summary['water_goal_ml']}ml" if summary["water_ml"]
                  else f"기록 없음 (목표 {summary['water_goal_ml']}ml)")
    def u(v, unit):  # 값이 없으면 '미입력', 있으면 단위 붙이기
        return f"{v}{unit}" if v else "미입력"
    sl = day.get("sleep")
    sleep_text = f"{sl['bed']} 취침 → {sl['wake']} 기상, 총 {sl['hours']}시간, 잠의 질 {sl['quality']}" if sl else "기록 없음"
    return f"""[사용자 프로필] {profile['sex']}, {profile['age']}세, 키 {profile['height']}cm,
목표: {profile['goal']}, 목표 체중 {profile['target_weight']}kg
[음식 취향] 좋아하는 음식: {profile.get('likes') or '미입력'} / 싫어하는 음식: {profile.get('dislikes') or '없음'}
/ 알레르기: {profile.get('allergies') or '없음'}
[날씨] {weather_text}
[생리 주기] {cycle_text}
[칼로리 목표 산출] {calorie_basis_text(profile, summary)}
[오늘의 몸 상태] 체중 {summary['weight']}kg, 골격근량 {u(summary['muscle'], 'kg')},
체지방량 {u(summary['fat_mass'], 'kg')}, 체수분 {u(summary['body_water'], 'L')},
체지방률 {u(summary['body_fat'], '%')}, BMI {summary['bmi']}, 기초대사량 {summary['bmr']}kcal({summary['bmr_source']}),
수분 섭취 {water_text}
[칼로리] {kcal_text}
[지난밤 수면] {sleep_text}
[오늘 먹은 음식]
{meals}
[오늘 한 운동]
{exs}
[오늘의 영양 밸런스]
{nutri}
[주간 신체 사이즈 변화]
{body_text}
[단계별 목표와 보상]
{goal_text}
[최근 일기 (기분·느낌)]
{diary}"""


# =========================================================
# 5. 맞춤 식단 추천 (좋아하는 음식 + 남은 칼로리 + 날씨 + 생리 주기)
# =========================================================
class MenuItem(BaseModel):
    meal: str = Field(description="끼니 (아침/점심/저녁/간식 중 하나)")
    name: str = Field(description="메뉴 이름 (예: 연어 포케 1그릇)")
    kcal: int = Field(description="추정 칼로리 (kcal)")
    protein_g: int = Field(description="단백질 (g)")
    reason: str = Field(description="추천 이유 한 줄 (선호, 날씨, 주기 등)")


class MealPlan(BaseModel):
    menus: list[MenuItem] = Field(description="추천 메뉴 목록")
    total_kcal: int = Field(description="추천 메뉴 총 칼로리")
    tip: str = Field(description="한두 줄 식단 팁")


MEAL_PLAN_INSTRUCTION = """당신은 사용자의 입맛을 잘 아는 다이어트 영양사입니다.
[오늘의 기록]의 남은 칼로리와 단백질 목표 안에서, 아직 먹지 않은 끼니의 메뉴를 추천하세요.
- 사용자가 좋아하는 음식을 최대한 살리되, 다이어트용으로 바꾼 버전(양 조절, 조리법 변경)을 제안하세요.
- 싫어하는 음식과 알레르기 음식은 절대 넣지 마세요.
- 날씨와 계절에 어울리는 메뉴를 고르세요. (예: 추운 날 따뜻한 국물, 더운 날 시원한 메뉴)
- 생리 주기 정보가 있으면 그 시기에 맞게 고르세요. (예: 월경기 철분, 황체기 식욕 대비 포만감 높은 메뉴)
- 추천 메뉴 총 칼로리가 남은 칼로리를 넘지 않게 하세요."""


def recommend_meals(today_text, request="", use_mock=False):
    """맞춤 식단을 MealPlan 양식으로 추천받습니다."""
    if use_mock or openai_client is None:
        return MealPlan(
            menus=[
                MenuItem(meal="저녁", name="닭가슴살 떡볶이 (곤약떡 반, 일반떡 반)", kcal=420, protein_g=32,
                         reason="(Mock) 좋아하는 떡볶이를 저칼로리로 바꾼 버전"),
                MenuItem(meal="간식", name="따뜻한 두유 라떼 + 삶은 달걀 1개", kcal=180, protein_g=13,
                         reason="(Mock) 쌀쌀한 날씨에 따뜻하게, 단백질 보충"),
            ],
            total_kcal=600,
            tip="(Mock) 황체기에는 단 음식이 당기기 쉬우니 간식을 미리 정해 두면 과식을 막을 수 있어요.",
        )
    response = openai_client.responses.parse(
        model=MODEL_NAME,
        instructions=MEAL_PLAN_INSTRUCTION,
        input=f"{today_text}\n\n[추가 요청]\n{request or '없음'}",
        text_format=MealPlan,
    )
    return response.output_parsed


# =========================================================
# 6. 날씨 불러오기 (Open-Meteo: 무료, API 키 필요 없음)
#    12주차 함수 호출 예제의 get_weather()를 진짜 날씨 API로 바꾼 버전
# =========================================================
CITIES = {  # 도시 이름 -> (위도, 경도)
    "서울": (37.57, 126.98), "인천": (37.46, 126.71), "수원": (37.26, 127.03), "대전": (36.35, 127.38),
    "대구": (35.87, 128.60), "광주": (35.16, 126.85), "부산": (35.18, 129.08), "울산": (35.54, 129.31),
    "춘천": (37.88, 127.73), "강릉": (37.75, 128.88), "전주": (35.82, 127.15), "청주": (36.64, 127.49),
    "창원": (35.23, 128.68), "제주": (33.50, 126.53),
}


def weather_code_to_text(code):
    """Open-Meteo 날씨 코드를 한국어로 바꿉니다."""
    if code == 0: return "맑음"
    if code in (1, 2): return "구름 조금"
    if code == 3: return "흐림"
    if code in (45, 48): return "안개"
    if 51 <= code <= 67 or 80 <= code <= 82: return "비"
    if 71 <= code <= 77 or code in (85, 86): return "눈"
    if code >= 95: return "뇌우"
    return "기타"


def get_weather(city):
    """도시의 현재 기온과 날씨를 가져옵니다. 예: {'city': '서울', 'temp': 3.2, 'sky': '맑음'}"""
    lat, lon = CITIES[city]
    url = "https://api.open-meteo.com/v1/forecast"
    params = {"latitude": lat, "longitude": lon, "current": "temperature_2m,weather_code",
              "timezone": "Asia/Seoul"}
    data = requests.get(url, params=params, timeout=10).json()["current"]
    return {"city": city, "temp": data["temperature_2m"], "sky": weather_code_to_text(data["weather_code"])}


def get_season(d):
    return {12: "겨울", 1: "겨울", 2: "겨울", 3: "봄", 4: "봄", 5: "봄",
            6: "여름", 7: "여름", 8: "여름"}.get(d.month, "가을")


# =========================================================
# 7. 생리 주기 계산 (선택 입력)
# =========================================================
def cycle_phase(last_start, cycle_len, period_len, today):
    """마지막 생리 시작일로 오늘이 주기의 며칠째인지, 어느 시기인지 계산합니다."""
    if not last_start:
        return None
    last = date.fromisoformat(last_start)
    day_n = (today - last).days % cycle_len + 1  # 주기의 며칠째 (1일 = 생리 시작일)
    ovulation = cycle_len - 14  # 배란일은 보통 다음 생리 약 14일 전
    if day_n <= period_len:
        phase, tip = "월경기", "피로하기 쉬움. 가벼운 스트레칭·걷기 위주, 철분(붉은 고기, 시금치)과 따뜻한 음식"
    elif day_n < ovulation - 1:
        phase, tip = "난포기", "에너지가 오르는 시기. 근력·고강도 운동 효과가 좋음, 식단 관리가 수월함"
    elif day_n <= ovulation + 1:
        phase, tip = "배란기", "컨디션 좋은 시기. 중~고강도 운동 가능, 단백질 충분히"
    else:
        phase, tip = "황체기", "식욕·붓기 증가. 중강도 유산소·요가, 짠 음식 줄이고 포만감 높은 음식과 수분"
    return {"day": day_n, "phase": phase, "tip": tip}


# =========================================================
# 8. 주간 신체 사이즈 (부위별 둘레, cm)
# =========================================================
BODY_PARTS = {  # 부위 이름: 재는 방법
    "가슴": "가슴에서 가장 두꺼운 곳",
    "허리": "갈비뼈 아래 가장 잘록한 곳",
    "복부": "배꼽 높이 둘레 (복부 지방 확인)",
    "엉덩이": "엉덩이에서 가장 튀어나온 곳",
    "팔뚝": "어깨와 팔꿈치 중간 (힘 뺀 상태)",
    "허벅지": "엉덩이 바로 아래 가장 두꺼운 곳",
    "종아리": "종아리에서 가장 두꺼운 곳",
}


def get_measurements(log):
    """날짜순으로 정렬된 사이즈 기록 목록 [(날짜, {부위: cm}), ...]"""
    return sorted(log.get("measurements", {}).items())


def days_since_last_measure(log, today):
    items = get_measurements(log)
    if not items:
        return None
    return (today - date.fromisoformat(items[-1][0])).days


def measurement_changes(log):
    """부위별로 처음 / 지난번 / 최근 값과 변화량을 계산합니다."""
    items = get_measurements(log)
    if not items:
        return []
    rows = []
    for part in BODY_PARTS:
        values = [(d, m[part]) for d, m in items if m.get(part)]
        if not values:
            continue
        first, latest = values[0][1], values[-1][1]
        prev = values[-2][1] if len(values) >= 2 else None
        rows.append({
            "부위": part, "처음(cm)": first, "최근(cm)": latest,
            "지난번 대비": round(latest - prev, 1) if prev is not None else None,
            "처음 대비": round(latest - first, 1),
        })
    return rows


def measurement_text(log):
    """AI 코치에게 넘겨줄 사이즈 변화 요약"""
    rows = measurement_changes(log)
    if not rows:
        return "기록 없음"
    items = get_measurements(log)
    lines = [f"측정 {len(items)}회 (처음 {items[0][0]}, 최근 {items[-1][0]})"]
    for r in rows:
        prev = f", 지난번 대비 {r['지난번 대비']:+}cm" if r["지난번 대비"] is not None else ""
        lines.append(f"- {r['부위']}: {r['최근(cm)']}cm (처음 대비 {r['처음 대비']:+}cm{prev})")
    latest = items[-1][1]
    if latest.get("허리") and latest.get("엉덩이"):
        lines.append(f"- 허리-엉덩이 비율(WHR): {latest['허리'] / latest['엉덩이']:.2f}")
    return "\n".join(lines)


# =========================================================
# 9. 바디 사진 (눈바디) - 내 컴퓨터: data/photos 폴더 / 클라우드: 접속 중 메모리에만 보관
# =========================================================
PHOTO_DIR = os.path.join(DATA_DIR, "photos")
PHOTO_FREQ_DAYS = {"안 함": None, "주 1회": 7, "2주 1회": 14, "월 1회": 30}


def is_valid_backup(data):
    """불러온 백업 파일이 나를봄 기록 형식인지 확인합니다."""
    return isinstance(data, dict) and isinstance(data.get("profile"), dict) and isinstance(data.get("days"), dict)


SESSION_PHOTOS = None  # 클라우드: {날짜: 사진 바이트} (서버 디스크에 저장하지 않고 접속 중에만 메모리에 보관)


def save_body_photo(uploaded_file, photo_date):
    if SESSION_PHOTOS is not None:
        SESSION_PHOTOS[str(photo_date)] = uploaded_file.getvalue()
        return None
    os.makedirs(PHOTO_DIR, exist_ok=True)
    ext = uploaded_file.name.split(".")[-1].lower()
    path = os.path.join(PHOTO_DIR, f"{photo_date}.{ext}")
    with open(path, "wb") as f:
        f.write(uploaded_file.getvalue())
    return path


def list_body_photos():
    """[(날짜, 파일 경로 또는 사진 바이트), ...] 날짜순"""
    if SESSION_PHOTOS is not None:
        return sorted(SESSION_PHOTOS.items())
    if not os.path.exists(PHOTO_DIR):
        return []
    return sorted((name.split(".")[0], os.path.join(PHOTO_DIR, name)) for name in os.listdir(PHOTO_DIR))


def delete_body_photo(photo_date):
    """사진 한 장을 완전히 지웁니다."""
    if SESSION_PHOTOS is not None:
        SESSION_PHOTOS.pop(photo_date, None)
        return
    for d, path in list_body_photos():
        if d == photo_date:
            os.remove(path)


def photo_days_left(freq, today):
    """다음 사진까지 남은 날 (0 이하면 찍을 때). 주기가 '안 함'이면 None"""
    every = PHOTO_FREQ_DAYS.get(freq)
    if not every:
        return None
    photos = list_body_photos()
    if not photos:
        return 0
    return every - (today - date.fromisoformat(photos[-1][0])).days


# =========================================================
# 10. 단계별 목표와 보상
# =========================================================
BODY_KEYS = {"체중": "weight", "골격근량": "muscle", "체지방량": "fat_mass", "체지방률": "body_fat"}
GOAL_METRICS = list(BODY_KEYS.keys()) + list(BODY_PARTS.keys())
GOAL_UNITS = {"체중": "kg", "골격근량": "kg", "체지방량": "kg", "체지방률": "%"}


def current_value(metric, log, profile):
    """목표 항목의 가장 최근 값을 찾습니다."""
    if metric in BODY_PARTS:
        values = [m[metric] for _, m in get_measurements(log) if m.get(metric)]
        return values[-1] if values else None
    key = BODY_KEYS[metric]
    values = [d[key] for _, d in sorted(log["days"].items()) if d.get(key)]
    if values:
        return values[-1]
    return profile["weight"] if metric == "체중" else None


def goal_progress(goal, now):
    """시작값 -> 목표값 중 몇 % 왔는지 (0~1). 줄이는 목표, 늘리는 목표 모두 지원"""
    if now is None or goal["start"] == goal["target"]:
        return 0.0
    ratio = (goal["start"] - now) / (goal["start"] - goal["target"])
    return max(0.0, min(ratio, 1.0))


def check_goals(log, profile, today):
    """새로 달성한 목표를 찾아 달성일을 기록하고, 그 목록을 돌려줍니다."""
    newly = []
    for g in log.get("goals", []):
        now = current_value(g["metric"], log, profile)
        if not g.get("achieved") and now is not None and goal_progress(g, now) >= 1.0:
            g["achieved"] = str(today)
            newly.append(g)
    return newly


def goals_text(log, profile):
    """AI 코치에게 넘겨줄 목표 진행 상황"""
    goals = log.get("goals", [])
    if not goals:
        return "설정 안 함"
    lines = []
    for g in goals:
        now = current_value(g["metric"], log, profile)
        unit = GOAL_UNITS.get(g["metric"], "cm")
        state = f"달성({g['achieved']})" if g.get("achieved") else f"진행률 {goal_progress(g, now):.0%}"
        lines.append(f"- {g['stage']}단계: {g['metric']} {g['start']}→{g['target']}{unit}, "
                     f"현재 {now if now is not None else '기록 없음'}, {state}, 보상: {g['reward']}")
    return "\n".join(lines)


# =========================================================
# 11. 오늘의 일기 (기분, 컨디션, 달라진 점, 힘들었던 점)
# =========================================================
MOODS = {"😄 아주 좋음": 5, "🙂 좋음": 4, "😐 보통": 3, "😕 별로": 2, "😣 힘듦": 1}


def diary_text(log, today_key, days=7):
    """오늘 일기 + 최근 일기 요약 (AI 코치에게 전달)"""
    entries = [(d, rec["diary"]) for d, rec in sorted(log["days"].items())
               if rec.get("diary") and d <= today_key][-days:]
    if not entries:
        return "기록 없음"
    lines = []
    for d, e in entries:
        lines.append(f"- {d} 기분 {e['mood']}, 활력 {e['energy']}/5, 스트레스 {e.get('stress', '-')}/5"
                     + (f", 달라진 점: {e['good']}" if e.get("good") else "")
                     + (f", 힘들었던 점: {e['hard']}" if e.get("hard") else "")
                     + (f", 메모: {e['note']}" if e.get("note") else ""))
    return "\n".join(lines)


# =========================================================
# 12. 수면 시간
# =========================================================
SLEEP_QUALITY = ["😫 거의 못 잠", "😣 뒤척임", "😐 보통", "🙂 잘 잠", "😊 아주 개운함"]


def parse_time(text):
    """'23:30' 같은 글자를 시간으로 바꿉니다."""
    from datetime import time
    h, m = map(int, text.split(":"))
    return time(h, m)


def sleep_hours(bed, wake):
    """잠든 시간과 깬 시간으로 총 수면 시간(시간 단위)을 계산합니다. 자정을 넘겨도 OK"""
    bed_min = bed.hour * 60 + bed.minute
    wake_min = wake.hour * 60 + wake.minute
    minutes = (wake_min - bed_min) % (24 * 60)  # 23:30 -> 07:00 = 450분
    return round(minutes / 60, 1)


# =========================================================
# 13. 유튜브 운동 영상 분석
#    AI는 영상을 직접 볼 수 없어서, 영상 제목(+웹 검색)과 운동 시간·강도로 추정합니다.
# =========================================================
class WorkoutEstimate(BaseModel):
    workout_type: str = Field(description="운동 종류 요약 (예: 전신 홈트 타바타, 하체 근력)")
    kcal: int = Field(description="이 시간 동안의 추정 소모 칼로리 (kcal)")
    main_parts: str = Field(description="주로 쓰인 부위 (예: 하체, 코어)")
    advice: str = Field(description="이 운동에 대한 한두 줄 조언 (자세, 주의점)")
    next_workout: str = Field(description="부족한 부위를 채울 추가 추천 운동 1~2개")


WORKOUT_INSTRUCTION = """당신은 홈트레이닝 영상을 잘 아는 퍼스널 트레이너입니다.
유튜브 운동 영상의 제목과 채널, 사용자가 따라 한 시간·강도, 사용자 정보를 보고
운동 종류, 추정 소모 칼로리, 주로 쓰인 부위, 조언, 추가로 하면 좋은 운동을 알려 주세요.
필요하면 웹 검색으로 영상 내용을 확인하세요. 칼로리는 체중과 시간, 강도를 반영한 보수적인 추정치로 주세요."""


def get_youtube_info(url):
    """유튜브 링크에서 영상 제목과 채널 이름을 가져옵니다. (oEmbed: API 키 필요 없음)"""
    res = requests.get("https://www.youtube.com/oembed", params={"url": url, "format": "json"}, timeout=10)
    res.raise_for_status()
    data = res.json()
    return {"title": data.get("title", ""), "channel": data.get("author_name", "")}


def analyze_youtube_workout(url, minutes, intensity, weight_kg, use_mock=False):
    """유튜브 운동 영상 정보로 소모 칼로리와 조언을 추정합니다. (영상 정보, 추정 결과)를 돌려줍니다."""
    try:
        info = get_youtube_info(url)
    except Exception:
        info = {"title": "(제목을 가져오지 못함)", "channel": ""}

    if use_mock or openai_client is None:
        return info, WorkoutEstimate(
            workout_type="(Mock) 전신 홈트 타바타", kcal=round(minutes * 7), main_parts="하체, 코어",
            advice="(Mock) 점프 동작은 무릎을 살짝 굽혀 착지하세요.",
            next_workout="(Mock) 상체가 적었으니 푸시업 10회 x 3세트, 마무리 스트레칭 5분")

    prompt = (f"영상 링크: {url}\n영상 제목: {info['title']}\n채널: {info['channel']}\n"
              f"따라 한 시간: {minutes}분, 체감 강도: {intensity}, 사용자 체중: {weight_kg}kg")
    try:
        response = openai_client.responses.parse(
            model=MODEL_NAME, instructions=WORKOUT_INSTRUCTION, input=prompt,
            tools=[{"type": "web_search"}], text_format=WorkoutEstimate)
    except Exception:
        # 웹 검색과 함께 쓸 수 없는 경우 검색 없이 다시 시도
        response = openai_client.responses.parse(
            model=MODEL_NAME, instructions=WORKOUT_INSTRUCTION, input=prompt, text_format=WorkoutEstimate)
    return info, response.output_parsed


# =========================================================
# 14. 신체 부위별 라인 운동 + 감정 캘린더
# =========================================================
LINE_WORKOUTS = {
    "복부 및 허리 라인": {"icon": "🧘‍♀️", "parts": ["복부", "허리"],
                    "workouts": ["데드버그", "플랭크", "버드독", "코어 안정화 운동"]},
    "팔뚝 및 상체 라인": {"icon": "💪", "parts": ["팔뚝", "가슴"],
                    "workouts": ["트라이셉스 익스텐션", "덤벨 컬", "벽 푸시업", "어깨 및 상체 스트레칭"]},
    "허벅지 및 엉덩이 라인": {"icon": "🍑", "parts": ["허벅지", "엉덩이"],
                      "workouts": ["스쿼트", "글루트 브릿지", "사이드 레그 리프트", "고관절 스트레칭"]},
    "종아리 및 하체 라인": {"icon": "🦵", "parts": ["종아리"],
                     "workouts": ["종아리 스트레칭", "카프 레이즈", "발목 가동성 운동", "가벼운 걷기"]},
}


def focus_line(log):
    """처음 대비 가장 덜 줄어든 부위가 속한 라인을 '이번 주 집중'으로 고릅니다."""
    rows = measurement_changes(log)
    if not rows:
        return None
    worst = max(rows, key=lambda r: r["처음 대비"])  # 덜 줄었거나 늘어난 부위
    for line, info in LINE_WORKOUTS.items():
        if worst["부위"] in info["parts"]:
            return line
    return None


def mood_calendar_html(log, d):
    """선택한 달의 감정 캘린더를 HTML 표로 만듭니다. (일기에 고른 기분 이모지 표시)"""
    cal = calendar.Calendar(firstweekday=6)  # 일요일부터
    cells = ""
    for week in cal.monthdayscalendar(d.year, d.month):
        for n in week:
            if n == 0:
                cells += '<div style="background:#F2F2F2;border-radius:8px;height:52px"></div>'
                continue
            key = f"{d.year}-{d.month:02d}-{n:02d}"
            diary = log["days"].get(key, {}).get("diary")
            emoji = diary["mood"].split()[0] if diary else ""
            bg = "#E2EBDD" if diary else "#F2F2F2"
            border = "2px solid #52785B" if n == d.day else "none"
            cells += (f'<div style="background:{bg};border:{border};border-radius:8px;height:52px;'
                      f'text-align:center;font-size:12px;color:#555;padding-top:4px">{n}'
                      f'<div style="font-size:18px">{emoji}</div></div>')
    head = "".join(f'<div style="text-align:center;font-size:13px;color:#555">{w}</div>'
                   for w in ["일", "월", "화", "수", "목", "금", "토"])
    return (f'<div style="display:grid;grid-template-columns:repeat(7,1fr);gap:6px;max-width:700px">'
            f'{head}{cells}</div>')


# =========================================================
# 15. 종합 컨디션 체크 (호르몬 주기 + 수면 + 활동량 + 섭취 칼로리)
#    네 가지를 따로 보지 않고 서로의 영향을 함께 봅니다.
#    (예: 황체기 + 수면 부족 -> 식욕이 더 올라가니 운동 강도를 낮추고 포만감 있는 식사)
# =========================================================
def holistic_check(summary, day, cycle):
    """네 가지 항목의 상태를 (이름, 상태 아이콘, 값, 한 줄 설명) 목록과 종합 메모로 돌려줍니다."""
    rows, notes = [], []

    # 1) 호르몬 (생리 주기)
    if cycle:
        rows.append(("🌸 호르몬 주기", "🔵", f"{cycle['phase']} ({cycle['day']}일째)", cycle["tip"].split(".")[0]))
    else:
        rows.append(("🌸 호르몬 주기", "⚪", "기록 없음", "사이드바 프로필에서 생리 주기를 켜면 반영돼요"))

    # 2) 수면
    sleep = day.get("sleep")
    if sleep:
        h = sleep["hours"]
        if h < 6:
            rows.append(("😴 수면", "🔴", f"{h}시간", "수면 부족: 식욕 호르몬이 늘어 단 음식이 당길 수 있어요"))
            notes.append("수면 부족")
        elif h < 7:
            rows.append(("😴 수면", "🟡", f"{h}시간", "조금 부족해요. 오늘은 30분 일찍 누워 보세요"))
        elif h <= 9:
            rows.append(("😴 수면", "🟢", f"{h}시간", "충분히 잤어요"))
        else:
            rows.append(("😴 수면", "🟡", f"{h}시간", "많이 잤어요. 피로가 쌓였는지 살펴보세요"))
    else:
        rows.append(("😴 수면", "⚪", "기록 없음", "'체성분·수분·수면' 탭에서 기록해 주세요"))

    # 3) 활동량 (운동 소모 + 걸음수)
    ex_kcal = summary["exercise_kcal"]
    steps = sum(e.get("steps", 0) or 0 for e in day["exercises"])
    step_txt = f", {steps:,}걸음" if steps else ""
    if not day["exercises"]:
        rows.append(("🏃 활동량", "⚪", "기록 없음", "'운동 기록' 탭에서 운동이나 걸음수를 기록해 주세요"))
    elif ex_kcal >= 300 or steps >= 8000:
        rows.append(("🏃 활동량", "🟢", f"{ex_kcal}kcal{step_txt}", "활동량이 충분해요. 회복과 단백질을 챙기세요"))
        notes.append("활동량 많음")
    elif ex_kcal >= 100 or steps >= 4000:
        rows.append(("🏃 활동량", "🟡", f"{ex_kcal}kcal{step_txt}", "조금 더 움직이면 좋아요 (걷기 20분 정도)"))
    else:
        rows.append(("🏃 활동량", "🔴", f"{ex_kcal}kcal{step_txt}", "오늘은 거의 움직이지 않았어요"))
        notes.append("활동량 적음")

    # 4) 섭취 칼로리 (목표 대비)
    intake, target = summary["intake"], summary["target_intake"]
    if not day["meals"]:
        rows.append(("🍚 섭취 칼로리", "⚪", "기록 없음", "'식단 기록' 탭에서 먹은 음식을 기록해 주세요"))
    else:
        ratio = intake / target
        if ratio > 1.1:
            rows.append(("🍚 섭취 칼로리", "🔴", f"{intake}/{target}kcal", f"목표보다 {intake - target}kcal 많아요"))
            notes.append("섭취 초과")
        elif ratio >= 0.8:
            rows.append(("🍚 섭취 칼로리", "🟢", f"{intake}/{target}kcal", "목표에 잘 맞췄어요"))
        else:
            rows.append(("🍚 섭취 칼로리", "🟡", f"{intake}/{target}kcal", f"아직 {target - intake}kcal 더 먹어도 돼요"))
            # 저녁까지 기록한 날만 '섭취 부족'으로 봐요. (하루 중간엔 아직 먹을 끼니가 남아 있으니까요)
            if summary["bmr"] > intake and any(m["meal"] == "저녁" for m in day["meals"]):
                notes.append("섭취 부족")

    # 서로 겹칠 때 생기는 영향 (규칙 기반 종합 메모)
    combo = []
    phase = cycle["phase"] if cycle else None
    if phase == "황체기" and "수면 부족" in notes:
        combo.append("황체기에 잠까지 부족하면 식욕이 크게 올라요. 간식은 단백질·과일로 미리 정해 두세요.")
    if phase == "월경기" and ("활동량 많음" in notes or "수면 부족" in notes):
        combo.append("월경기에는 피로가 쌓이기 쉬워요. 오늘은 강도를 낮추고 철분·따뜻한 음식을 챙기세요.")
    if phase in ("난포기", "배란기") and "활동량 적음" in notes and "수면 부족" not in notes:
        combo.append("에너지가 좋은 시기예요. 근력 운동을 하기 딱 좋은 날이에요.")
    if "수면 부족" in notes and "활동량 많음" in notes:
        combo.append("잠이 부족한데 운동량이 많아요. 부상 위험이 있으니 회복(스트레칭·수면)을 우선하세요.")
    if "섭취 초과" in notes and "활동량 적음" in notes:
        combo.append("많이 먹고 적게 움직였어요. 식후 15분 걷기로 가볍게 균형을 맞춰 보세요.")
    if "섭취 부족" in notes and "활동량 많음" in notes:
        combo.append("운동량에 비해 너무 적게 먹었어요. 근손실을 막으려면 단백질 위주로 더 드세요.")
    return rows, combo


def holistic_text(rows, combo):
    """AI에게 보낼 수 있도록 종합 체크 결과를 글로 바꿉니다."""
    lines = [f"- {name}: {value} {icon} ({desc})" for name, icon, value, desc in rows]
    if combo:
        lines.append("- 겹치는 영향: " + " / ".join(combo))
    return "[종합 컨디션 체크]\n" + "\n".join(lines)
