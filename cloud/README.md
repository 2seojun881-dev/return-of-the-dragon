# 용의 귀환 · 계정 서버 (Cloudflare Worker + D1)

캐릭터를 브라우저가 아니라 이 서버에 저장합니다. 어느 폰에서든 같은 캐릭터 이름과 비밀번호로 접속합니다.

- 주소: `https://api.faceforking.com` (Cloudflare 무료 요금제)
- 비밀번호는 PBKDF2-SHA256 + 계정별 salt 로만 저장, 10번 연속 틀리면 10분 잠금
- 한 캐릭터는 한 기기에서만 접속 (다른 폰에서 접속하면 먼저 접속한 기기는 끊김)
- 서버에 연결할 수 없으면 게임은 예전처럼 브라우저에 저장합니다

## 자리 비움 사냥 (`hunt.js`, Durable Object)
AI를 켠 채 게임을 끄면 캐릭터가 서버에서 계속 사냥합니다 (최대 24시간, 게임과 같은 전투 공식).
- 사냥 중인 캐릭터가 있을 때만 2초마다 깨어나고, 없으면 잠듭니다
- 게임 브로커(`broker.emqx.io:8883`, TCP+TLS)에 위치·공격을 보내 다른 플레이어에게 「이름·AI」로 보입니다
- 게임이 만든 비밀값이 있어야 결과를 받거나 사냥을 바꿀 수 있습니다
- `/idle/start` `/idle/stop` `/idle/peek` `/idle/health`

## 배포 (자동)
`return-of-the-dragon` 저장소의 `cloud/` 가 바뀌면 GitHub Actions(`.github/workflows/cloud.yml`)가 배포합니다.
저장소 Settings → Secrets and variables → Actions 에 두 값이 있어야 합니다.
- `CLOUDFLARE_API_TOKEN`: Cloudflare → My Profile → API Tokens → 「Edit Cloudflare Workers」 템플릿 + 권한 추가 `Account · D1 · Edit`, `Zone · DNS · Edit` (Zone: faceforking.com)
- `CLOUDFLARE_ACCOUNT_ID`: Cloudflare 대시보드 오른쪽의 Account ID

## 직접 시험
```
npm i -g wrangler@4
wrangler d1 migrations apply rotd --local   # database_id 자리에 아무 UUID
wrangler dev --local
```

## 울산 드라이브 (`/ul/*`, `ulsan.js`, `profanity.js`)
- 캐릭터(이름·성별·나이·비밀번호)는 `ul_accounts`, 접속 토큰은 `ul_sessions` (용의 귀환 계정과 따로)
- `GET /ul/ws?tok=` WebSocket 하나로 접속한 사람끼리 위치와 채팅을 주고받습니다 (Durable Object `UlsanRoom`)
- 욕설·비속어는 서버에서 걸러서 보내지 않습니다 (띄어쓰기·숫자·특수문자를 끼워도 걸림). 캐릭터 이름에도 같은 검사
- 채팅은 10초에 5개까지, 한 번에 120자까지
- 📍 위치 보내기: 서버가 마지막으로 받은 "지금 내 위치"만 붙임 (다른 좌표를 적어 보낼 수 없음). 받은 사람은 눌러서 그곳으로 이동
- 채팅방: 만들기(제목·최대 인원 2~100, 한 사람 3개까지), 목록·검색, 들어가기·나가기, 방마다 최근 100개 대화 보관
- 알림: 방에 새 글·새 사람이 오면 게임을 보고 있지 않은 사람에게 웹 푸시 (VAPID 키는 서버가 처음에 만들어 Durable Object 안에만 보관)
- 운영자 `울산`: 처음 만들 때만 일회용 운영자 코드가 필요(해시만 `UL_ADMIN_CLAIM`에 둠), 만든 휴대폰의 기기 키로만 로그인됨.
  접속자 수를 보고, 모임방을 입장 알림 없이·인원/비밀번호와 상관없이 볼 수 있고, 위치가 다른 사람에게 보이지 않음
- 마약·불법거래·사기 낱말(`watch.js`)이 보이면 운영자에게 게임 안 알림과 휴대폰 푸시를 앞 대화 10개와 함께 바로 보냄 (최근 300건 보관)
- 위치는 2.5km 안의 사람에게만 보내서 동시 접속자가 많아도 버팀
