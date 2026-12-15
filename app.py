from groq import Groq, RateLimitError
from google import genai
from google.genai import types
import os
from dotenv import load_dotenv

# .env의 키를 환경 변수로 불러오기
load_dotenv()

# Groq 클라이언트 생성 (기본)
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# Gemini 클라이언트 생성 (Groq 토큰이 떨어지면 대신 사용)
gemini = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
GEMINI_MODEL = "gemini-3.5-flash"

# 대화 기록 쌓기 + AI 성격|규칙 지정
messages =[{"role": "system", "content": "너는 아주 친절한 AI 전문가야 대답은 짧게 답하고 항상 한국말로 답해줘."}]

# 지금 쓰는 AI ("groq" → 토큰이 떨어지면 "gemini")
provider = "groq"


def ask_groq():
    res = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=messages,
        temperature=0.7 # 높을수록 다양한 답
    )
    return res.choices[0].message.content


def ask_gemini():
    # Gemini는 대화 형식이 달라서 변환: system → system_instruction, assistant → model
    system = messages[0]["content"]
    contents = [
        {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
        for m in messages[1:]
    ]
    res = gemini.models.generate_content(
        model=GEMINI_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(system_instruction=system, temperature=0.7),
    )
    return res.text


# 대화 진행
while True:
    q = input("나 : ")
    if q == "exit":
        break

    # 내 질문 기록에 추가
    messages.append({"role": "user", "content" : q})

    if provider == "groq":
        try:
            answer = ask_groq()
        except RateLimitError:
            # Groq 토큰/요청 한도 초과 → 이후로는 Gemini 사용 (대화 기록은 그대로 이어짐)
            print("[알림] Groq 사용량 한도에 도달해 Gemini로 전환합니다.")
            provider = "gemini"

    if provider == "gemini":
        answer = ask_gemini()

    print(f"AI 답변 : {answer}")
    messages.append({"role" : "assistant", "content" : answer})
