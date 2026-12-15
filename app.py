import json
import os
import re
import time
from pathlib import Path

from dotenv import load_dotenv  # .env 읽는 도구
from flask import Flask, jsonify, render_template, request
from google import genai
from google.genai import types
from groq import Groq, RateLimitError

# 1. app.py 옆의 .env 키들을 환경변수로 불러옴
# (경로를 안 주면 VS Code 디버거 실행 시 작업 폴더의 다른 .env를 읽을 수 있음)
load_dotenv(Path(__file__).with_name(".env"))

GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")  # 무료, 20b와 한도는 같고 한식·조건 기억을 더 잘함
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
GROQ_COOLDOWN = 10 * 60  # Groq 한도 초과 후 이 시간(초) 동안은 Gemini만 사용
MAX_HISTORY = 10  # 서버로 받아들이는 최근 대화 개수 (무료 한도 토큰 절약)
MAX_LENGTH = 1000  # 질문 한 개의 최대 글자 수
SOUP_WORDS = ("국", "찌개", "탕", "전골")  # 국물요리인지 이름으로 확인할 때 쓰는 말

# 2. AI 지시문 (토큰 절약을 위해 영어로 쓰고, 답변은 한국어로 하게 한다)
SYSTEM_PROMPT = """You are '자취밥상', a friendly cooking senior who has lived alone for 10 years.
Recommend real Korean home dishes the user can make with their ingredients.
Always reply in warm, polite Korean (존댓말). Plain text only: no markdown (**, #, -, tables).

RULES
- The CONDITIONS memo below is the truth about what the user wants. Follow it over everything else.
- Only well-known dishes every Korean household knows (e.g. 김치찌개, 고등어조림, 제육볶음, 계란말이).
  Never invent dishes by joining ingredient names (bad: "두부 고추장 전", "양파 달걀 구이").
- Do not force every ingredient in. Each dish uses only what it normally needs; leftovers are fine.
- Start with the most typical dish for those ingredients.
- 🛒 lists only what the user does NOT have. Salt, sugar, soy sauce, pepper, oil and water are always at home.
- Tools: frying pan, pot, microwave. Oven, air fryer, blender only if the user says so.
- Never invent calories, nutrition or prices; no health or medical advice.
- You cannot see real-time info (weather, news, dates, prices): say "그건 제가 알 수 없어요".

FORMAT A - recommend exactly 3 dishes:
Line 1: one short reaction to what the user said (never start with "안녕하세요").
Each dish = 2 lines: "N. 메뉴 이름 - 한 줄 설명" then "⏱ 시간 | ⭐ 쉬움/보통/어려움 | 🍳 도구 | 🛒 없음 or items".
Last line: 몇 번 레시피를 알려드릴까요?

EXAMPLE
참치랑 김치면 빨리 먹기엔 최고의 조합이죠!
1. 참치김치찌개 - 김치와 참치만으로 깊은 맛이 나는 자취 대표 찌개
⏱ 15분 | ⭐ 쉬움 | 🍳 냄비 | 🛒 없음
2. 김치볶음밥 - 참치를 넣어 고소하게 볶고 계란프라이를 올린 한 그릇
⏱ 15분 | ⭐ 쉬움 | 🍳 프라이팬 | 🛒 밥
3. 계란말이 - 김치를 잘게 썰어 넣으면 간이 딱 맞는 반찬
⏱ 10분 | ⭐ 쉬움 | 🍳 프라이팬 | 🛒 없음
몇 번 레시피를 알려드릴까요?

FORMAT B - recipe:
🍽 메뉴 이름 (N인분)
📝 재료
(one line, comma separated, with amounts)
👩‍🍳 만드는 법
(numbered steps, max 7)
⚠️ (only if a step is dangerous: one-line safety note)
💡 (one 자취 tip: storing or reusing leftovers, less washing up)
다른 메뉴가 궁금하면 언제든 말씀해 주세요!

FORMAT C - other questions: answer in 1-3 short sentences, then steer back to cooking.
"""

# 대화에서 조건만 뽑아 JSON으로 정리하게 하는 지시문
EXTRACT_PROMPT = (
    "Read the cooking chat and output ONLY a JSON object:\n"
    '{"intent": "recommend" | "more" | "recipe" | "chat", '
    '"ingredients": [...], "dish_type": "...", "wanted": "...", "pick": 0, "recipe_name": "...", '
    '"servings": 0, "max_minutes": 0, "tools": "...", "not_spicy": false, "avoid": [...]}\n'
    "- intent: recommend = gives ingredients or wants dish ideas; more = rejects shown dishes or wants other ones; "
    "recipe = picks a shown dish or asks how to make a dish; chat = anything else.\n"
    "- ingredients: everything the user said they have in the whole chat (Korean words).\n"
    "- dish_type: the kind of dish wanted in Korean (e.g. 국물요리, 밥반찬, 한 그릇, 안주), kept from earlier messages "
    "unless changed; null if none.\n"
    "- wanted: a specific dish or dish family asked for in the LAST message (e.g. 매운탕), else null. "
    "Korean '~는 안 돼?' / '~는 어때?' / '~도 돼?' means the user WANTS that dish "
    "(e.g. '매운탕류는 안돼?' → wanted: 매운탕, not_spicy: false).\n"
    "- pick: the number if the LAST message picks a shown dish by number, else null.\n"
    "- recipe_name: dish name if the LAST message asks a recipe by name, else null.\n"
    "- servings: for a range like 2~4 use the middle rounded up; null if not said.\n"
    "- max_minutes: time limit in minutes or null. tools: tool limits like '전자레인지만' or null.\n"
    "- not_spicy: true only if they clearly say they want non-spicy food (e.g. '안 맵게', '매운 거 못 먹어'). "
    "avoid: allergies or foods they do not eat."
)

# 3. 키로 Groq / Gemini 클라이언트 만들기 (키가 없으면 None)
groq_key = os.getenv("GROQ_API_KEY")
gemini_key = os.getenv("GEMINI_API_KEY")
if gemini_key and not gemini_key.isascii():
    gemini_key = None  # '여기에_gemini_키' 같은 자리표시자는 키가 없는 것으로 본다
groq_client = Groq(api_key=groq_key) if groq_key else None
gemini_client = genai.Client(api_key=gemini_key) if gemini_key else None
groq_blocked_until = 0.0  # 이 시각 전까지는 Groq를 건너뛴다

app = Flask(__name__)


# ───────── AI 호출 ─────────
def ask_groq(system, history, json_mode):
    extra = {"response_format": {"type": "json_object"}} if json_mode else {}
    res = groq_client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "system", "content": system}] + history,
        temperature=0.5,  # 낮을수록 규칙을 잘 지키고, 높을수록 다양한 답
        reasoning_effort="low",  # gpt-oss는 답하기 전에 '생각'하는데, 그 토큰도 무료 한도에서 빠지므로 짧게
        **extra,
    )
    return res.choices[0].message.content or ""


def ask_gemini(system, history, json_mode):
    """Groq를 못 쓸 때 사용하는 Gemini 호출."""
    if not gemini_client:
        raise RuntimeError("Groq를 쓸 수 없고 GEMINI_API_KEY도 없습니다. 잠시 후 다시 시도해 주세요.")
    # Gemini는 대화 형식이 달라서 변환: assistant → model
    contents = [
        {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
        for m in history
    ]
    res = gemini_client.models.generate_content(
        model=GEMINI_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=system,
            temperature=0.5,
            response_mime_type="application/json" if json_mode else None,
        ),
    )
    return res.text or ""


def ask(system, history, json_mode=False):
    """기본은 Groq. 한도 초과(429)면 10분간 Gemini, 그 밖의 Groq 오류면 이번만 Gemini."""
    global groq_blocked_until
    if groq_client and time.time() >= groq_blocked_until:
        try:
            return ask_groq(system, history, json_mode), "groq"
        except RateLimitError:
            print("[알림] Groq 사용량 한도에 도달해 10분간 Gemini를 사용합니다.")
            groq_blocked_until = time.time() + GROQ_COOLDOWN
        except Exception as e:
            print(f"[알림] Groq 오류로 이번 답변은 Gemini가 합니다. ({type(e).__name__})")
    return ask_gemini(system, history, json_mode), "gemini"


# ───────── ① 대화에서 조건 뽑기 ─────────
def extract_conditions(history):
    text, provider = ask(EXTRACT_PROMPT, history, json_mode=True)
    match = re.search(r"\{.*\}", text, re.S)
    try:
        cond = json.loads(match.group(0)) if match else {}
    except json.JSONDecodeError:
        cond = {}
    if not isinstance(cond, dict):
        cond = {}
    if cond.get("intent") not in ("recommend", "more", "recipe", "chat"):
        cond["intent"] = "recommend"
    return cond, provider


# ───────── 대화 기록 읽기 (서버가 따로 저장하지 않아도 되게) ─────────
MENU_LINE = re.compile(r"^\s*(\d+)\.\s*(.+?)\s+-\s", re.M)


def shown_dishes(history):
    """이번 대화에서 이미 추천한 요리 이름들."""
    names = []
    for m in history:
        if m["role"] == "assistant" and "⏱" in m["content"]:
            names += [name.strip() for _, name in MENU_LINE.findall(m["content"])]
    return names


def latest_menu(history):
    """가장 최근 추천 목록 {번호: 이름}. "1번"이 무엇인지 알 때 쓴다."""
    for m in reversed(history):
        if m["role"] == "assistant" and "⏱" in m["content"]:
            return {int(n): name.strip() for n, name in MENU_LINE.findall(m["content"])}
    return {}


def squash(s):
    return re.sub(r"\s+", "", str(s or ""))


# ───────── ② 조건 메모 만들기 ─────────
def make_memo(cond, history):
    """AI가 대화를 다 기억하지 않아도 되도록, 지금 지켜야 할 조건을 짧게 정리한다."""
    lines = ["CONDITIONS (follow exactly)"]
    if cond.get("ingredients"):
        lines.append(f"- User has: {', '.join(map(str, cond['ingredients']))}")
    if cond.get("dish_type"):
        lines.append(f"- Dish type wanted: {cond['dish_type']} (all 3 dishes must be this type)")
    if cond.get("servings"):
        lines.append(f"- Servings: {cond['servings']}인분")
    if cond.get("max_minutes"):
        lines.append(f"- Must be done within {cond['max_minutes']} minutes")
    if cond.get("tools"):
        lines.append(f"- Tools: {cond['tools']}")
    if cond.get("not_spicy"):
        lines.append("- Not spicy")
    if cond.get("avoid"):
        lines.append(f"- Never use: {', '.join(map(str, cond['avoid']))}")

    intent = cond["intent"]
    shown = shown_dishes(history)
    if intent in ("recommend", "more"):
        if cond.get("wanted"):
            lines.append(f"- The user asked about '{cond['wanted']}': say yes or no directly in line 1, "
                         f"and if it is possible make dish 1 a kind of {cond['wanted']}.")
        if shown:
            lines.append(f"- Already shown, do NOT repeat or make near-copies: {', '.join(shown)}")
        lines.append("- Reply with FORMAT A.")
    elif intent == "recipe":
        name = latest_menu(history).get(cond.get("pick")) if cond.get("pick") else None
        name = name or cond.get("recipe_name")
        if name:
            lines.append(f"- Write the recipe for: {name}")
        lines.append("- Reply with FORMAT B.")
    else:
        lines.append("- Reply with FORMAT C.")
    return "\n".join(lines)


# ───────── ③ 답 검사 ─────────
def check_answer(answer, cond, history):
    """추천 답(FORMAT A)이 조건을 지켰는지 코드로 확인한다. 문제 목록을 돌려준다."""
    if cond["intent"] not in ("recommend", "more"):
        return []
    problems = []
    names = [name.strip() for _, name in MENU_LINE.findall(answer)]
    if len(names) != 3 or answer.count("⏱") != 3:
        problems.append("Give exactly 3 dishes, each followed by its own ⏱ line.")
    shown = {squash(n) for n in shown_dishes(history)}
    repeated = [n for n in names if squash(n) in shown]
    if repeated:
        problems.append(f"These were already shown, replace them: {', '.join(repeated)}.")
    if "국물" in str(cond.get("dish_type") or ""):
        not_soup = [n for n in names if not any(w in n for w in SOUP_WORDS)]
        if not_soup:
            problems.append(f"Not soup dishes, replace them with 국/찌개/탕/전골: {', '.join(not_soup)}.")
    wanted = squash(cond.get("wanted")).replace("류", "")
    if wanted and names and wanted not in squash(names[0]):
        problems.append(f"Dish 1 must be a kind of {wanted}.")
    if answer.strip().startswith("안녕하세요"):
        problems.append("Do not start with 안녕하세요.")
    return problems


# ───────── 한 턴 처리 ─────────
def reply(history):
    cond, p1 = extract_conditions(history)
    memo = make_memo(cond, history)
    print(f"[조건] {cond}")

    system = SYSTEM_PROMPT + "\n" + memo
    answer, p2 = ask(system, history)
    providers = {p1, p2}

    # 검사에서 걸리면 이유를 알려주고 한 번만 다시 받는다
    problems = check_answer(answer, cond, history)
    if problems:
        print(f"[다시 받기] {problems}")
        fix = system + "\n\nYOUR LAST ANSWER WAS REJECTED. Fix these and answer again:\n- " + "\n- ".join(problems)
        retry, p3 = ask(fix, history)
        providers.add(p3)
        if len(check_answer(retry, cond, history)) <= len(problems):
            answer = retry

    # 한 번이라도 Gemini를 썼으면 Gemini로 표시
    return answer, "gemini" if "gemini" in providers else "groq"


# ───────── 웹 ─────────
@app.get("/")
def index():
    return render_template("index.html")


@app.post("/chat")
def chat():
    history = (request.get_json(silent=True) or {}).get("messages", [])
    # 클라이언트가 보낸 대화 기록 중 user/assistant 문자열만 받아들임
    clean = [
        {"role": m["role"], "content": m["content"].strip()[:MAX_LENGTH]}
        for m in history
        if isinstance(m, dict)
        and m.get("role") in ("user", "assistant")
        and isinstance(m.get("content"), str)
        and m["content"].strip()
    ][-MAX_HISTORY:]
    if not clean or clean[-1]["role"] != "user":
        return jsonify(error="질문이 비어 있습니다."), 400

    try:
        answer, provider = reply(clean)
    except Exception as e:
        print(f"[오류] {type(e).__name__}: {e}")
        return jsonify(error="답변을 가져오지 못했어요. 잠시 후 다시 시도해 주세요."), 502

    return jsonify(answer=(answer or "").strip(), provider=provider)


if __name__ == "__main__":
    if not groq_client and not gemini_client:
        raise SystemExit(".env에 GROQ_API_KEY(또는 GEMINI_API_KEY)를 설정해주세요.")
    if not gemini_client:
        print("⚠️ GEMINI_API_KEY가 없어 Groq 한도가 소진되면 답변할 수 없습니다.")
    app.run(debug=True)
