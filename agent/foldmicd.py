#!/usr/bin/env python3
"""foldmicd — 폰 앱이 이 맥의 마이크를 폴드8 로 전환/복귀하게 해 주는 작은 에이전트.

127.0.0.1:7798 에만 바인딩하고 `tailscale serve --https=8798` 로만 내보낸다.
  GET  /status  → {"host","input","bridge","fold","want"}
  POST /on      → foldmic on  (폴드8 마이크로 전환)
  POST /off     → foldmic off (원래 마이크로 복귀)

마지막 요청은 상태 폴더의 want 파일에 남긴다(on 은 켜기에 성공했을 때만). FOLDMICD_WATCH_SEC 를 주면 마지막 요청이 on 인데 브리지가
죽어 있을 때 다시 켠다(아래 watchdog). 기본은 꺼져 있다 — 사람이 모르는 사이에 마이크가 다시 열리지 않게.

위협 모델: 기본은 «내 Tailscale 망 안의 기기는 믿는다» 이다. tailnet 을 다른 사람과 같이 쓰거나
노드를 공유한다면 FOLDMICD_TOKEN 을 설정하라 — 그러면 모든 요청에 `Authorization: Bearer <토큰>` 이 필요하다.
환경변수:
  FOLDMICD_PORT   바인딩 포트(기본 7798)
  FOLDMICD_TOKEN  비우면 인증 없음
  FOLDMIC_BIN     foldmic CLI 경로(기본: 이 파일 기준 ../bin/foldmic)
  FOLDMICD_WATCH_SEC  watchdog 간격 초. 비우거나 0 이면 watchdog 을 끈다(기본). 예: 60
                      (실패가 이어지면 간격을 10배까지 늘린다)
"""
import hmac, json, os, socket, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDMIC = os.environ.get("FOLDMIC_BIN") or os.path.normpath(os.path.join(HERE, "..", "bin", "foldmic"))
PORT = int(os.environ.get("FOLDMICD_PORT", "7798"))
TOKEN = os.environ.get("FOLDMICD_TOKEN", "")


def watch_interval(v):
    """FOLDMICD_WATCH_SEC 값을 초로 바꾼다. 없음·빈 값·0·음수·숫자 아님은 0(watchdog 끔)."""
    try:
        return max(0, int((v or "").strip() or "0"))
    except ValueError:
        print(f"foldmicd: FOLDMICD_WATCH_SEC={v!r} 은 숫자가 아니어서 watchdog 을 끕니다", file=sys.stderr)
        return 0


WATCH_SEC = watch_interval(os.environ.get("FOLDMICD_WATCH_SEC"))
ST = os.path.expanduser("~/.local/state/foldmic")
AUDIT = os.path.join(ST, "audit.log")
WANT = os.path.join(ST, "want")       # 사용자가 마지막으로 요청한 상태(on/off)
PIDF = os.path.join(ST, "bridge.pid")
LOCK = threading.Lock()  # on/off 가 겹치면 기본 입력 복귀 대상이 꼬인다


def run(*args, timeout=40):
    # FOLDMIC_VIA_AGENT=1: 브리지가 이 에이전트 맥락(마이크 권한 있음)에서 떴다는 표시. CLI 가 무음 감시를 켠다
    env = {**os.environ, "FOLDMIC_VIA_AGENT": "1"}
    try:
        p = subprocess.run([FOLDMIC, *args], capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return 124, f"foldmic {' '.join(args)} 가 {timeout}초 안에 끝나지 않았습니다(맥 부하 확인)"
    return p.returncode, (p.stdout + p.stderr).strip()


def bridge_alive():
    # 프로세스를 띄우지 않고 판정한다. 맥 부하가 높으면 foldmic status 자체가 10초를 넘기기도 한다
    try:
        with open(PIDF) as f:
            os.kill(int(f.read().strip()), 0)
        return True
    except Exception:
        return False


def get_want():
    try:
        with open(WANT) as f:
            return f.read().strip()
    except Exception:
        return ""


def set_want(v):
    os.makedirs(ST, exist_ok=True)
    with open(WANT, "w") as f:
        f.write(v)


def audit(act, rc, dt, msg):
    os.makedirs(ST, exist_ok=True)
    with open(AUDIT, "a") as f:
        f.write(f"{time.strftime('%F %T')}\t{act}\trc={rc}\t{dt:.1f}s\t{msg.splitlines()[-1] if msg else ''}\n")


def status():
    rc, out = run("status", "--json", timeout=10)
    try:
        d = json.loads(out.splitlines()[-1])
    except Exception:
        # 응답 없이 끊으면 폰 앱이 «맥에 닿지 않음»으로 보인다. 아는 것만이라도 돌려준다
        b = "on" if bridge_alive() else "off"
        d = {"host": socket.gethostname().split(".")[0], "bridge": b, "fold": None, "error": out or f"rc={rc}"}
    d["want"] = get_want() or None
    return d


def watchdog_once():
    """want=on 인데 브리지가 죽어 있으면 한 번 다시 켠다. 켜려고 시도했으면 rc, 아니면 None."""
    if get_want() != "on" or bridge_alive():
        return None
    with LOCK:
        if get_want() != "on" or bridge_alive():
            return None
        t0 = time.time()
        rc, msg = run("on", timeout=120)
    audit("auto-on", rc, time.time() - t0, msg)
    return rc


def watchdog():
    """브리지가 재연결을 포기하고 끝나면 기본 입력이 원래 마이크로 돌아간다. 사용자가 켜 둔 상태였다면
    아무도 다시 켜지 않아 녹음이 엉뚱한 마이크로 이어진다. 그래서 want=on 이면 다시 켠다.
    실패가 이어지면 간격을 WATCH_SEC 에서 10배까지 늘린다."""
    wait = WATCH_SEC
    while True:
        time.sleep(wait)
        rc = watchdog_once()
        wait = WATCH_SEC if rc in (None, 0) else min(wait * 2, WATCH_SEC * 10)


class H(BaseHTTPRequestHandler):
    def reply(self, code, body):
        b = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def authorized(self):
        if not TOKEN:
            return True
        got = self.headers.get("Authorization", "")
        return hmac.compare_digest(got.encode(), f"Bearer {TOKEN}".encode())

    def do_GET(self):
        if not self.authorized():
            return self.reply(401, {"error": "unauthorized"})
        if self.path == "/status":
            return self.reply(200, status())
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        if not self.authorized():
            return self.reply(401, {"error": "unauthorized"})
        if self.path not in ("/on", "/off"):
            return self.reply(404, {"error": "not found"})
        act = self.path[1:]
        with LOCK:
            # off 는 실행 전에 남긴다: 끄다가 실패해도 watchdog 이 다시 켜지 않게.
            # on 은 성공했을 때만 남긴다: 실패한 on 이 want=on 으로 남으면 watchdog 이 나중에 사람 모르게 켠다.
            # 실패하면 want 는 요청 전 값 그대로다
            if act == "off":
                set_want("off")
            t0 = time.time()
            rc, msg = run(act)
            if act == "on" and rc == 0:
                set_want("on")
            st = status()
        audit(act, rc, time.time() - t0, msg)
        self.reply(200 if rc == 0 else 500, {"ok": rc == 0, "message": msg, **st})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    # want 기록이 없는 이전 버전에서 켜 둔 브리지가 살아 있으면 그 상태를 이어받는다
    if not get_want() and bridge_alive():
        set_want("on")
    if WATCH_SEC > 0:
        threading.Thread(target=watchdog, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
