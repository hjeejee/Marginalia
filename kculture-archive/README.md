# 네이버 블로그 → 영문 아카이브 사이트 자동화

네이버 블로그 study 카테고리에 글을 쓰면, 하루 한 번 자동으로 영문 요약 페이지가 만들어져 GitHub Pages 사이트에 올라갑니다. 페이지마다 네이버 원문 링크가 붙습니다.

```
네이버 블로그에 글 작성 (평소처럼)
   ↓  매일 오전 6시 17분(한국시간) 자동 실행
RSS에서 study 카테고리 새 글 확인
   ↓
Claude API로 영문 요약·핵심 정리·용어집 작성 (정책과 관련 없는 글은 건너뜀)
   ↓
GitHub Pages 사이트에 게시 + sitemap.xml 갱신
```

---

## 처음 한 번만 하는 설정 (약 20~30분)

### 1. 네이버 블로그 설정 확인
- 브라우저에서 `https://rss.blog.naver.com/howtofindreallove.xml` 을 열어 study 글이 보이는지 확인하세요.
- 안 보이면 글의 **'외부 보내기 허용'** 설정이 켜져 있는지 확인하세요.
- 카테고리 이름이 `study`나 `stdy`가 아니라면 `config.json`의 `category_keywords`를 실제 이름으로 고쳐 주세요.

### 2. GitHub 저장소 만들기
1. github.com 에 로그인 → 오른쪽 위 **+ → New repository**
2. 이름: `kculture-archive` (다른 이름도 됩니다), **Public** 선택 → Create
3. 저장소 화면에서 **Add file → Upload files** → 이 폴더 안의 파일을 **전부** 끌어다 놓고 Commit
   - `.github` 폴더처럼 점(.)으로 시작하는 폴더도 꼭 올려야 합니다. 화면에서 안 보이면 숨김 파일 보기를 켜세요.

### 3. config.json 고치기
GitHub에서 `config.json`을 열고 연필 아이콘으로 수정:
- `site_url`: `https://내깃허브아이디.github.io/kculture-archive`
- `author_name`: 사이트에 표시할 이름
- `site_title`, `site_tagline`: 원하는 사이트 제목과 소개 (영문)

### 4. Anthropic API 키 등록
1. console.anthropic.com 에서 API 키를 발급받습니다. 요금은 쓴 만큼 나갑니다.
2. GitHub 저장소 → **Settings → Secrets and variables → Actions → New repository secret**
3. Name: `ANTHROPIC_API_KEY`, Secret: 발급받은 키 → Add secret

### 5. GitHub Pages 켜기
저장소 → **Settings → Pages → Build and deployment → Source** 를 **GitHub Actions** 로 선택

### 6. 첫 실행
저장소 → **Actions** 탭 → 왼쪽 **Sync Naver blog and publish site** → **Run workflow**
- 초록색 체크가 뜨면 `site_url` 주소로 들어가서 확인하세요.
- 빨간 X가 뜨면 눌러서 오류 메시지를 확인하고, 그 내용을 Claude에게 붙여 넣으면 됩니다.

### 7. 구글에 알리기 (선택이지만 추천)
search.google.com/search-console 에 사이트 주소를 등록하고 `사이트주소/sitemap.xml`을 제출하세요.

---

## 평소 사용법

**새 글:** 네이버 study 카테고리에 쓰기만 하면 됩니다. 다음 날 아침에 사이트에 올라가 있습니다. 바로 올리고 싶으면 Actions 탭에서 Run workflow를 누르세요.

**예전 글 넣기 (RSS에 안 잡히는 오래된 글):**
`inbox` 폴더에 `.txt` 파일을 하나 올리면 됩니다. GitHub에서 inbox 폴더 → Add file → Create new file.

```
https://blog.naver.com/howtofindreallove/글번호
2024-05-10
글 제목
본문을 여기부터 그대로 붙여 넣기...
```
(둘째 줄 날짜는 빼도 됩니다.) 저장하면 자동으로 실행되고, 처리된 파일은 `inbox/done`으로 옮겨집니다.

**영문 페이지 수정:** `content/posts/글번호.json` 을 GitHub에서 직접 고치면 사이트에 다시 반영됩니다.

**페이지 삭제:** 해당 `content/posts/글번호.json` 파일을 지우면 됩니다. 한 번 처리한 글은 `content/state.json`에 기록되어 다시 만들어지지 않습니다.

---

## 알아 둘 점
- 네이버 RSS에 본문이 일부만 들어 있다면 영문 요약도 그 부분만 보고 만들어집니다. 요약이 너무 짧으면 그 글은 inbox 방식으로 본문 전체를 넣어 주세요.
- 한 번에 처리하는 새 글은 최대 5개입니다 (`max_new_posts_per_run`).
- AI가 쓴 요약이므로 가끔 확인해 주세요. 원문에 없는 내용을 넣지 않도록 지시했지만, 그렇게 된다는 보장은 없습니다.
- 정책·문화와 관련 없는 study 글은 건너뜁니다. 모든 study 글을 올리고 싶으면 `skip_off_topic`을 `false`로 바꾸세요.
