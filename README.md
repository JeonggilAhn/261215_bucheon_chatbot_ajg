# 261215_bucheon_chatbot_ajg

Groq API 로 만든 터미널 챗봇

## 기능

- 터미널에서 AI와 한국어로 대화 (짧고 친절하게 답변)
- 이전 대화를 기억하며 이어서 답변
- Groq 사용량 한도(토큰)를 다 쓰면 **Gemini로 자동 전환** (대화 기록은 그대로 유지)
- `exit` 입력 시 종료
- API 키는 `.env`로 분리해 깃허브에 올라가지 않음

## 파일 구성

| 파일 | 설명 |
|---|---|
| `app.py` | 챗봇 코드 |
| `requirements.txt` | 필요한 라이브러리 목록 |
| `.gitignore` | `.env` 등 올리면 안 되는 파일 제외 |
| `README.md` | 프로젝트 설명 |

## 설치

```bash
# (선택) conda 환경 사용 시
conda activate py311

# 라이브러리 설치
pip install -r requirements.txt
```

## API 키 설정

프로젝트 폴더에 `.env` 파일을 만들고 API 키를 넣습니다.

```
GROQ_API_KEY=여기에_Groq_키_입력
GEMINI_API_KEY=여기에_Gemini_키_입력
```

- Groq 키 발급: https://console.groq.com/keys
- Gemini 키 발급: https://aistudio.google.com/apikey

> `.env`는 `.gitignore`에 등록되어 있어 깃허브에 올라가지 않습니다. 키를 코드에 직접 쓰지 마세요.

## 실행

```bash
python app.py
```

## 동작 흐름도 (Flowchart)

```mermaid
flowchart TD
    A[시작: .env에서 API 키 불러오기] --> B[사용자 입력]
    B --> C{exit 인가?}
    C -- 예 --> Z[종료]
    C -- 아니오 --> D[대화 기록에 질문 추가]
    D --> E{현재 AI가 Groq?}
    E -- 예 --> F[Groq에 질문]
    F --> G{사용량 한도 초과?}
    G -- 아니오 --> I[답변 출력]
    G -- 예 --> H[알림 출력 후 Gemini로 전환]
    H --> J[Gemini에 질문]
    E -- 아니오 --> J
    J --> I
    I --> K[대화 기록에 답변 추가]
    K --> B
```

## 실행 화면

평소 (Groq)

```
나 : 안녕? 내 이름은 길이야
AI 답변 : 안녕하세요, 길이님! 무엇을 도와드릴까요?
나 : 내 이름이 뭐라고?
AI 답변 : 길이예요.
나 : exit
```

Groq 한도 초과 시 (Gemini로 전환, 앞의 대화 기억 유지)

```
나 : 안녕? 내 이름은 길이야
AI 답변 : 안녕하세요, 길이님! 반갑습니다.
나 : 내 이름이 뭐라고?
[알림] Groq 사용량 한도에 도달해 Gemini로 전환합니다.
AI 답변 : 길이님이요! 잘 기억하고 있어요. 😊
나 : 고마워
AI 답변 : 별말씀을요! 언제든 도움이 필요하시면 말씀해 주세요. 😊
```

## 사용 모델

| 구분 | 서비스 | 모델 |
|---|---|---|
| 기본 | Groq | `openai/gpt-oss-20b` |
| 대체 (Groq 한도 초과 시) | Google Gemini | `gemini-3.5-flash` |
