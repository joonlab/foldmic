# foldmic

폰(Galaxy Z Fold8) 마이크를 맥의 **시스템 기본 입력**으로 바꿔 주는 CLI + 에이전트 + 안드로이드 앱.

> **English** — foldmic turns an Android phone's microphone into the macOS system default input, via scrcpy → ffmpeg → BlackHole 2ch.
> A tiny HTTP agent on each Mac lets a phone app switch it on and off over Tailscale, even when the phone is hundreds of km away.
> When the bridge dies, the Mac falls back to the input it was using before, so it never silently stays on a dead mic.

동작 확인: Galaxy Z Fold8 (Android 17) · macOS 26

![foldmic 구성 — 폴드 펼침·커버 화면과 맥](docs/images/hero.png)
화면은 설명용 목업입니다.

## 왜 만들었나

저는 10년 가까이 아이폰을 쓰다가 Galaxy Z Fold8 로 옮겼습니다. 맥과 아이폰 사이에서 당연하던 연동이 안드로이드에서는 비어 있어서, 필요한 것을 하나씩 직접 만들고 있습니다. foldmic 은 그중 하나입니다.

출발은 질문 하나였습니다. "Tailscale 로만 이어져 있으면, 다른 나라에 있는 폰 마이크를 맥 마이크로 쓸 수 있나?" 실제로 폰은 일본, 맥은 한국에 둔 상태에서 시험했고, 된다는 걸 확인한 뒤 매일 쓸 수 있게 앱까지 붙였습니다. 평소에는 각 맥의 원래 마이크를 쓰고, 필요할 때 폰에서 스위치를 켜면 그 맥의 모든 앱(Zoom·받아쓰기·음성 입력 등)이 폰 마이크로 듣습니다.

## 실제로 이렇게 씁니다

![커버 화면의 스위치를 켜자 맥 사운드 설정의 입력이 BlackHole 2ch 로 바뀐 모습](docs/images/scenes/01-switch.jpg)
접은 폰 커버 화면에서 **폴드8 마이크로 듣기**를 켜면 → 3~5초 뒤 맥의 기본 입력이 BlackHole 2ch 로 바뀌고 입력 레벨이 움직입니다.

![펼친 폰에 노트북·홈맥 카드가 나란히 있고 맥에서는 화상 회의 앱이 폰 마이크로 듣는 모습](docs/images/scenes/02-meeting.jpg)
화상 회의 중 → 회의 앱이 폰 마이크로 듣고, 펼친 화면에서는 노트북과 홈맥을 나란히 보며 켜고 끕니다.

![다크 테마의 커버 화면이 듣는 중이고 맥 메모 앱에서 받아쓰기가 진행되는 모습](docs/images/scenes/03-dictation.jpg)
받아쓰기를 켜 두고 폰에 대고 말하면 → 맥이 폰 마이크로 들은 말을 메모에 적습니다.

책상 사진은 AI로 만든 배경이고, 화면은 설명용 목업을 합성했습니다.

## 스크린샷

![상태별 화면 — 쉬는 중·켜는 중·듣는 중·실패](docs/images/states.png)
화면은 설명용 목업입니다.

![맥 CLI 와 에이전트](docs/images/cli.png)
화면은 설명용 목업입니다.

![구조 — 폰은 스위치, 소리는 adb, 입력은 BlackHole](docs/images/architecture.png)
화면은 설명용 목업입니다.

## 기능

- **`foldmic on`** — 폰 마이크를 scrcpy(Opus 64kbps)로 받아 ffmpeg 로 BlackHole 2ch 에 흘리고, 맥의 기본 입력을 BlackHole 로 바꿉니다. 소리가 실제로 흐르는지(ffmpeg `out_time_us`) 확인한 뒤에야 성공을 알립니다.
- **`foldmic off`** — 바꾸기 직전에 쓰던 입력으로 돌아가고 브리지를 끕니다.
- **자동 재연결** — 브리지는 프로세스가 살아 있는지가 아니라 ffmpeg 진행 시간이 늘어나는지를 봅니다. 8초 동안 늘지 않으면 scrcpy·ffmpeg 를 다시 띄우고, 5번 연속 실패하면 포기합니다.
- **무음 감시** — foldmicd 를 거쳐 켠 브리지는 30초마다 BlackHole 입력이 디지털 무음(−91 dB)인지 재고, 무음이면 다시 연결합니다. 진행 시간은 늘어나는데 소리는 비어 있는 경우를 잡기 위해서입니다.
- **자동 복귀** — 재연결을 포기하거나 `off` 하면 기본 입력을 원래대로 되돌립니다. 소리가 안 들어오는 입력 장치가 기본값으로 남지 않습니다.
- **다시 켜기(watchdog, 기본 꺼짐)** — foldmicd 는 마지막 요청(on/off)을 `~/.local/state/foldmic/want` 에 남깁니다. on 은 켜기에 성공했을 때만 남기므로, 실패한 on 이 나중에 마이크를 켜는 일은 없습니다. `FOLDMICD_WATCH_SEC` 를 주면 마지막 요청이 on 인데 브리지가 죽어 있을 때 그 간격마다 다시 켜고, 실패가 이어지면 간격을 10배까지 늘립니다. 켜는 법과 기본이 꺼져 있는 이유는 [설정](#다시-켜기watchdog-켜기)에 있습니다.
- **`foldmic status [--json]`** — 기본 입력·브리지 상태.
- **foldmicd** — 파이썬 표준 라이브러리만 쓰는 HTTP 에이전트. `GET /status` · `POST /on` · `POST /off`, 감사 로그 `~/.local/state/foldmic/audit.log`. 선택적으로 Bearer 토큰 인증. `foldmic status` 가 10초 안에 안 끝나도 브리지 상태와 오류를 담아 응답하므로, 맥이 바쁠 때 앱이 연결 실패로 잘못 표시하지 않습니다.
- **터미널 명령도 에이전트로** — 터미널이나 ssh 에서 친 `foldmic on/off` 는 foldmicd 가 떠 있으면 그쪽으로 넘어갑니다. 그래야 브리지가 마이크 권한이 있는 pm2 프로세스 아래에서 뜨고 무음 감시가 동작합니다. foldmicd 에 연결 자체가 안 되면 직접 실행합니다(무음 감시 없이). 연결은 됐는데 60초 안에 제대로 응답하지 않으면 브리지를 겹쳐 띄우지 않도록 직접 실행하지 않고 오류로 끝냅니다. 직접 실행한 `foldmic off` 도 `want` 파일에 off 를 남기므로, 나중에 foldmicd 가 다시 떠도 꺼 둔 마이크를 켜지 않습니다.
- **안드로이드 앱 폴드 마이크** — 맥마다 카드 하나, 화면이 보일 때만 5초마다 상태 확인, 켜는 중 경과 초 표시, 실패 원인을 사람 말로 보여 주고 **다시 시도**·**무선 디버깅**·**Tailscale** 바로가기를 붙입니다. 펼침(600dp 이상)에서는 카드를 나란히, 커버 화면에서는 세로로 쌓습니다. 라이트·다크·자동 테마.
- **두 맥 동시 사용** — 노트북과 다른 맥을 동시에 켜도 둘 다 들립니다(실측).

## 구조

```mermaid
flowchart LR
  subgraph Phone["폴드8"]
    App["폴드 마이크 앱"]
    ADBD["무선 디버깅 adb :5555"]
  end
  subgraph Mac["맥 (한 대당 하나씩)"]
    Serve["tailscale serve https :8798"] --> Agent["foldmicd 127.0.0.1:7798"]
    Agent --> CLI["foldmic on/off/status"]
    CLI --> Scrcpy["scrcpy --audio-source=mic"]
    Scrcpy -->|"FIFO (mka, Opus)"| FF["ffmpeg"]
    FF --> BH["BlackHole 2ch"]
    CLI -->|SwitchAudioSource| Default["시스템 기본 입력"]
    BH --> Default
    Default --> Apps["Zoom · 받아쓰기 · 음성 입력"]
  end
  App -->|"Tailscale HTTPS"| Serve
  Scrcpy -->|"adb over Tailscale"| ADBD
```

| 경로 | 내용 |
|---|---|
| `bin/foldmic` | `on` · `off` · `status [--json]` (bash 3.2 호환) |
| `agent/foldmicd.py` | HTTP 에이전트. `agent/ecosystem.config.js` 로 pm2 에 올린다 |
| `android/` | 앱 `kr.joonlab.foldmic` (Compose, 네트워크는 표준 `HttpURLConnection`). `./dev.sh run` = 빌드·설치·실행 |
| `config.example` | CLI 설정 예시 → `~/.config/foldmic/config` |
| `tests/` | foldmicd·CLI 넘김 테스트. 가짜 foldmic 과 임시 HOME 으로 돌아서 실제 마이크·폰을 건드리지 않습니다 |
| `android/local.properties.example` | 앱 빌드 설정 예시(맥 주소·토큰) |

## 준비물

- 맥: Homebrew, `scrcpy` `switchaudio-osx` `ffmpeg` `android-platform-tools`, BlackHole 2ch, pm2(Node), Tailscale
- 폰: Android 11 이상, 개발자 옵션의 무선 디버깅, Tailscale
- 앱 빌드: JDK 21, Android SDK (compileSdk 36)

## 설치 (맥 한 대)

```bash
git clone https://github.com/joonlab/foldmic.git ~/foldmic   # 위치는 어디든

brew install scrcpy switchaudio-osx ffmpeg && brew install --cask android-platform-tools
brew install --cask blackhole-2ch && sudo killall coreaudiod     # 재부팅 없이 장치 인식

mkdir -p ~/.local/bin ~/.config/foldmic
ln -sf ~/foldmic/bin/foldmic ~/.local/bin/foldmic               # ~/.local/bin 이 PATH 에 없다면 셸 설정에 추가
cp ~/foldmic/config.example ~/.config/foldmic/config            # FOLDMIC_PHONE 을 채운다

# 폰과 처음 연결: 폰에서 무선 디버깅을 켠 뒤
adb connect <phone-tailscale-ip>:5555                           # 폰에 USB 디버깅 허용 → 허용
foldmic on && foldmic status && foldmic off                     # 여기까지 되면 CLI 는 끝

# 폰 앱에서 쓰려면 에이전트
# export FOLDMICD_TOKEN=$(openssl rand -hex 16)                 # 선택: 토큰 인증
# export FOLDMICD_WATCH_SEC=60                                  # 선택: 브리지가 끝나면 다시 켜기(기본 끔, 설정 절 참고)
pm2 start ~/foldmic/agent/ecosystem.config.js && pm2 save
tailscale serve --bg --https=8798 http://127.0.0.1:7798   # 앱 번들 CLI: /Applications/Tailscale.app/Contents/MacOS/Tailscale
```

맥이 두 대면 두 대 모두 같은 과정을 거칩니다.

## 설정

**CLI** (`~/.config/foldmic/config`, 같은 이름의 환경변수가 우선)

| 키 | 뜻 |
|---|---|
| `FOLDMIC_PHONE` | 폰의 adb 주소 `<IP>:5555` (필수) |
| `FOLDMIC_FALLBACK` | 끌 때 돌아갈 입력. 비우면 BlackHole 이 아닌 첫 입력 장치 |
| `FOLDMIC_VDEV` | 가상 입력 장치 이름(기본 `BlackHole 2ch`) |
| `FOLDMIC_CONFIG` | 설정 파일 경로(기본 `~/.config/foldmic/config`, 환경변수로만) |
| `FOLDMICD_TOKEN` | foldmicd 에 토큰을 걸었다면 같은 값. 터미널의 on/off 를 foldmicd 로 넘길 때 씁니다 |
| `FOLDMICD_PORT` | foldmicd 포트(기본 7798). 넘길 곳을 찾을 때 씁니다 |

**에이전트** (환경변수): `FOLDMICD_PORT`(기본 7798) · `FOLDMICD_TOKEN`(비우면 인증 없음) · `FOLDMIC_BIN`(기본 `../bin/foldmic`) · `FOLDMICD_WATCH_SEC`(다시 켜기 확인 간격 초. 비우거나 0 이면 끔, 기본 끔)

### 다시 켜기(watchdog) 켜기

브리지는 폰과의 연결이 5번 연속 실패하면 스스로 끝나고 기본 입력을 원래 마이크로 되돌립니다. watchdog 을 켜 두면 foldmicd 가 마지막 요청이 on 인지 주기적으로 보고, on 인데 브리지가 없으면 다시 켭니다. 폰이 잠깐 멀어졌다 돌아와도 손대지 않고 폰 마이크로 이어 쓰고 싶을 때 켭니다.

```bash
FOLDMICD_WATCH_SEC=60 pm2 restart foldmicd --update-env && pm2 save   # 처음이면 pm2 start ~/foldmic/agent/ecosystem.config.js
```

끄려면 `FOLDMICD_WATCH_SEC=0` 으로 같은 명령을 다시 칩니다. watchdog 이 다시 켠 기록은 `~/.local/state/foldmic/audit.log` 에 `auto-on` 으로 남습니다.

기본이 꺼져 있는 이유는 다음과 같습니다.

- 켜 두면 사람이 버튼을 누르지 않았는데도 폰 마이크가 다시 열립니다. 폰을 들고 다른 방에 갔다가 돌아왔을 때, 본인이 모르는 사이에 맥이 다시 폰 주변 소리를 듣게 됩니다.
- 마지막 요청이 on 인 채로 남는 경우가 생각보다 많습니다. 폰을 끄거나 배터리가 다 되어 앱에서 off 를 못 누른 경우가 그렇습니다.
- 폰이 꺼져 있는 동안에도 일정 간격으로 adb 연결과 scrcpy 시작을 다시 시도합니다.

그래서 처음 설치한 사람은 마이크가 켜지는 때를 직접 정하게 하고, 자동으로 다시 켜는 쪽은 필요한 사람이 고르게 했습니다. 끄고 싶을 때는 앱이나 터미널에서 `foldmic off` 하면 want 가 off 로 바뀌어 watchdog 도 다시 켜지 않습니다.

**앱** — `android/local.properties.example` 을 `android/local.properties` 로 복사해 채운 뒤 빌드합니다. `-Pfoldmic.macs=...` 나 환경변수 `FOLDMIC_MACS` 로도 줄 수 있습니다.

```properties
foldmic.macs=노트북|https://<laptop-magicdns-name>:8798|laptop;홈맥|https://<home-mac-magicdns-name>:8798|home
foldmic.token=
foldmic.phoneName=폴드8
```

세 번째 칸은 카드 아이콘입니다. `laptop`(노트북) · `home`(집) · `work`(건물) 중 하나이고, 비우면 `laptop` 입니다. 주소는 각 맥의 Tailscale MagicDNS 이름(`tailscale status` 에 보이는 이름)입니다. 목록을 비워 두고 빌드하면 앱이 "설정된 맥이 없어요" 안내를 띄웁니다.

```bash
cd android && ./dev.sh run      # ANDROID_SERIAL 또는 FOLDMIC_PHONE 으로 기기 지정
```

## 보안 모델

foldmic 이 하는 일은 이 맥의 시스템 기본 입력을 폰 마이크로 바꾸고 되돌리는 것 하나입니다. 이 권한을 누가 어떤 경로로 쓰는지를 정리합니다.

### 네트워크 경로: tailscale serve HTTPS

- foldmicd 는 `127.0.0.1:7798` 에만 바인딩합니다. 같은 와이파이의 다른 기기나 인터넷에서는 이 포트로 직접 연결할 수 없습니다.
- 바깥으로는 `tailscale serve --https=8798` 로만 내보냅니다. 폰 앱은 `https://<맥의 MagicDNS 이름>:8798` 로 접속하고, TLS 인증서는 Tailscale 이 그 이름으로 발급합니다. 앱의 요청은 HTTPS 와 Tailscale(WireGuard) 두 겹으로 암호화됩니다.
- 그래서 이 주소에 닿을 수 있는 것은 같은 tailnet 에 들어온 기기뿐입니다. `tailscale funnel` 로 인터넷에 여는 설정은 쓰지 않습니다.
- 소리 자체는 이 HTTP 경로로 오가지 않습니다. 폰 마이크 소리는 adb(무선 디버깅 5555)로 scrcpy 가 받아 오고, 이 연결도 Tailscale 주소로 맺는 것을 전제로 합니다.

### 인증: 기본은 tailnet, 필요하면 Bearer 토큰

- 기본값은 인증이 없습니다. 같은 tailnet 의 기기는 누구든 이 맥의 입력 장치를 바꿀 수 있습니다. tailnet 을 혼자 쓴다면 이것으로 충분하다고 보고 이렇게 정했습니다.
- tailnet 을 다른 사람과 같이 쓰거나 노드를 공유한다면 `FOLDMICD_TOKEN` 을 거세요. 그러면 `/status` 를 포함한 모든 요청에 `Authorization: Bearer <토큰>` 이 필요하고, 없거나 틀리면 401 을 돌려주며 foldmic 명령을 실행하지 않습니다. 토큰 비교는 상수 시간 비교(`hmac.compare_digest`)로 합니다.
- 같은 값을 앱 빌드 설정 `foldmic.token` 과, 터미널에서 on/off 를 쓸 맥이라면 `~/.config/foldmic/config` 의 `FOLDMICD_TOKEN` 에 넣습니다. 설정 파일은 `chmod 600` 으로 본인만 읽게 하세요. CLI 는 토큰을 curl 명령줄 인자가 아니라 표준입력 설정으로 넘겨서 `ps` 출력에 남기지 않습니다.
- 토큰은 앱 APK 안에 들어갑니다. APK 를 다른 사람에게 주면 토큰도 같이 넘어가므로, 그럴 때는 토큰을 바꾸세요.
- 더 좁히려면 Tailscale ACL 로 8798 포트를 내 폰에서만 열어 두는 방법도 있습니다.

### 마이크 전환 권한

- **누가 켜고 끌 수 있나** — 위의 인증을 통과한 요청과, 이 맥에 로그인한 사용자(터미널의 `foldmic on/off`)입니다. 맥에서 하는 일은 `foldmic on/off/status` 세 가지뿐이고, 요청 경로는 `/status` `/on` `/off` 외에는 404 입니다. 요청 본문은 읽지 않아서 임의 명령이나 장치 이름을 넘길 수 없습니다.
- **기록** — on/off 와 watchdog 의 다시 켜기는 시각·결과와 함께 `~/.local/state/foldmic/audit.log` 에 남습니다.
- **macOS 마이크 권한(TCC)** — 브리지 자체는 입력을 읽지 않으므로 마이크 권한 없이도 소리를 BlackHole 로 보낼 수 있습니다. 무음 감시는 BlackHole 입력을 읽어야 해서 마이크 권한이 있는 프로세스 아래에서만 뜻이 있습니다. ssh 로 띄운 프로세스는 권한이 없어 늘 −91 dB 로 읽히므로, 무음 감시는 foldmicd(pm2) 를 거쳐 켠 브리지에서만 켭니다.
- **폰 쪽 권한** — adb 무선 디버깅을 켜 두는 것이 전제입니다. adb 에 닿는 기기는 폰에 대해 많은 것을 할 수 있습니다. 공용 와이파이에서 5555 포트가 열려 있지 않은지 확인하고, 가능하면 Tailscale 경로로만 연결하세요. 쓰지 않을 때는 무선 디버깅을 꺼 두는 편이 안전합니다.
- **켜 둔 동안의 마이크** — 켜 두는 동안 폰 마이크는 계속 열려 있습니다. 앱 첫 화면에 "폰 마이크가 열려 있어요. 다 쓰면 꺼 주세요" 가 뜨는 이유입니다. watchdog 은 기본으로 꺼져 있고, 켜 두었더라도 마지막 요청이 on 일 때만 다시 켭니다. 앱이나 터미널에서 off 하면(foldmicd 가 꺼져 있을 때 직접 실행한 off 포함) 다시 켜지 않습니다. 이 저장소는 소리를 녹음하거나 어딘가로 보내지 않지만, 맥에서 음성 인식 앱을 켜 두었다면 그 앱은 폰 주변 소리를 그대로 듣습니다.

### 보안 문제 제보

보안 문제는 GitHub 저장소의 Security 탭 → Report a vulnerability(비공개 제보)로 알려 주세요.

## 알려진 한계

- 폰이 재부팅되면 adb 5555 가 닫힙니다. USB 로 한 번 연결해 `adb tcpip 5555` 를 다시 해야 합니다.
- 폰 화면이 꺼진 채 오래 있으면 adb 연결이 안 되는 경우가 있습니다. 앱은 "폰 화면을 한 번 켠 뒤 다시 시도하세요" 로 안내합니다.
- 전환에 3~5초 걸립니다(실측 켜기 3.1초). 즉시 전환은 아닙니다.
- 폰 앱의 맥 목록은 빌드할 때 정해집니다. 맥을 추가하려면 설정을 바꿔 다시 빌드해야 합니다.
- 소리 품질은 Opus 64kbps 수준입니다. 회의·받아쓰기에는 충분했지만 녹음용 마이크를 대신하지는 않습니다.
- 맥 쪽은 Homebrew 경로(`/opt/homebrew/bin`)를 가정합니다. 인텔 맥은 확인하지 않았습니다.
- 폰 스위치를 직접 누르는 시험은 사람이 했습니다. 자동 테스트는 foldmicd 와 CLI 의 에이전트 넘김만 다룹니다(`python3 -m unittest discover -s tests -v`). 실제 소리 경로(scrcpy·ffmpeg·BlackHole)는 자동 테스트가 없습니다.
- ssh 로 띄운 프로세스는 마이크 권한(TCC)이 없어 BlackHole 에서도 디지털 무음만 읽습니다. 녹음·인식 앱은 맥에서 권한 있는 앱 안에서 돌리세요(브리지 자체는 입력을 읽지 않으니 무관합니다).

## 만든 과정

Claude Code 와 함께 며칠에 걸쳐 만들었습니다. 첫날 한 시간 남짓에 실험 → CLI → 에이전트 → 앱까지 갔고, 다음 날 앱 화면을 Compose 로 다시 썼습니다. 기록해 둘 만한 삽질은 이렇습니다.

1. **먼저 켜고 나중에 안내하면 사고가 난다.** 처음에는 폰 마이크 소리를 맥에서 바로 음성 인식에 넣는 실험을 했는데, 인식 엔진을 "지금 말하세요" 안내보다 먼저 켜는 바람에 폰 주변의 대화가 인식돼 자동으로 입력된 일이 있었습니다. 곧바로 멈추고 기록을 정리했습니다. 그 뒤로 원칙을 셋으로 정했습니다 — 자동 제출은 끈다, 말할 때만 듣는다, 켤 때는 켠다고 알린다. foldmic 이 인식은 하지 않고 입력 장치만 바꾸는 도구가 된 것도, 앱이 켜져 있는 동안 경고를 계속 띄우는 것도 이 일 때문입니다.
2. **소리는 에러 없이 조용히 실패한다.** ssh 로 띄운 프로세스는 맥의 마이크 권한(TCC)이 없어서 BlackHole 에서도 디지털 무음(−91dB)만 읽었습니다. 에러 메시지는 없었습니다. 그래서 판정을 음량으로 했습니다. 브리지가 없을 때 −70dB, 폰 마이크로 전환한 뒤 평균 −37~−41dB.
3. **지난 실행의 흔적이 성공으로 보인다.** "켜기 0.4초 성공"이라는 수상하게 빠른 결과가 나왔는데, 지난 실행의 ffmpeg 진행 파일이 남아 있어서 브리지가 뜨기도 전에 소리가 흐른다고 오판한 것이었습니다. 띄우기 전에 진행 파일을 지우도록 고친 뒤 켜기는 3.1초로 정상이 됐습니다.
4. **작은 차이들.** scrcpy 로그는 tty 가 아니면 늦게 나와서 준비 판정에 못 씁니다(그래서 ffmpeg `-progress` 를 봅니다). 맥 기본 bash 3.2 에는 `wait -n` 이 없어서 폴링으로 바꿨습니다.

실측 환경은 폰 일본 · 맥 한국, Tailscale 직결 지연 102ms 였습니다.

## 홍보 영상

<!-- VIDEO:START -->
### 홍보 영상

[![홍보 영상 미리보기 — 누르면 전체 영상(가로 16:9, 71초)이 재생됩니다](docs/images/video-preview.webp)](https://pub-81d14e6ebfb841109968e9c0ee057d1b.r2.dev/android-mac-lab/videos/foldmic/foldmic_16x9.mp4)

▶ [가로 16:9 · 71초](https://pub-81d14e6ebfb841109968e9c0ee057d1b.r2.dev/android-mac-lab/videos/foldmic/foldmic_16x9.mp4) · ▶ [세로 9:16 · 64초](https://pub-81d14e6ebfb841109968e9c0ee057d1b.r2.dev/android-mac-lab/videos/foldmic/foldmic_9x16.mp4) — 영상 속 화면은 설명용 목업이고, 책상 사진은 AI로 만든 배경입니다.
<!-- VIDEO:END -->

## 관련 프로젝트

폴드8 ↔ 맥 연동 실험 모음: https://github.com/joonlab/android-mac-lab

## 라이선스

MIT — [LICENSE](LICENSE). 번들한 Pretendard 글꼴(SIL OFL 1.1)과 Lucide 아이콘 path(ISC)는 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 를 보세요.
