# 261215_bucheon_chatbot_ajg

Groq API 로 만든 자취 요리 추천 웹 챗봇 🍚 자취밥상

## 기능

- 냉장고에 남은 재료를 입력하면 원룸 주방(프라이팬·냄비·전자레인지)에서 만들 수 있는 메뉴 3개 추천
  (⏱ 조리 시간 · ⭐ 난이도 · 🍳 쓰는 도구 · 🛒 더 필요한 재료)
- 국물요리·밥반찬 같은 요리 종류, 인분, 시간, 맵기, 알레르기 조건을 대화 내내 지킴
  (매 질문마다 AI가 조건을 정리하고, 그 메모를 답변 AI에게 함께 전달)
- 번호를 고르면 레시피 안내 (📝 재료와 분량 · 👩‍🍳 만드는 법 · ⚠️ 안전 안내 · 💡 자취 꿀팁)
- 추천이 마음에 안 들면 이미 나온 것과 겹치지 않는 메뉴 3개를 다시 추천
- 답변 자동 검사: 메뉴 개수, 이미 추천한 메뉴 반복, 국물 조건을 코드로 확인하고 어기면 한 번 다시 받음
- 재료·조건 버튼으로 빠르게 입력, 추천 뒤 `1번 / 2번 / 3번 / 다른 메뉴` 버튼으로 바로 선택
- Groq 사용량 한도를 넘으면 Gemini로 자동 전환
- API 키는 `.env`로 분리해 깃허브에 올라가지 않음

## 파일 구성

| 파일 | 설명 |
|---|---|
| `app.py` | Flask 서버, 챗봇 프롬프트, Groq·Gemini 호출 |
| `templates/index.html` | 채팅 화면 |
| `requirements.txt` | 필요한 라이브러리 목록 |
| `.env.example` | `.env` 작성 예시 |
| `.gitignore` | `.env` 등 올리면 안 되는 파일 제외 |

## 설치

```bash
pip install -r requirements.txt
```

## API 키 설정

`.env.example`을 복사해 `.env`를 만들고 키를 넣습니다.

```
GROQ_API_KEY=발급받은_groq_키
GEMINI_API_KEY=발급받은_gemini_키
```

- Groq 키 발급: https://console.groq.com/keys
- Gemini 키 발급: https://aistudio.google.com/apikey

## 실행

```bash
python app.py
```

브라우저에서 http://127.0.0.1:5000 에 접속합니다.

## 동작 흐름도 (Flowchart)

```mermaid
flowchart TD
    A[질문 입력] --> B[AI가 조건 정리]
    B --> C[조건 메모와 함께 답변 요청]
    C --> D{자동 검사 통과?}
    D -- 아니오 --> E[이유를 알려주고 다시 받기]
    D -- 예 --> F[메뉴 3개 추천 / 레시피]
    E --> F
```

## 실행 화면

재료를 입력하면 메뉴 3개를 추천합니다.

![재료 입력 후 메뉴 추천 화면](image.png)

번호를 고르면 레시피를 알려줍니다.

![레시피 화면](image-1.png)

## 사용 모델

| 구분 | 서비스 | 모델 |
|---|---|---|
| 기본 | Groq | `openai/gpt-oss-120b` |
| 대체 (Groq 한도 초과·오류 시) | Google Gemini | `gemini-3.5-flash` |

두 모델 모두 무료입니다. AI 호출은 Groq를 먼저 쓰고, 한도를 넘거나 오류가 나면 Gemini로 넘어갑니다.
