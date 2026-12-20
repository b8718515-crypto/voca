# 엘영어학원 발음 듣기

교재의 QR을 폰 카메라로 찍으면 그 회차의 원어민 발음을 들을 수 있는 페이지예요.

- 첫 페이지: https://b8718515-crypto.github.io/voca/

## 주소

| 교재 | 주소 | 분량 |
|---|---|---|
| 엘보카 초등필수 | `/voca/ep/<회차>/` | 12회차 × 50 |
| 엘보카 초등심화 | `/voca/es/<회차>/` | 12회차 × 50 |
| 엘보카 중등필수 | `/voca/mp/<회차>/` | 12회차 × 50 |
| 엘보카 중등심화 | `/voca/ms/<회차>/` | 12회차 × 50 |
| 엘보카 콜로케이션 | `/voca/cp/<회차>/` | 12회차 × 30 |

**인쇄한 QR이 이 주소를 쓰고 있어요. 저장소 이름(`voca`)과 폴더 이름(`ep`, `es`, `mp`, `ms`, `cp`, `1`~`12`)은 바꾸거나 지우지 마세요.**
나중에 학원 이름 주소로 옮기더라도 이 저장소는 남겨 두고, 회차마다 새 주소로 넘겨 주는 '이사 안내' 페이지를 두세요. 그래야 이미 인쇄한 QR도 계속 쓸 수 있어요.

## 폴더 구성

| 경로 | 내용 |
|---|---|
| `<교재>/<회차>/index.html` | 듣기 페이지 (전체 듣기, 하나씩 듣기, 빠르기) |
| `<교재>/<회차>/all.mp3` | 회차 전체 발음 (2번씩, 따라 말할 틈 포함. 긴 문장은 틈도 길어요) |
| `<교재>/<회차>/w/NN.mp3` | 하나씩 듣기용 발음 |
| `<교재>/<회차>/cues.json` | 전체 MP3에서 하나하나의 시작·끝 시각 |
| `assets/` | 화면 모양(`app.css`), 동작(`app.js`), 학원 로고 |
| `data/words_<교재>.csv` | 교재 PDF에서 뽑은 단어 (회차, 번호, 뜻, 영어, 발음) |
| `tools/plan_<교재>.json` | 단어마다 어떤 발음으로 읽힐지 정한 계획 |
| `tools/report_<교재>.json` | 받아쓰기 검사 결과 |

## 다시 만들기

1. `tools/extract_words.py <교재.pdf> data/words_<교재>.csv`: PDF 표에서 단어 뽑기
2. `tools/voca_pipeline.py plan <config.json>`: 발음 계획 만들기 (품사마다 발음이 다른 단어를 교재 뜻과 한글 발음으로 고름)
3. `tools/voca_pipeline.py run <config.json>`: MP3 만들기와 받아쓰기 검사 (중간에 꺼져도 이어서 함)
4. `tools/build_site.py . assets/logo.png`: 듣기 페이지 만들기
5. `tools/make_pdf.py <교재.pdf> <로고> <글꼴> <라이브러리 폴더> https://<주소>/voca/<교재>/ <결과.pdf> <미리보기 폴더> 4 4`: 로고와 QR을 넣은 PDF 만들기

목소리는 [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M)(Apache-2.0), 검사는 [faster-whisper](https://github.com/SYSTRAN/faster-whisper)를 써요.
이 목소리는 낱말 하나만 읽히면 끝소리를 흐려서(strange가 strain처럼 들림), 긴 문장 속에서 읽히고 그 낱말만 오려 내요.
