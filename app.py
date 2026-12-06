# app.py  -  사용자 화면 (Streamlit)
# 14주차 예제 app.py의 구조(세션 상태, 사이드바, chat_message, chat_input, 다운로드)를
# 그대로 살리고, 다이어트 기록 화면을 더했습니다.
# 실행:  streamlit run app.py
import calendar
import json
import os
import uuid
from datetime import date
from datetime import time as dt_time

import pandas as pd
import streamlit as st

import agent
import tools
from config import openai_client, KEY_PROBLEM, IS_CLOUD, APP_PASSWORD

# ---------------------------------------------------------
# [1] 기본 페이지 설정 및 타이틀  (Step 2. 화면 꾸미기)
# ---------------------------------------------------------
st.set_page_config(page_title="나를봄 - AI 다이어트 코치", page_icon="🌿", layout="wide")

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


def read_svg(name):
    with open(os.path.join(ASSETS, name), encoding="utf-8") as f:
        return f.read()


# 로고 + 이름 + 한 줄 소개 (세이지 그린 브랜드 색)
# 화면 위쪽 여백을 줄여 로고를 더 위로, 요약 숫자는 카드로 묶어 구별합니다.
st.markdown("""
<style>
.block-container {padding-top: 2.6rem;}
div[data-testid="stHorizontalBlock"]:has(div[data-testid="stMetric"]) div[data-testid="stMetric"] {
  background:#F1F6EE; border:1px solid #D5E2CF; border-radius:14px; padding:12px 14px;
}
/* 버튼 색을 브랜드 세이지 그린으로 (테마 파일이 없을 때도 같은 색이 되도록) */
button[kind="primary"], button[kind="primaryFormSubmit"],
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
  background-color:#52785B !important; border-color:#52785B !important; color:#FFFFFF !important;
}
button[kind="primary"]:hover, button[kind="primaryFormSubmit"]:hover,
[data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover {
  background-color:#344E41 !important; border-color:#344E41 !important;
}
.nb-chip {background:#FFFFFF;border:1px solid #D5E2CF;border-radius:999px;padding:4px 12px;
  font-size:0.88rem;color:#52785B;white-space:nowrap;}
/* 휴대폰 화면: 로고와 요약 카드를 작게 */
@media (max-width: 640px) {
  .nb-logo {width:72px !important;}
  .nb-name {font-size:2.2rem !important;}
  div[data-testid="stMetric"] {padding:6px 12px !important;}
  div[data-testid="stMetricValue"] {font-size:1.5rem !important;}
  .nb-chip {font-size:0.78rem; padding:3px 9px;}
}
</style>
""", unsafe_allow_html=True)
# 나를봄 소개 (메인 화면 제목 바로 아래에 항상 보여요)
INTRO = """
<div style="background:#F1F6EE;border:1px solid #D5E2CF;border-radius:16px;padding:16px 20px;margin-top:16px">
  <div style="color:#2F3E33;line-height:1.7;font-size:1.0rem">
    🌿 나의 <b>건강하고 아름다운 하루</b>를 살피기 위해, 먹는 것과 움직임, 몸의 변화와 잠, 마음까지
    <b>하루의 생활을 기록하고 관리하는</b> AI 웰니스 코치예요.
  </div>
  <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:10px">
    <span class="nb-chip">🍽️ <b>식단</b> 칼로리·영양 분석</span>
    <span class="nb-chip">🏃 <b>움직임</b> 운동·걸음 기록</span>
    <span class="nb-chip">⚖️ <b>몸과 쉼</b> 체성분·물·수면·사이즈</span>
    <span class="nb-chip">📝 <b>마음</b> 일기·목표·보상</span>
    <span class="nb-chip">💬 <b>코치</b> 내 기록을 읽고 대화로 조언</span>
  </div>
</div>
"""
SIDEBAR_INTRO = "🌿 **나를봄**은 식단·운동·수면·마음을 기록하면 AI 코치가 읽고 나에게 맞게 조언해 주는 웰니스 챗봇이에요."
st.markdown(f"""
<div style="display:flex;align-items:center;gap:18px;margin:0 0 0 -6px">
  <div class="nb-logo" style="width:120px;flex-shrink:0">{read_svg("logo.svg")}</div>
  <div>
    <div class="nb-name" style="font-size:3rem;font-weight:800;color:#344E41;line-height:1.05">나를봄</div>
    <div style="font-size:0.9rem;letter-spacing:0.14em;color:#64866B">NAREUL BOM · AI WELLNESS COACH</div>
    <div style="font-size:1.05rem;color:#52785B;margin-top:6px">나를 살피는 하루, 건강하게 피어나는 나.</div>
  </div>
</div>
{INTRO}
<hr style="border:none;border-top:2px solid #E2EBDD;margin:20px 0 18px 0">
""", unsafe_allow_html=True)

# 클라우드 비밀번호 (Secrets에 APP_PASSWORD가 있을 때만): 내 API 키를 아무나 쓰지 못하게 막아요.
if APP_PASSWORD and not st.session_state.get("unlocked"):
    pw = st.text_input("🔒 비밀번호를 입력해 주세요", type="password")
    if pw:
        if pw == APP_PASSWORD:
            st.session_state.unlocked = True
            st.rerun()
        st.error("비밀번호가 맞지 않아요.")
    st.stop()

DISCLAIMER = ("ⓘ 나를봄의 칼로리·영양·운동·컨디션 정보는 AI와 공식으로 계산한 **추정치**이며, "
              "의료적 진단이나 처방이 아니에요. 질환·통증·임신 중이거나 식사 문제가 걱정되면 의사·영양사와 상담하세요.")
GREETING = (
    "안녕하세요! 나를 살피는 AI 코치 **나를봄**이에요 🌿\n\n"
    "1. 앞쪽 탭에서 **식단, 운동, 체성분, 수면**을 기록해 주세요.\n"
    "2. 그다음 아래 추천 질문을 누르거나 편하게 물어보세요!"
)
MEALS = ["아침", "점심", "저녁", "간식"]
MEAL_ICONS = {"아침": "🌅", "점심": "☀️", "저녁": "🌙", "간식": "🍪"}
DEFAULT_PROFILE = {"sex": None, "age": None, "height": None, "weight": None, "target_weight": None, "goal": None,
                   "likes": "", "dislikes": "", "allergies": "",
                   "track_cycle": False, "last_period": None, "cycle_len": 28, "period_len": 5}

# ---------------------------------------------------------
# [2] 세션 상태 초기화
# ---------------------------------------------------------
# 클라우드: 기록을 접속한 사람의 화면에만 두고, 바디 사진도 접속마다 따로 보관합니다.
if IS_CLOUD:
    tools.SESSION_ONLY = True
    if "sid" not in st.session_state:
        st.session_state.sid = uuid.uuid4().hex
    if "body_photos" not in st.session_state:
        st.session_state.body_photos = {}  # 바디 사진: 서버 디스크가 아닌 이 접속(메모리)에만 보관
    tools.SESSION_PHOTOS = st.session_state.body_photos
if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "assistant", "content": GREETING}]  # 첫 인사말
if "last_response_id" not in st.session_state:
    st.session_state.last_response_id = None  # 대화 맥락 ID
if "log" not in st.session_state:
    st.session_state.log = tools.load_log()  # 저장된 기록 불러오기
if "food_result" not in st.session_state:
    st.session_state.food_result = None  # 방금 분석한 음식 사진 결과
if "meal_plan" not in st.session_state:
    st.session_state.meal_plan = None  # 방금 추천받은 맞춤 식단
if "weather" not in st.session_state:
    st.session_state.weather = None  # 불러온 날씨

log = st.session_state.log


def load_backup(uploaded):
    """백업 파일(json)을 읽어 기록을 되돌립니다."""
    try:
        data = json.load(uploaded)
    except Exception:
        data = None
    if not tools.is_valid_backup(data):
        st.error("나를봄 백업 파일이 아니에요. '나를봄_기록백업.json' 파일을 골라 주세요.")
        return
    st.session_state.log = data
    tools.save_log(data)
    st.rerun()


def profile_inputs(p, key):
    """프로필 입력 칸 (처음 화면과 사이드바에서 같이 사용). 빈 칸은 None"""
    sexes, goals = ["여성", "남성"], ["감량", "유지", "근육 증가"]
    out = {}
    out["sex"] = st.radio("성별", sexes, index=sexes.index(p["sex"]) if p["sex"] else None,
                          horizontal=True, key=f"{key}_sex")
    out["age"] = st.number_input("나이", 10, 100, p["age"], placeholder="예: 25", key=f"{key}_age")
    out["height"] = st.number_input("키 (cm)", 120, 220, p["height"], placeholder="예: 163", key=f"{key}_h")
    out["weight"] = st.number_input("현재 체중 (kg)", 30.0, 200.0, p["weight"], step=0.1,
                                    placeholder="예: 60.0", key=f"{key}_w")
    out["target_weight"] = st.number_input("목표 체중 (kg)", 30.0, 200.0, p["target_weight"], step=0.1,
                                           placeholder="예: 55.0", key=f"{key}_tw")
    out["goal"] = st.selectbox("목표", goals, index=goals.index(p["goal"]) if p["goal"] else None,
                               placeholder="선택해 주세요", key=f"{key}_goal")

    if out["height"] and out["sex"]:
        sw = tools.standard_weight(out["sex"], out["height"])
        st.caption(f"📏 키 {out['height']}cm의 정상 체중 범위는 **{sw['low']}~{sw['high']}kg** (BMI 18.5~22.9, "
                   f"대한비만학회 기준), 표준 체중은 약 **{sw['ideal']}kg**이에요. 목표를 정할 때 참고하세요.")
        if out["target_weight"] and out["target_weight"] < sw["low"]:
            st.warning(f"목표 체중 {out['target_weight']}kg은 BMI 18.5 아래(저체중)예요. 건강을 위해 {sw['low']}kg 이상을 권해요.")

    st.markdown("**🍽️ 음식 취향** (선택, 식단 추천에 반영돼요)")
    out["likes"] = st.text_input("좋아하는 음식·메뉴", p["likes"], placeholder="예: 떡볶이, 연어, 쌀국수", key=f"{key}_lk")
    out["dislikes"] = st.text_input("싫어하는 음식", p["dislikes"], placeholder="예: 오이, 가지", key=f"{key}_dl")
    out["allergies"] = st.text_input("알레르기", p["allergies"], placeholder="예: 갑각류, 땅콩", key=f"{key}_al")

    out.update(track_cycle=False, last_period=None, cycle_len=p["cycle_len"], period_len=p["period_len"])
    if out["sex"] == "여성":
        st.markdown("**🌸 생리 주기** (선택)")
        out["track_cycle"] = st.checkbox("운동·식단 추천에 생리 주기 반영하기", p["track_cycle"], key=f"{key}_tc")
        if out["track_cycle"]:
            last_date = st.date_input("최근 생리 시작일", value=date.fromisoformat(p["last_period"])
                                      if p["last_period"] else date.today(), key=f"{key}_lp")
            out["last_period"] = str(last_date)
            out["cycle_len"] = st.number_input("평균 주기 (일)", 20, 45, p["cycle_len"], key=f"{key}_cl")
            out["period_len"] = st.number_input("생리 기간 (일)", 2, 10, p["period_len"], key=f"{key}_pl")
    return out


def save_profile(new):
    """필수 칸이 다 채워졌는지 확인하고 저장합니다."""
    missing = [name for k, name in [("sex", "성별"), ("age", "나이"), ("height", "키"), ("weight", "현재 체중"),
                                    ("target_weight", "목표 체중"), ("goal", "목표")] if new[k] is None]
    if missing:
        st.warning("아직 비어 있어요: " + ", ".join(missing))
        return
    log["profile"] = new
    tools.save_log(log)
    st.rerun()


# ---------------------------------------------------------
# [2-1] 처음 화면: 앱 소개 + 프로필 입력 (또는 백업 불러오기)
#        프로필이 없으면 여기서 멈추고, 저장하면 기록 화면이 열립니다.
# ---------------------------------------------------------
if log["profile"] is None:
    start_new, from_backup = st.tabs(["🌱 처음 시작하기", "💾 백업 파일로 이어서 하기"])
    with start_new:
        st.caption("나에게 맞는 칼로리와 조언을 계산하기 위해 필요해요. 음식 취향과 생리 주기는 비워 둬도 괜찮아요.")
        with st.container(border=True):
            new_profile = profile_inputs(DEFAULT_PROFILE, "first")
            if st.button("🌿 나를봄 시작하기", type="primary", use_container_width=True):
                save_profile(new_profile)
    with from_backup:
        st.caption("전에 받아 둔 '나를봄_기록백업.json' 파일을 올리면 프로필과 기록을 그대로 이어서 쓸 수 있어요.")
        backup = st.file_uploader("백업 파일 올리기", type=["json"], key="first_backup")
        if backup and st.button("이 파일로 이어서 하기", type="primary"):
            load_backup(backup)
    if IS_CLOUD:
        st.caption("🔒 웹 버전은 기록과 바디 사진을 서버에 저장하지 않고, 지금 열린 화면에만 잠시 보관해요. "
                   "새로고침하거나 창을 닫으면 사라지니, 마치기 전에 사이드바에서 '내 기록 백업 받기'를 눌러 두세요.")
    st.caption(DISCLAIMER)
    st.stop()

profile = {**DEFAULT_PROFILE, **log["profile"]}  # 새로 생긴 항목은 기본값으로 채움

# ---------------------------------------------------------
# [3] 사이드바: 설정, 프로필, 날짜, 다운로드
# ---------------------------------------------------------
with st.sidebar:
    st.caption(SIDEBAR_INTRO)  # 사이드바에는 한두 줄 소개만
    st.header("⚙️ 설정")
    use_mock = st.toggle(
        "Mock(시뮬레이션) 모드",
        value=openai_client is None,  # API 키가 없으면 자동으로 켜짐
        help="API 키 없이 화면과 대화 흐름을 테스트합니다.",
    )
    if KEY_PROBLEM:
        st.error("🔑 " + KEY_PROBLEM)  # 키 문제 안내
    elif openai_client is None:
        st.caption("🔑 .env에 OPENAI_API_KEY가 없어 Mock 모드로만 동작합니다. "
                   "(.env 파일이 app.py와 같은 폴더에 있는지, 이름이 .env.txt가 아닌지 확인해 주세요.)")
    style = st.selectbox("코치 말투", list(agent.STYLE_GUIDE.keys()))


    st.divider()
    with st.expander("👤 내 프로필"):
        edited = profile_inputs(profile, "side")
        if st.button("프로필 저장", use_container_width=True):
            save_profile(edited)

    # 기록 백업·불러오기: 다른 기기나 다음 접속에서 이어 쓰기
    with st.expander("💾 기록 백업·불러오기", expanded=IS_CLOUD):
        if IS_CLOUD:
            st.caption("⚠️ 이 앱은 기록을 서버에 남기지 않아요. 창을 닫거나 새로고침하면 사라지니 "
                       "마치기 전에 꼭 백업을 받아 두세요. (바디 사진은 포함되지 않아요)")
        st.download_button("⬇️ 내 기록 백업 받기", json.dumps(log, ensure_ascii=False, indent=2).encode("utf-8"),
                           file_name="나를봄_기록백업.json", mime="application/json", use_container_width=True)
        backup = st.file_uploader("백업 파일 불러오기", type=["json"], key="side_backup")
        if backup and st.button("이 파일로 기록 되돌리기", use_container_width=True):
            load_backup(backup)

    st.divider()
    selected_date = st.date_input("📅 기록할 날짜", value=date.today())

    # 날씨: 무료 날씨 API로 불러오거나 직접 입력
    st.markdown("**🌤️ 오늘 날씨**")
    weather_mode = st.radio("날씨 입력 방법", ["불러오기", "직접 입력"], horizontal=True, label_visibility="collapsed")
    if weather_mode == "불러오기":
        city = st.selectbox("도시", list(tools.CITIES.keys()))
        if st.button("날씨 불러오기", use_container_width=True):
            try:
                st.session_state.weather = tools.get_weather(city)
            except Exception as e:
                st.error(f"날씨를 불러오지 못했어요. '직접 입력'을 써 주세요. ({e})")
        weather = st.session_state.weather
    else:
        sky = st.selectbox("날씨", ["맑음", "구름 조금", "흐림", "비", "눈", "미세먼지 나쁨"])
        temp = st.slider("기온 (°C)", -20, 40, 10)
        weather = {"city": "직접 입력", "temp": temp, "sky": sky}
    if weather:
        weather = {**weather, "season": tools.get_season(selected_date)}
        st.caption(f"{weather['city']} {weather['temp']}°C, {weather['sky']} ({weather['season']})")

# 선택한 날짜의 기록 꺼내기 (없으면 빈 기록 만들기)
day_key = str(selected_date)
if day_key not in log["days"]:
    log["days"][day_key] = tools.empty_day()
day = log["days"][day_key]
summary = tools.summarize_day(profile, day)
cycle = None
if profile["sex"] == "여성" and profile["track_cycle"]:
    cycle = tools.cycle_phase(profile["last_period"], profile["cycle_len"], profile["period_len"], selected_date)
log.setdefault("measurements", {})  # 주간 사이즈 기록 {날짜: {부위: cm}}
log.setdefault("goals", [])  # 단계별 목표 목록
log.setdefault("videos", {})  # 내 운동 영상 모음 {링크: {제목, 부위, 횟수, ...}}
log.setdefault("settings", {"photo_freq": "주 1회"})  # 바디 사진 주기
if log["settings"].get("water_goal"):  # 직접 정한 하루 물 목표가 있으면 그 값을 사용
    summary["water_goal_ml"] = log["settings"]["water_goal"]
newly_achieved = tools.check_goals(log, profile, selected_date)  # 새로 달성한 목표 확인
if newly_achieved:
    tools.save_log(log)
today_text = tools.day_to_text(profile, day, summary, weather, cycle,
                               tools.measurement_text(log), tools.goals_text(log, profile),
                               tools.diary_text(log, day_key))  # AI에게 넘길 오늘의 기록

def save_and_rerun():
    tools.save_log(log)
    st.rerun()


# ---------------------------------------------------------
# [4] 오늘의 요약 숫자 (대시보드)
# ---------------------------------------------------------
st.markdown("<div style='font-weight:700;color:#344E41;margin-bottom:6px'>📊 오늘의 요약</div>", unsafe_allow_html=True)
c1, c2, c3, c4, c5 = st.columns(5)
# 기록하지 않은 항목은 0이 아니라 '미기록'으로 보여 줍니다.
c1.metric(f"🍚 섭취 (목표 {summary['target_intake']})",
          f"{summary['intake']} kcal" if summary["meals_logged"] else "미기록")
c2.metric("🔥 운동 소모", f"{summary['exercise_kcal']} kcal" if summary["ex_logged"] else "미기록")
c3.metric("⚖️ 칼로리 수지", f"{summary['balance']:+} kcal" if summary["meals_logged"] else "—",
          help="섭취 - (기초대사량·일상활동 + 운동) 소모. 음수면 적자(감량 방향)입니다. "
               "식사를 하나 이상 기록하면 계산돼요. (기록한 식사 기준)")
c4.metric(f"💧 수분 (목표 {summary['water_goal_ml']}ml)",
          f"{summary['water_ml']} ml" if summary["water_ml"] else "미기록")
c5.metric(f"📏 체중 (BMI {summary['bmi']})", f"{summary['weight']} kg")

# 🎯 목표 칼로리 산출 근거 + 키에 맞는 표준 체중
with st.expander("🎯 목표 칼로리는 어떻게 정해졌나요? · 내 키의 표준 체중"):
    basis, floored = tools.calorie_basis(profile, summary)
    st.dataframe(pd.DataFrame(basis, columns=["단계", "값", "설명"]), hide_index=True, use_container_width=True)
    if floored:
        st.info("감량 폭(-500kcal)을 그대로 빼면 기초대사량보다 적어져서, 몸에 필요한 최소량인 기초대사량을 목표로 잡았어요. "
                "운동을 기록하면 목표 섭취량도 그만큼 늘어나요.")
    sw = tools.standard_weight(profile["sex"], profile["height"])
    st.markdown(f"📏 **키 {profile['height']}cm 기준** 정상 체중 범위 **{sw['low']}~{sw['high']}kg** "
                f"(BMI 18.5~22.9, 대한비만학회 기준) · 표준 체중 약 **{sw['ideal']}kg** "
                f"(키(m)² × {21 if profile['sex'] == '여성' else 22}) · 내 목표 체중 {profile['target_weight']}kg")
    if profile["target_weight"] < sw["low"]:
        st.warning("목표 체중이 정상 범위보다 낮아요. 프로필에서 목표를 다시 살펴보세요.")
    st.caption("※ 일반 성인 기준의 추정치예요. 근육량·건강 상태에 따라 알맞은 값은 달라질 수 있어요.")

# 💬 어느 탭에서든 바로 코치에게 묻기 (답은 '코치와 대화' 탭의 대화 기록에도 이어서 남아요)
with st.form("quick_ask", clear_on_submit=True, border=False):
    qa1, qa2 = st.columns([5, 1], vertical_alignment="bottom")
    quick_q = qa1.text_input("🌿 코치에게 바로 물어보기", placeholder="예: 지금 배고픈데 뭐 먹을까? / 오늘 운동 뭐 하면 좋아?")
    ask = qa2.form_submit_button("물어보기", type="primary", use_container_width=True)
if ask and quick_q.strip():
    with st.spinner("오늘 기록을 살펴보는 중..."):
        try:
            ai_text, new_id = agent.get_ai_response(
                user_text=quick_q, today_text=today_text,
                previous_id=st.session_state.last_response_id, style=style, use_mock=use_mock,
            )
        except Exception as e:
            ai_text, new_id = f"⚠️ 답변을 가져오지 못했어요: {e}", st.session_state.last_response_id
    st.session_state.messages += [{"role": "user", "content": quick_q},
                                  {"role": "assistant", "content": ai_text}]
    st.session_state.last_response_id = new_id
    st.session_state.quick_answer = (quick_q, ai_text)
# 답변 자리도 항상 같은 자리에 둡니다 (보던 탭이 바뀌지 않도록)
quick_box = st.container()
if st.session_state.get("quick_answer"):
    q, a = st.session_state.quick_answer
    with quick_box:
        with st.container(border=True, height=320):  # 답이 길면 이 안에서 스크롤
            st.markdown(f"🙋 **{q}**")
            st.markdown(a)
        if st.button("✕ 답변 닫기", key="close_quick"):
            st.session_state.quick_answer = None
            st.rerun()
        st.caption("이어서 대화하려면 '💬 코치와 대화' 탭으로 가세요. 방금 나눈 대화도 거기에 남아 있어요.")

# 안내 문구 자리 (항상 같은 자리에 두어야 기록 후에도 보던 탭이 유지됩니다)
notice = st.container()
badges = []
if weather:
    badges.append(f"🌤️ {weather['city']} {weather['temp']}°C {weather['sky']} · {weather['season']}")
if cycle:
    badges.append(f"🌸 {cycle['phase']} (주기 {cycle['day']}일째): {cycle['tip']}")
since = tools.days_since_last_measure(log, selected_date)
with notice:
    if IS_CLOUD:
        st.caption("💾 웹 버전은 새로고침하거나 창을 닫으면 기록이 사라져요. 사이드바 '기록 백업·불러오기'에서 백업을 받아 두세요.")
    if badges:
        st.caption("  |  ".join(badges))
    for g in newly_achieved:
        st.balloons()
        st.success(f"🎉 {g['stage']}단계 목표 달성! ({g['metric']} {g['target']}) 약속한 보상: 🎁 {g['reward']}")
    photo_left = tools.photo_days_left(log["settings"]["photo_freq"], selected_date)
    if photo_left is not None and photo_left <= 0:
        st.caption(f"📷 바디 사진을 찍을 때예요! ({log['settings']['photo_freq']}) '사이즈·바디 사진' 탭에서 올려 주세요.")
    if since is None or since >= 7:
        st.caption("📐 이번 주 신체 사이즈를 아직 안 쟀어요. '사이즈·바디 사진' 탭에서 기록해 보세요!"
                   if since is None else f"📐 사이즈를 잰 지 {since}일 지났어요. 이번 주 사이즈를 재 볼까요?")
if summary["meals_logged"]:
    st.progress(min(summary["intake"] / summary["target_intake"], 1.0),
                text=f"오늘 더 먹어도 되는 양: {max(summary['remaining'], 0)} kcal (기록한 식사 기준)")
else:
    st.progress(0.0, text=f"아직 식사 기록이 없어요. 오늘 목표 섭취량은 {summary['target_intake']} kcal예요.")

# 하루 흐름 순서: 기록하기 → 하루 마감(일기, 코치) → 변화 확인(그래프) → 최종 골인 지점(목표·보상)
tab_food, tab_ex, tab_body, tab_size, tab_diary, tab_chat, tab_chart, tab_goal = st.tabs(
    ["📸 식단 기록", "⌚ 운동 기록", "⚖️ 체성분·수분·수면", "📐 사이즈·바디 사진",
     "📝 오늘의 일기", "💬 코치와 대화", "📈 변화 그래프", "🏆 목표·보상"]
)

# ---------------------------------------------------------
# [5] 식단 기록: 사진 분석 + 직접 입력
# ---------------------------------------------------------
with tab_food:
    meal = st.radio("어떤 끼니인가요?", MEALS, horizontal=True)
    # 끼니를 바꾸면 이전 분석 결과를 지우고, 끼니마다 따로 된 빈 입력창을 보여 줍니다.
    if st.session_state.get("last_meal") != meal:
        st.session_state.last_meal = meal
        st.session_state.food_result = None
    input_key = f"{meal}_{st.session_state.setdefault('food_input_ver', 0)}"  # 저장 후 숫자를 올려 입력창 비우기
    photo = st.file_uploader(f"{meal}에 먹은 음식 사진을 올려주세요", type=["jpg", "jpeg", "png", "webp"],
                             key=f"photo_{input_key}")
    st.caption("ⓘ 음식 사진은 칼로리 분석을 위해 OpenAI로 보내져요. 사람 얼굴이 나오지 않게 음식만 찍어 주세요.")
    if photo:
        st.image(photo, width=300)
        if st.button("🔍 칼로리 분석하기"):
            with st.spinner("사진 속 음식을 분석 중..."):
                try:
                    st.session_state.food_result = tools.analyze_food_image(photo, meal, use_mock)
                except Exception as e:
                    st.error(f"분석 중 오류가 났어요: {e}")

    # 사진 없이 글로 입력 -> AI가 칼로리 계산 (결과는 사진 분석과 같은 표로 아래에 나와요)
    st.markdown("**✍️ 사진 없이 글로 입력하기**")
    food_text = st.text_area(f"{meal}에 먹은 음식과 양", placeholder="예: 김치찌개 1인분, 공기밥 반 공기, 계란말이 2조각",
                             height=80, key=f"text_{input_key}")
    if st.button("🔍 칼로리 계산하기"):
        if not food_text.strip():
            st.warning("먹은 음식을 먼저 적어 주세요.")
        else:
            with st.spinner("칼로리를 계산하는 중..."):
                try:
                    st.session_state.food_result = tools.analyze_food_text(food_text, meal, use_mock)
                except Exception as e:
                    st.error(f"계산 중 오류가 났어요: {e}")

    result = st.session_state.food_result
    if result:
        st.subheader(f"분석 결과: 총 {result.total_kcal} kcal")
        st.caption("양이 실제와 다르면 다시 적어서 계산하거나, 아래에서 숫자로 직접 입력해 주세요.")
        st.dataframe(pd.DataFrame([f.model_dump() for f in result.foods]).rename(columns={
            "name": "음식", "amount": "양", "kcal": "칼로리", "carbs_g": "탄수(g)", "protein_g": "단백질(g)", "fat_g": "지방(g)",
            "sodium_mg": "나트륨(mg)", "sugar_g": "당류(g)", "fiber_g": "식이섬유(g)"}),
            hide_index=True)
        st.info(result.comment)
        if st.button(f"✅ '{meal}' 기록에 추가"):
            for f in result.foods:
                day["meals"].append({"meal": meal, "name": f.name, **f.model_dump(exclude={"name", "amount"})})
            st.session_state.food_result = None
            st.session_state.food_input_ver += 1  # 사진·글 입력창 비우기
            save_and_rerun()

    # 맞춤 식단 추천: 좋아하는 음식 + 남은 칼로리 + 날씨 + 생리 주기
    st.divider()
    st.markdown("**🍱 맞춤 식단 추천** (내 취향, 남은 칼로리, 날씨, 컨디션을 반영해요)")
    if not profile["likes"]:
        st.caption("※ 왼쪽 프로필에 좋아하는 음식을 적어 두면 더 잘 맞춰 드려요.")
    plan_request = st.text_input("추가 요청 (선택)", placeholder="예: 저녁은 편의점에서 사 먹을 거야 / 매운 거 당겨")
    if st.button("🍱 남은 끼니 식단 추천받기"):
        with st.spinner("내 취향과 날씨에 맞는 메뉴를 고르는 중..."):
            try:
                st.session_state.meal_plan = tools.recommend_meals(today_text, plan_request, use_mock)
            except Exception as e:
                st.error(f"추천 중 오류가 났어요: {e}")
    plan = st.session_state.meal_plan
    if plan:
        for i, m in enumerate(plan.menus):
            mc1, mc2 = st.columns([5, 1])
            mc1.markdown(f"**[{m.meal}] {m.name}** · {m.kcal}kcal · 단백질 {m.protein_g}g  \n{m.reason}")
            if mc2.button("✅ 먹었어요", key=f"ate_{i}"):
                day["meals"].append({"meal": m.meal if m.meal in MEALS else meal, "name": m.name,
                                     "kcal": m.kcal, "protein_g": m.protein_g})
                plan.menus.pop(i)
                save_and_rerun()
        st.info(f"총 {plan.total_kcal}kcal · {plan.tip}")
    st.divider()

    with st.expander("칼로리를 이미 알고 있다면 숫자로 직접 입력"):
        with st.form("manual_food", clear_on_submit=True):
            name = st.text_input("음식 이름", placeholder="예: 편의점 샐러드 (포장지 표기)")
            kcal = st.number_input("칼로리 (kcal)", 0, 3000, 0)
            protein = st.number_input("단백질 (g, 모르면 0)", 0, 300, 0)
            if st.form_submit_button("추가") and name:
                day["meals"].append({"meal": meal, "name": name, "kcal": kcal, "protein_g": protein})
                save_and_rerun()

    if day["meals"]:
        # 끼니별로 나눠서 보여 주기 (나중에 아침을 추가해도 아침 칸에 들어감)
        st.markdown("**🍽️ 오늘 먹은 음식**")
        editing = st.session_state.get("editing_meal")  # 수정 중인 기록 번호
        for meal_name in MEALS:
            items = [(i, m) for i, m in enumerate(day["meals"]) if m["meal"] == meal_name]
            if not items:
                continue
            with st.container(border=True):
                st.markdown(f"**{MEAL_ICONS[meal_name]} {meal_name}** · {sum(m['kcal'] for _, m in items)} kcal")
                for i, m in items:
                    if editing == i:  # 수정 모드: 입력칸 + 저장/취소
                        e1, e2, e3, e4, e5, e6 = st.columns([3, 1.2, 1.2, 1.2, 0.8, 0.8])
                        new_name = e1.text_input("음식", m["name"], key=f"en_{i}", label_visibility="collapsed")
                        new_kcal = e2.number_input("kcal", 0, 5000, int(m["kcal"]), key=f"ek_{i}",
                                                   label_visibility="collapsed")
                        new_prot = e3.number_input("단백질", 0, 500, int(m.get("protein_g", 0)), key=f"ep_{i}",
                                                   label_visibility="collapsed")
                        new_meal = e4.selectbox("끼니", MEALS, MEALS.index(m["meal"]), key=f"em_{i}",
                                                label_visibility="collapsed")
                        if e5.button("저장", key=f"save_{i}", type="primary"):
                            m.update({"name": new_name, "kcal": new_kcal, "protein_g": new_prot, "meal": new_meal})
                            st.session_state.editing_meal = None
                            save_and_rerun()
                        if e6.button("취소", key=f"cancel_{i}"):
                            st.session_state.editing_meal = None
                            st.rerun()
                    else:  # 보기 모드: 이름, 칼로리, 단백질 + 수정/삭제
                        r1, r2, r3, r4, r5 = st.columns([4.2, 1.2, 1.2, 0.8, 0.8])
                        r1.write(m["name"])
                        r2.write(f"{m['kcal']} kcal")
                        r3.write(f"단백질 {m.get('protein_g', 0)}g")
                        if r4.button("수정", key=f"edit_{i}"):
                            st.session_state.editing_meal = i
                            st.rerun()
                        if r5.button("삭제", key=f"del_{i}"):
                            day["meals"].pop(i)
                            st.session_state.editing_meal = None
                            save_and_rerun()
        with st.expander("영양소 자세히 보기"):
            st.dataframe(pd.DataFrame(day["meals"]).fillna(0).rename(columns={
                "meal": "끼니", "name": "음식", "kcal": "칼로리", "carbs_g": "탄수(g)", "protein_g": "단백질(g)",
                "fat_g": "지방(g)", "sodium_mg": "나트륨(mg)", "sugar_g": "당류(g)", "fiber_g": "식이섬유(g)"}),
                hide_index=True)

        # 영양 밸런스: 하루 권장량 대비 과다/부족 + 조언
        st.markdown("**🥗 오늘의 영양 밸런스** (하루 권장량 대비)")
        balance = tools.nutrition_balance(day, summary)
        st.dataframe(pd.DataFrame(balance), hide_index=True)
        tips = tools.nutrition_tips(balance)
        if tips:
            st.warning("\n\n".join(tips))
        else:
            st.success("지금까지는 영양 균형이 좋아요! 👍")
        st.caption("※ 일반 성인 하루 전체 기준이라 하루 중간에는 '부족'으로 보일 수 있어요. "
                   "숫자로 직접 입력한 음식은 칼로리·단백질 외 영양소가 0으로 계산돼요.")

# ---------------------------------------------------------
# [6] 운동 기록: 직접 입력 + 스마트워치 CSV
# ---------------------------------------------------------
with tab_ex:
    st.caption("⌚ 갤럭시 워치, 미밴드, 애플워치 등 스마트워치는 **직접 입력**과 **CSV 파일** 방식으로 지원해요. "
               "워치 앱(삼성 헬스, Mi Fitness, 건강 앱 등)에서 확인한 운동 시간·소모 칼로리·걸음수를 옮겨 적거나 CSV로 올려 주세요. "
               "실시간 자동 연동은 지원하지 않아요. 워치가 없으면 '워치 없이 예상값 계산'을 골라 주세요.")
    col_a, col_b = st.columns(2)
    with col_a:
        # 폼 대신 일반 입력칸: '직접 입력'을 고르면 바로 이름 칸이 나타나요
        ex_ver = st.session_state.setdefault("ex_ver", 0)  # 추가 후 숫자를 올려 입력칸 비우기
        ex_type = st.selectbox("운동 종류", ["걷기", "달리기", "실내 사이클", "수영", "근력 운동", "요가/스트레칭",
                                         "기타", "직접 입력"], key=f"ex_type_{ex_ver}")
        custom_ex = ""
        if ex_type == "직접 입력":
            custom_ex = st.text_input("운동 이름", placeholder="예: 줄넘기, 필라테스, 등산", key=f"ex_name_{ex_ver}")
        minutes = st.number_input("운동 시간 (분)", 0, 600, 30, key=f"ex_min_{ex_ver}")
        kcal_mode = st.radio("소모 칼로리", ["⌚ 워치 값 입력", "🧮 워치 없이 예상값 계산"], horizontal=True,
                             key=f"ex_mode_{ex_ver}")
        if kcal_mode.startswith("⌚"):
            ex_kcal = st.number_input("소모 칼로리 (워치 표시값, kcal)", 0, 3000, 150, key=f"ex_kcal_{ex_ver}")
            ex_source = "직접 입력"
        else:
            intensity = st.select_slider("운동 강도", tools.INTENSITIES, "보통", key=f"ex_int_{ex_ver}",
                                         help="가볍게: 대화가 편함 / 보통: 숨이 차지만 말은 가능 / 힘들게: 말하기 어려움")
            met, ex_kcal = tools.estimate_exercise_kcal(ex_type, minutes, summary["weight"], intensity)
            st.info(f"예상 소모 칼로리 **약 {ex_kcal} kcal**  \n"
                    f"= 운동 강도 {met} MET × 체중 {summary['weight']}kg × {minutes}분({round(minutes / 60, 2)}시간)")
            st.caption("※ 운동 강도(MET) 표준값으로 계산한 추정치예요. 실제 소모량은 사람마다 달라요.")
            ex_source = f"예상값 ({intensity}, {met} MET)"
        if st.button("운동 추가"):
            if ex_type == "직접 입력" and not custom_ex.strip():
                st.warning("운동 이름을 적어 주세요.")
            else:
                day["exercises"].append({"type": custom_ex.strip() or ex_type, "minutes": minutes, "kcal": ex_kcal,
                                         "steps": 0, "source": ex_source})
                st.session_state.ex_ver += 1
                save_and_rerun()
    with col_b:
        csv_file = st.file_uploader("스마트워치 운동 기록 CSV", type=["csv"],
                                    help="열 이름: 운동종류, 운동시간(분), 소모칼로리(kcal), 걸음수(선택)")
        if csv_file and st.button("CSV 불러오기"):
            try:
                day["exercises"].extend(tools.read_watch_csv(csv_file))
                save_and_rerun()
            except Exception as e:
                st.error(f"CSV 형식을 확인해 주세요: {e}")
        sample_csv = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_watch_data.csv")
        if os.path.exists(sample_csv):
            with open(sample_csv, "rb") as f:
                st.download_button("📄 CSV 예시 파일 받기", f.read(), file_name="sample_watch_data.csv", mime="text/csv")

    # 유튜브 영상을 보고 따라 했다면: 링크 + 시간 + 강도 -> AI가 칼로리 추정·조언
    with st.expander("▶️ 유튜브 영상 보고 따라 했어요", expanded=True):
        st.caption("AI가 영상을 직접 보지는 못해요. 영상 제목·채널과 따라 한 시간, 강도로 칼로리를 추정하고 조언해요.")
        yt_url = st.text_input("유튜브 링크", placeholder="https://www.youtube.com/watch?v=...",
                               key=f"yt_url_{st.session_state.setdefault('yt_ver', 0)}")
        y1, y2 = st.columns(2)
        yt_min = y1.number_input("따라 한 시간 (분)", 1, 300, 20)
        yt_int = y2.select_slider("체감 강도", ["가볍게", "보통", "힘들게", "아주 힘들게"], "보통")
        def save_video(url, title, parts="", memo="", done=False):
            """영상 모음에 링크를 저장(이미 있으면 갱신)합니다."""
            v = log["videos"].setdefault(url, {"title": title, "parts": parts, "memo": memo,
                                               "count": 0, "last": None, "saved": day_key})
            v["title"] = title or v["title"]
            v["parts"] = parts or v["parts"]
            if done:
                v["count"] += 1
                v["last"] = day_key

        b1, b2 = st.columns(2)
        if b2.button("📌 분석 없이 링크만 저장"):
            if "youtu" not in yt_url:
                st.warning("유튜브 링크를 붙여넣어 주세요.")
            else:
                try:
                    title = tools.get_youtube_info(yt_url)["title"]
                except Exception:
                    title = yt_url  # 제목을 못 가져오면 링크를 제목으로
                save_video(yt_url, title)
                st.session_state.yt_ver += 1
                save_and_rerun()
        if b1.button("🔍 영상 운동 분석하기"):
            if "youtu" not in yt_url:
                st.warning("유튜브 링크를 붙여넣어 주세요.")
            else:
                with st.spinner("영상 정보를 찾아보고 칼로리를 계산하는 중..."):
                    try:
                        st.session_state.yt_result = (yt_url, yt_min) + tools.analyze_youtube_workout(
                            yt_url, yt_min, yt_int, summary["weight"], use_mock)
                    except Exception as e:
                        st.error(f"분석 중 오류가 났어요: {e}")
        if st.session_state.get("yt_result"):
            url, mins, info, est = st.session_state.yt_result
            st.markdown(f"**🎬 {info['title']}** {('· ' + info['channel']) if info['channel'] else ''}")
            st.markdown(f"- 운동: {est.workout_type} ({mins}분) · 주요 부위: {est.main_parts}\n"
                        f"- 추정 소모: **{est.kcal} kcal**\n- 💡 조언: {est.advice}\n- ➕ 추가 추천: {est.next_workout}")
            if st.button("✅ 운동 기록에 추가"):
                day["exercises"].append({"type": f"유튜브: {info['title'][:30] or est.workout_type}",
                                         "minutes": mins, "kcal": est.kcal, "steps": 0, "source": "유튜브",
                                         "url": url})
                save_video(url, info["title"] or est.workout_type, est.main_parts, done=True)  # 영상 모음에도 저장
                st.session_state.yt_result = None
                st.session_state.yt_ver += 1  # 링크 입력칸 비우기
                save_and_rerun()

    # 내 운동 영상 모음: 저장해 둔 링크를 다음에 다시 찾아보기
    if log["videos"]:
        with st.expander(f"📚 내 운동 영상 모음 ({len(log['videos'])}개)"):
            keyword = st.text_input("검색 (제목·부위·메모)", placeholder="예: 하체, 타바타, 스트레칭")
            for vi, (url, v) in enumerate(sorted(log["videos"].items(), key=lambda kv: kv[1].get("last") or kv[1]["saved"],
                                                 reverse=True)):
                text = f"{v['title']} {v['parts']} {v['memo']}"
                if keyword and keyword not in text:
                    continue
                c1, c2, c3 = st.columns([5, 3, 0.8])
                c1.markdown(f"[▶️ {v['title']}]({url})" + (f"  \n:gray[부위: {v['parts']}]" if v["parts"] else ""))
                memo = c2.text_input("메모", v["memo"], key=f"vmemo_{vi}", placeholder="메모 (예: 무릎 아프면 패스)",
                                     label_visibility="collapsed")
                if memo != v["memo"]:  # 메모를 고치면 바로 저장
                    v["memo"] = memo
                    tools.save_log(log)
                c2.caption(f"따라 한 횟수 {v['count']}회" + (f" · 마지막 {v['last']}" if v["last"] else " · 아직 안 해 봄"))
                if c3.button("삭제", key=f"vdel_{vi}"):
                    log["videos"].pop(url)
                    save_and_rerun()

    # 오늘 한 운동 목록: 줄마다 수정 / 삭제 (식단 기록과 같은 방식)
    if day["exercises"]:
        st.markdown(f"**🏃 오늘 한 운동** · 총 {summary['exercise_kcal']} kcal")
        editing_ex = st.session_state.get("editing_ex")
        with st.container(border=True):
            for i, e in enumerate(day["exercises"]):
                if editing_ex == i:  # 수정 모드
                    x1, x2, x3, x4, x5 = st.columns([3.4, 1.3, 1.3, 0.8, 0.8])
                    new_type = x1.text_input("운동", e["type"], key=f"xt_{i}", label_visibility="collapsed")
                    new_min = x2.number_input("분", 0, 600, int(e["minutes"]), key=f"xm_{i}",
                                              label_visibility="collapsed")
                    new_kcal = x3.number_input("kcal", 0, 5000, int(e["kcal"]), key=f"xk_{i}",
                                               label_visibility="collapsed")
                    if x4.button("저장", key=f"xsave_{i}", type="primary"):
                        e.update({"type": new_type, "minutes": new_min, "kcal": new_kcal})
                        st.session_state.editing_ex = None
                        save_and_rerun()
                    if x5.button("취소", key=f"xcancel_{i}"):
                        st.session_state.editing_ex = None
                        st.rerun()
                else:  # 보기 모드
                    x1, x2, x3, x4, x5 = st.columns([3.4, 1.3, 1.3, 0.8, 0.8])
                    link = f" [▶️]({e['url']})" if e.get("url") else ""
                    x1.markdown(f"{e['type']}{link}  \n:gray[{e['source']}]")
                    x2.write(f"{e['minutes']}분")
                    x3.write(f"{e['kcal']} kcal")
                    if x4.button("수정", key=f"xedit_{i}"):
                        st.session_state.editing_ex = i
                        st.rerun()
                    if x5.button("삭제", key=f"xdel_{i}"):
                        day["exercises"].pop(i)
                        st.session_state.editing_ex = None
                        save_and_rerun()

# ---------------------------------------------------------
# [7] 체중, 체지방, 수분
# ---------------------------------------------------------
with tab_body:
    st.caption("⚖️ 인바디나 스마트 체중계 결과지를 보고 입력해 주세요. 모르는 칸은 0으로 두면 돼요.")
    with st.form("body"):
        b1, b2, b3, b4 = st.columns(4)
        w = b1.number_input("체중 (kg)", 30.0, 200.0, float(summary["weight"]), step=0.1)
        muscle = b2.number_input("골격근량 (kg)", 0.0, 100.0, float(day.get("muscle") or 0.0), step=0.1)
        fat_mass = b3.number_input("체지방량 (kg)", 0.0, 150.0, float(day.get("fat_mass") or 0.0), step=0.1)
        body_water = b4.number_input("체수분 (L)", 0.0, 100.0, float(day.get("body_water") or 0.0), step=0.1)
        b5, b6, b7, _ = st.columns(4)
        bf = b5.number_input("체지방률 (%)", 0.0, 70.0, float(day["body_fat"] or 0.0), step=0.1,
                             help="0으로 두면 체지방량 ÷ 체중으로 자동 계산해요.")
        bmi = b6.number_input("BMI", 0.0, 60.0, float(day.get("bmi") or 0.0), step=0.1,
                              help="0으로 두면 키와 체중으로 자동 계산해요.")
        bmr = b7.number_input("기초대사량 (kcal)", 0, 4000, int(day.get("bmr") or 0),
                              help="입력하면 공식 대신 이 값으로 목표 칼로리를 계산해요.")
        if st.form_submit_button("저장"):
            day["weight"] = w
            day["muscle"] = muscle or None
            day["fat_mass"] = fat_mass or None
            day["body_water"] = body_water or None
            if not bf and fat_mass:
                bf = round(fat_mass / w * 100, 1)  # 체지방률 자동 계산
            day["body_fat"] = bf or None
            day["bmi"] = bmi or None
            day["bmr"] = bmr or None
            save_and_rerun()

    # 저장된 값 요약 (자동 계산 값 포함)
    s1, s2, s3, s4 = st.columns(4)
    s1.metric("골격근량", f"{summary['muscle']} kg" if summary["muscle"] else "-")
    s2.metric("체지방률", f"{summary['body_fat']} %" if summary["body_fat"] else "-")
    s3.metric("BMI", summary["bmi"])
    s4.metric("기초대사량", f"{summary['bmr']} kcal", help=f"{summary['bmr_source']} (Mifflin-St Jeor 공식 또는 인바디 값)")
    st.divider()

    # 수면 기록: 어젯밤 잠든 시간 ~ 오늘 아침 깬 시간
    st.markdown("**😴 지난밤 수면**")
    sleep = day.get("sleep") or {}
    with st.form("sleep_form"):
        # 시와 분을 각각 드롭다운으로 골라요 (분은 1분 단위)
        def time_pick(col, label, default, key):
            col.markdown(f"**{label}**")
            h_col, m_col = col.columns(2)
            hh = h_col.selectbox("시", range(24), index=default.hour, format_func=lambda h: f"{h:02d}시", key=f"{key}_h")
            mm = m_col.selectbox("분", range(60), index=default.minute, format_func=lambda m: f"{m:02d}분", key=f"{key}_m")
            return dt_time(hh, mm)

        t1, t2 = st.columns(2)
        bed = time_pick(t1, "🛏️ 잠자리에 든 시간", tools.parse_time(sleep.get("bed", "23:30")), "bed")
        wake = time_pick(t2, "⏰ 깬 시간", tools.parse_time(sleep.get("wake", "07:00")), "wake")
        old_q = sleep.get("quality") if sleep.get("quality") in tools.SLEEP_QUALITY else "😐 보통"
        quality = st.select_slider("잠의 질", tools.SLEEP_QUALITY, old_q)
        if st.form_submit_button("수면 저장"):
            day["sleep"] = {"bed": bed.strftime("%H:%M"), "wake": wake.strftime("%H:%M"),
                            "hours": tools.sleep_hours(bed, wake), "quality": quality}
            save_and_rerun()
    if day.get("sleep"):
        h = day["sleep"]["hours"]
        msg = f"총 수면 **{h}시간** ({day['sleep']['bed']} → {day['sleep']['wake']}, {day['sleep']['quality']})"
        if h < 6:
            st.warning(msg + " · 잠이 부족하면 식욕이 늘고 운동 효율이 떨어져요. 오늘은 무리하지 마세요.")
        elif h <= 9:
            st.success(msg + " · 권장 수면(7~9시간)에 가까워요 👍")
        else:
            st.info(msg + " · 조금 많이 잤어요. 가벼운 스트레칭으로 몸을 깨워 보세요.")
    st.divider()

    st.markdown(f"**💧 오늘 마신 물: {day['water_ml']} ml / 목표 {summary['water_goal_ml']} ml**")
    st.progress(min(day["water_ml"] / summary["water_goal_ml"], 1.0))
    # 직접 입력: 130ml처럼 원하는 양을 더하기 (최대 3,000ml)
    wa, wb, wc = st.columns([2, 1, 2])
    custom_ml = wa.number_input("직접 입력 (ml)", 10, 3000, 130, step=10)
    wb.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
    if wb.button("+ 더하기", use_container_width=True):
        day["water_ml"] = min(day["water_ml"] + custom_ml, 3000)
        save_and_rerun()
    new_goal = wc.number_input("하루 물 목표 (ml, 최대 3,000)", 500, 3000, int(summary["water_goal_ml"]), step=100,
                               help="처음에는 체중 x 33ml로 자동 계산돼요. 직접 바꿀 수 있어요.")
    if new_goal != summary["water_goal_ml"]:
        log["settings"]["water_goal"] = new_goal
        save_and_rerun()
    w1, w2, w3 = st.columns(3)
    if w1.button("+ 1컵 (250ml)", use_container_width=True):
        day["water_ml"] = min(day["water_ml"] + 250, 3000)
        save_and_rerun()
    if w2.button("+ 1병 (500ml)", use_container_width=True):
        day["water_ml"] = min(day["water_ml"] + 500, 3000)
        save_and_rerun()
    if w3.button("초기화", use_container_width=True):
        day["water_ml"] = 0
        save_and_rerun()

# ---------------------------------------------------------
# [7-2] 주간 신체 사이즈 (주 1회, 부위별 둘레)
# ---------------------------------------------------------
with tab_size:
    st.caption("📏 팁: 일주일에 한 번, 같은 요일 아침 공복에 줄자를 바닥과 수평으로 두고 같은 위치를 재 주세요.")
    history = tools.get_measurements(log)
    last_values = history[-1][1] if history else {}

    guide_col, form_col = st.columns([1, 2])
    with guide_col:  # 측정 위치 안내 그림
        st.markdown(f'<div style="max-width:300px">{read_svg("body_guide.svg")}</div>', unsafe_allow_html=True)
        st.caption("점선 위치를 줄자로 재요.")
    with form_col, st.form("size_form"):
        measure_date = st.date_input("측정 날짜", value=selected_date)
        cols = st.columns(2)
        new_values = {}
        for i, (part, how) in enumerate(tools.BODY_PARTS.items()):
            new_values[part] = cols[i % 2].number_input(
                f"{part} (cm)", 0.0, 200.0, float(last_values.get(part, 0.0)), step=0.1, help=how)
        if st.form_submit_button("📐 사이즈 저장"):
            log["measurements"][str(measure_date)] = {k: v for k, v in new_values.items() if v > 0}
            save_and_rerun()

    # 신체 부위별 맞춤 운동 추천 카드 (덜 줄어든 부위를 '이번 주 집중'으로 표시)
    st.markdown("**🌿 신체 부위별 맞춤 운동 추천**")
    focus = tools.focus_line(log)
    card_cols = st.columns(2)
    for n, (line, info) in enumerate(tools.LINE_WORKOUTS.items()):
        with card_cols[n % 2].container(border=True):
            badge = "  :green-background[이번 주 집중]" if line == focus else ""
            st.markdown(f"### {info['icon']}\n**{line}**{badge}")
            st.markdown("\n".join(f"- {w}" for w in info["workouts"]))

    changes = tools.measurement_changes(log)
    if changes:
        st.markdown(f"**지난번 대비 변화** (총 {len(history)}회 측정, 줄어들면 초록색)")
        mcols = st.columns(len(changes))
        for col, r in zip(mcols, changes):
            col.metric(r["부위"], f"{r['최근(cm)']} cm",
                       f"{r['지난번 대비']:+} cm" if r["지난번 대비"] else None,  # 변화 없으면 표시 안 함
                       delta_color="inverse")  # 줄어드는 게 좋은 것이므로 색을 반대로
        st.dataframe(pd.DataFrame(changes), hide_index=True)

        size_df = pd.DataFrame({d: m for d, m in history}).T  # 행: 날짜, 열: 부위
        parts = st.multiselect("그래프로 볼 부위", list(size_df.columns),
                               default=[p for p in ["복부", "팔뚝", "허벅지"] if p in size_df.columns])
        if parts:
            st.line_chart(size_df[parts])
        if st.button("↩️ 마지막 사이즈 기록 지우기"):
            log["measurements"].pop(history[-1][0])
            save_and_rerun()
    else:
        st.info("첫 사이즈를 기록하면 다음 주부터 부위별 변화를 볼 수 있어요.")

    # 바디 사진 (눈바디): 주기를 고르고, 처음 사진과 최근 사진을 나란히 비교
    st.divider()
    st.markdown("**📷 바디 사진** (AI에게 보내지 않고, 비교용으로만 보여 줘요)")
    if IS_CLOUD:
        st.caption("🔒 웹 버전: 사진을 서버에 저장하지 않고 지금 열린 화면에만 잠시 보관해요. "
                   "새로고침하거나 창을 닫으면 바로 사라지고, 백업 파일에도 들어가지 않아요.")
    else:
        st.caption("🔒 내 컴퓨터의 data/photos 폴더에만 저장돼요. 아래 '사진 관리'에서 언제든 지울 수 있어요.")
    st.caption("🙈 얼굴은 찍지 말고 목 아래만 찍는 걸 권해요. 같은 장소, 같은 자세, 같은 옷차림이면 비교가 쉬워요.")
    freq_list = list(tools.PHOTO_FREQ_DAYS.keys())
    freq = st.radio("사진 기록 주기", freq_list, horizontal=True,
                    index=freq_list.index(log["settings"]["photo_freq"]))
    if freq != log["settings"]["photo_freq"]:
        log["settings"]["photo_freq"] = freq
        save_and_rerun()
    if freq != "안 함":
        left = tools.photo_days_left(freq, selected_date)
        st.caption("📷 오늘 찍을 차례예요!" if left <= 0 else f"다음 사진까지 {left}일 남았어요.")
        body_photo = st.file_uploader("바디 사진 올리기 (같은 장소, 같은 자세로 찍으면 비교가 쉬워요)",
                                      type=["jpg", "jpeg", "png"], key="body_photo")
        if body_photo and st.button("📷 사진 저장"):
            tools.save_body_photo(body_photo, selected_date)
            st.success("저장했어요!")
            st.rerun()
    photos = tools.list_body_photos()
    if len(photos) == 1:
        st.image(photos[0][1], caption=f"첫 사진 ({photos[0][0]}) - 다음 사진부터 나란히 비교할 수 있어요", width=300)
    elif photos:
        st.markdown("**처음 vs 최근**")
        pc1, pc2 = st.columns(2)
        pc1.image(photos[0][1], caption=f"처음 ({photos[0][0]})")
        pc2.image(photos[-1][1], caption=f"최근 ({photos[-1][0]})")
        if len(photos) > 2:
            with st.expander(f"전체 사진 보기 ({len(photos)}장)"):
                gcols = st.columns(4)
                for i, (d, path) in enumerate(photos):
                    gcols[i % 4].image(path, caption=d)
    if photos:
        with st.expander(f"🗑️ 사진 관리 ({len(photos)}장)"):
            for d, _ in photos:
                pm1, pm2 = st.columns([3, 1], vertical_alignment="center")
                pm1.write(f"📷 {d}")
                if pm2.button("삭제", key=f"del_photo_{d}"):
                    tools.delete_body_photo(d)
                    st.rerun()
            if len(photos) > 1 and st.button("모든 바디 사진 지우기"):
                for d, _ in photos:
                    tools.delete_body_photo(d)
                st.rerun()

# ---------------------------------------------------------
# [7-3] 단계별 목표와 보상
# ---------------------------------------------------------
with tab_goal:
    st.caption("큰 목표를 작은 단계로 나누고, 단계마다 나에게 줄 보상을 정해 보세요. "
               "예) 1단계 체중 -2kg → 새 운동화 / 2단계 허리 -3cm → 원피스 / 3단계 체지방 25% → 바디프로필 촬영")
    with st.form("goal_form", clear_on_submit=True):
        gc1, gc2, gc3 = st.columns([1, 1, 2])
        metric = gc1.selectbox("항목", tools.GOAL_METRICS)
        target = gc2.number_input("목표 값 (kg / % / cm)", 0.0, 200.0, 0.0, step=0.1)
        reward = gc3.text_input("달성하면 나에게 줄 보상 🎁", placeholder="예: 새 운동화 사기, 좋아하는 카페 가기")
        if st.form_submit_button("🏁 목표 추가"):
            start = tools.current_value(metric, log, profile)
            if start is None:
                st.error(f"'{metric}' 기록이 아직 없어요. 먼저 기록한 뒤 목표를 정해 주세요.")
            elif target <= 0 or not reward:
                st.error("목표 값과 보상을 모두 입력해 주세요.")
            else:
                log["goals"].append({"stage": len(log["goals"]) + 1, "metric": metric, "start": start,
                                     "target": target, "reward": reward, "achieved": None})
                save_and_rerun()

    for i, g in enumerate(log["goals"]):
        now = tools.current_value(g["metric"], log, profile)
        unit = tools.GOAL_UNITS.get(g["metric"], "cm")
        prog = tools.goal_progress(g, now)
        with st.container(border=True):
            done = f"✅ 달성 ({g['achieved']})" if g["achieved"] else f"진행률 {prog:.0%}"
            st.markdown(f"**{g['stage']}단계 · {g['metric']} {g['start']} → {g['target']}{unit}** · {done}  \n"
                        f"현재 {now}{unit} · 🎁 보상: {g['reward']}")
            st.progress(1.0 if g["achieved"] else prog)
            if st.button("삭제", key=f"del_goal_{i}"):
                log["goals"].pop(i)
                for n, rest in enumerate(log["goals"], start=1):
                    rest["stage"] = n  # 단계 번호 다시 매기기
                save_and_rerun()
    if not log["goals"]:
        st.info("아직 목표가 없어요. 첫 단계는 2~4주 안에 이룰 수 있는 작은 목표로 시작해 보세요!")

# ---------------------------------------------------------
# [7-4] 오늘의 일기: 기분, 컨디션, 달라진 점, 힘들었던 점
# ---------------------------------------------------------
with tab_diary:
    st.caption(f"📅 {day_key}의 일기예요. 짧게라도 남겨 두면 코치가 내 마음까지 참고해서 조언해요.")
    old = day.get("diary") or {}
    mood_list = list(tools.MOODS.keys())
    with st.form("diary_form"):
        mood = st.radio("오늘 기분은?", mood_list, horizontal=True,
                        index=mood_list.index(old["mood"]) if old.get("mood") in mood_list else 2)
        dc1, dc2 = st.columns(2)
        energy = dc1.slider("활력 (1 피곤함 ~ 5 가뿐함)", 1, 5, old.get("energy", 3))
        stress = dc2.slider("스트레스 (1 편안함 ~ 5 매우 높음)", 1, 5, old.get("stress", 2))
        good = st.text_area("달라진 점 / 뿌듯했던 점", old.get("good", ""),
                            placeholder="예: 바지가 조금 헐렁해졌다, 야식 참았다")
        hard = st.text_area("힘들었던 점", old.get("hard", ""),
                            placeholder="예: 회식에서 많이 먹었다, 생리 전이라 단 게 당겼다")
        note = st.text_area("자유 메모", old.get("note", ""), placeholder="오늘 느낀 점을 자유롭게 적어 보세요")
        if st.form_submit_button("📝 일기 저장"):
            day["diary"] = {"mood": mood, "energy": energy, "stress": stress, "good": good, "hard": hard, "note": note}
            save_and_rerun()

    # 이번 달 감정 캘린더 + 기분·활력·스트레스 변화
    st.markdown(f"**🗓️ {selected_date.month}월의 나를봄**")
    st.markdown(tools.mood_calendar_html(log, selected_date), unsafe_allow_html=True)
    mood_rows = [{"날짜": d[5:], "기분": tools.MOODS.get(rec["diary"]["mood"]), "활력": rec["diary"].get("energy"),
                  "스트레스": rec["diary"].get("stress")}
                 for d, rec in sorted(log["days"].items()) if rec.get("diary")]
    if len(mood_rows) >= 2:
        st.markdown("**기분과 활력 변화**")
        st.line_chart(pd.DataFrame(mood_rows).set_index("날짜"), color=["#5B9BF5", "#6CC27A", "#F08A4B"])

    past = [(d, rec["diary"]) for d, rec in sorted(log["days"].items(), reverse=True) if rec.get("diary")]
    if past:
        st.markdown("**지난 일기**")
        for d, e in past[:14]:  # 최근 2주
            with st.expander(f"{d}  {e['mood']} · 활력 {e['energy']}/5 · 스트레스 {e.get('stress', '-')}/5"):
                if e.get("good"):
                    st.markdown(f"🌱 **달라진 점:** {e['good']}")
                if e.get("hard"):
                    st.markdown(f"💧 **힘들었던 점:** {e['hard']}")
                if e.get("note"):
                    st.markdown(f"🗒️ {e['note']}")

# ---------------------------------------------------------
# [8] 변화 그래프 (날짜별 기록)
# ---------------------------------------------------------
with tab_chart:
    rows = []
    for d, rec in sorted(log["days"].items()):
        if rec["weight"] or rec["meals"] or rec["exercises"] or rec.get("diary") or rec.get("sleep"):
            s = tools.summarize_day(profile, rec)
            diary = rec.get("diary") or {}
            rows.append({"날짜": d, "체중(kg)": rec["weight"], "체지방률(%)": rec["body_fat"],
                         "골격근량(kg)": rec.get("muscle"), "체지방량(kg)": rec.get("fat_mass"),
                         "섭취(kcal)": s["intake"], "총 소모(kcal)": s["total_burn"],
                         "기분(1~5)": tools.MOODS.get(diary.get("mood")), "컨디션(1~5)": diary.get("energy"),
                         "수면(시간)": (rec.get("sleep") or {}).get("hours")})
    if rows:
        df = pd.DataFrame(rows).set_index("날짜")
        st.markdown("**체중·골격근량·체지방량 변화** (기록이 2일 이상 쌓이면 선으로 이어져요)")
        st.line_chart(df[["체중(kg)", "골격근량(kg)", "체지방량(kg)"]].dropna(how="all"))
        st.markdown("**섭취 vs 소모 칼로리**")
        st.bar_chart(df[["섭취(kcal)", "총 소모(kcal)"]], stack=False)
        if df["수면(시간)"].notna().any():
            st.markdown("**수면 시간** (권장 7~9시간)")
            st.bar_chart(df[["수면(시간)"]].dropna())
        if df["기분(1~5)"].notna().any():
            st.markdown("**기분·컨디션 변화** (일기에서)")
            st.line_chart(df[["기분(1~5)", "컨디션(1~5)"]].dropna(how="all"))
    else:
        st.info("기록이 쌓이면 여기에 그래프가 나타나요.")

# ---------------------------------------------------------
# [9] 코치와 대화 (14주차 예제의 채팅 부분)
# ---------------------------------------------------------
with tab_chat:
    # 🌿 오늘의 종합 조언: 호르몬 주기 + 수면 + 활동량 + 섭취 칼로리를 한 번에 보고 조언
    with st.container(border=True):
        st.markdown("**🌿 오늘의 종합 조언** (호르몬 주기 · 수면 · 활동량 · 섭취 칼로리)")
        h_rows, h_combo = tools.holistic_check(summary, day, cycle)
        hcols = st.columns(4)
        for col, (name, icon, value, desc) in zip(hcols, h_rows):
            col.markdown(f"{name}  \n#### {icon} {value}  \n:gray[{desc}]")
        for c in h_combo:
            st.info("🔗 " + c)
        check_text = tools.holistic_text(h_rows, h_combo)
        advice_key = f"holistic_{day_key}"
        if st.button("✨ 종합 조언 받기", type="primary"):
            with st.spinner("네 가지 기록을 함께 살펴보는 중..."):
                try:
                    st.session_state[advice_key] = agent.get_holistic_advice(today_text, check_text, style, use_mock)
                except Exception as e:
                    st.session_state[advice_key] = f"⚠️ 조언을 가져오지 못했어요: {e}"
        if st.session_state.get(advice_key):
            st.markdown(st.session_state[advice_key])
    st.markdown("**💬 코치와 대화**")

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"], avatar="🌿" if msg["role"] == "assistant" else None):
            st.markdown(msg["content"])

    # 추천 질문 버튼
    quick = None
    QUICK_QUESTIONS = {  # 버튼 이름: AI에게 보낼 질문
        "🏃 오늘 필요한 운동 추천해줘": "오늘 기록을 보고 스트레칭, 근력, 유산소 운동을 추천해줘.",
        "🍽️ 다음 끼니 뭐 먹을까?": "남은 칼로리와 단백질을 고려해서 다음 끼니 메뉴를 추천해줘.",
        "📝 오늘 하루 평가해줘": "오늘 식단, 운동, 수분, 수면을 종합해서 평가해줘.",
        "🥗 오늘 먹은 음식 영양 조언해줘": "오늘 먹은 음식의 영양 밸런스를 보고 과한 영양소와 부족한 영양소, 다음 끼니에 보충할 음식을 알려줘.",
        "📐 사이즈 변화 분석해줘": "주간 신체 사이즈 변화를 분석하고, 라인을 다듬을 부위별 운동을 추천해줘.",
        "💌 오늘 일기 읽고 한마디 해줘": "오늘 쓴 일기와 수면을 보고 공감과 응원, 내일을 위한 작은 조언을 해줘.",
    }
    qcols = st.columns(3)
    for n, (label, question) in enumerate(QUICK_QUESTIONS.items()):
        if qcols[n % 3].button(label, use_container_width=True):
            quick = question

    user_input = st.chat_input("예: 저녁에 치킨 먹고 싶은데 괜찮을까? / 하체 근력운동 알려줘") or quick
    if user_input:
        st.session_state.messages.append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.markdown(user_input)
        with st.chat_message("assistant", avatar="🌿"):
            with st.spinner("오늘 기록을 살펴보는 중..."):
                try:
                    ai_text, new_id = agent.get_ai_response(
                        user_text=user_input,
                        today_text=today_text,
                        previous_id=st.session_state.last_response_id,
                        style=style,
                        use_mock=use_mock,
                    )
                except Exception as e:
                    ai_text, new_id = f"⚠️ 답변을 가져오지 못했어요: {e}", st.session_state.last_response_id
            st.markdown(ai_text)
        st.session_state.messages.append({"role": "assistant", "content": ai_text})
        st.session_state.last_response_id = new_id
        st.rerun()

    # 대화를 마친 뒤: 오늘 리포트 + 전체 대화 다운로드 (Step 3. 저장 기능)
    if len(st.session_state.messages) > 1:
        st.divider()
        st.markdown("**📥 대화를 마쳤다면 오늘 리포트를 저장해 두세요** (오늘 기록 요약 + 코치와 나눈 대화 전체)")
        chat_md = "\n\n".join(
            f"### {'🙋 나' if m['role'] == 'user' else '🌿 나를봄'}\n{m['content']}" for m in st.session_state.messages
        )
        holistic_md = st.session_state.get(f"holistic_{day_key}")
        holistic_md = f"## 오늘의 종합 조언\n\n{holistic_md}\n\n" if holistic_md else ""
        report_md = f"# 나를봄 다이어트 리포트 ({day_key})\n\n```\n{today_text}\n```\n\n{holistic_md}## 코치와의 대화\n\n{chat_md}"
        d1, d2, _ = st.columns([1, 1, 2])
        # .txt: 더블클릭하면 메모장으로 바로 열려요 (utf-8-sig: 메모장에서 한글이 깨지지 않게)
        d1.download_button("📄 메모장(.txt)", data=report_md.encode("utf-8-sig"),
                           file_name=f"나를봄_리포트_{day_key}.txt", mime="text/plain", use_container_width=True)
        # .md: 수업 예제처럼 마크다운 형식 (VS Code 등에서 표·제목이 예쁘게 보여요)
        d2.download_button("📝 마크다운(.md)", data=report_md.encode("utf-8"),
                           file_name=f"나를봄_리포트_{day_key}.md", mime="text/markdown", use_container_width=True)

st.divider()
st.caption(DISCLAIMER)
