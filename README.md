# 엘영어학원 발음 듣기

교재의 QR을 폰 카메라로 찍으면 그 회차 단어의 원어민 발음을 들을 수 있는 페이지예요.

## 주소

- 지금 주소: https://b8718515-crypto.github.io/voca/
- 교재 PDF의 QR이 `https://b8718515-crypto.github.io/voca/ms/<회차>/`를 가리켜요.
- 나중에 학원 이름 주소(GitHub 조직)로 옮기더라도, **이 저장소는 지우지 말고 회차마다 새 주소로 넘겨 주는 '이사 안내' 페이지를 남겨 두세요.** 그래야 이미 인쇄한 QR도 계속 쓸 수 있어요.

## 주소 규칙

- 교재 목록: `/voca/`
- 엘보카 중등심화 회차 목록: `/voca/ms/`
- 회차 듣기 페이지: `/voca/ms/<회차>/` (교재 각 쪽의 QR이 이 주소를 가리켜요)

**인쇄한 QR이 이 주소를 쓰고 있으니 저장소 이름(`voca`)과 폴더 이름(`ms`, `1`~`12`)은 바꾸지 마세요.**

## 폴더 구성

| 경로 | 내용 |
|---|---|
| `ms/<회차>/index.html` | 듣기 페이지 (전체 듣기, 단어 하나 듣기, 빠르기) |
| `ms/<회차>/all.mp3` | 회차 전체 발음 (단어마다 2번씩, 따라 말할 틈 포함) |
| `ms/<회차>/w/NN.mp3` | 단어 하나 발음 |
| `ms/<회차>/cues.json` | 전체 MP3에서 단어마다 시작·끝 시각 |
| `assets/` | 화면 모양(`app.css`), 동작(`app.js`), 학원 로고 |
| `data/words_ms.csv` | 교재 PDF에서 뽑은 단어 (회차, 번호, 뜻, 영어, 발음) |
| `tools/` | 다시 만들 때 쓰는 스크립트 |

## 다시 만들기

1. `tools/extract_words.py <교재.pdf> data/words_ms.csv`: PDF 표에서 단어 뽑기
2. `tools/gen_audio.py data/words_ms.csv ms af_heart 1.0`: MP3 만들기 (Kokoro TTS, Apache-2.0, Python 3.10~3.12)
3. `tools/verify_audio.py data/words_ms.csv . 검사결과.csv`: 받아쓰기로 발음 검사하기
4. `tools/build_site.py data/words_ms.csv . assets/logo.png`: 페이지 만들기
5. `tools/make_pdf.py <교재.pdf> <로고> <글꼴> <라이브러리 폴더> https://<주소>/voca/ms/ <결과.pdf> <미리보기 폴더>`: QR과 로고를 넣은 PDF 만들기

품사에 따라 발음이 바뀌는 단어(separate, ally, conflict, estimate, content, deliberate, resume)는 교재에 적힌 두 발음을 차례로 읽도록 `gen_audio.py`에서 발음을 직접 정해 두었어요.
