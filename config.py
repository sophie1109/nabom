# config.py  -  환경 설정 (수업 14주차 예제 config.py를 그대로 활용)
import os
import dotenv
from openai import OpenAI

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(BASE_DIR, ".env")

# 키를 읽는 순서 (키를 코드에 직접 적지 마세요!)
#   1) 내 컴퓨터: 이 폴더의 .env 파일
#   2) Streamlit Community Cloud: 사이트의 Secrets 칸 (클라우드에는 .env를 올리지 않으니까요)
# override=True: 컴퓨터에 예전에 설정해 둔 같은 이름의 값이 있어도 .env 값을 우선 사용
SYSTEM_KEY = os.environ.get("OPENAI_API_KEY")
dotenv.load_dotenv(ENV_PATH, override=True)


def read_secret(name):
    """Streamlit Secrets에서 값을 읽습니다. (내 컴퓨터처럼 Secrets가 없으면 None)"""
    try:
        import streamlit as st
        return st.secrets.get(name)
    except Exception:
        return None


SECRET_KEY = None if os.path.exists(ENV_PATH) else read_secret("OPENAI_API_KEY")
IS_CLOUD = bool(SECRET_KEY)  # Secrets로 키를 받았으면 클라우드에서 실행 중
OPENAI_API_KEY = (SECRET_KEY or os.environ.get("OPENAI_API_KEY") or "").strip().strip('"').strip("'")

# 클라우드 앱 비밀번호 (선택): Secrets에 APP_PASSWORD를 적어 두면 비밀번호를 아는 사람만 쓸 수 있어요.
APP_PASSWORD = read_secret("APP_PASSWORD")

# 키에 한글·전각 문자·예시 문구가 섞여 있으면 진짜 키가 아니므로 없는 것으로 처리합니다.
KEY_PROBLEM = None
if not os.path.exists(ENV_PATH) and SYSTEM_KEY and not IS_CLOUD:
    KEY_PROBLEM = (f"이 폴더에 .env 파일이 없어서 컴퓨터에 따로 설정된 키를 쓰고 있어요. ({BASE_DIR}) "
                   "파일 이름이 '.env.txt'나 '.env.example'로 되어 있지 않은지 확인해 주세요.")
if OPENAI_API_KEY and (not OPENAI_API_KEY.isascii() or not OPENAI_API_KEY.startswith("sk-")):
    KEY_PROBLEM = ("OPENAI_API_KEY 값이 올바르지 않아요. 앞부분이 "
                   f"{OPENAI_API_KEY[:3]!r} 로 읽혀요. 'sk-'로 시작하는 키를 한/영 키가 '영문'인 상태에서 "
                   "붙여넣기 해 주세요.")
    OPENAI_API_KEY = None

# 수업에서 사용한 모델 이름
MODEL_NAME = "gpt-5.5"

# API 키가 있을 때만 클라이언트를 만듭니다.
# 키가 없으면 None 이 되고, 앱은 자동으로 Mock(시뮬레이션) 모드로 동작합니다.
openai_client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

# 기록을 저장할 파일 위치 (내 컴퓨터에 JSON 파일로 저장)
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_FILE = os.path.join(DATA_DIR, "diet_log.json")
