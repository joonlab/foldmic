"""bin/foldmic 의 on/off 가 foldmicd 로 넘어가는지 확인한다.

가짜 에이전트를 127.0.0.1 임의 포트에 띄우고 FOLDMICD_PORT 로 가리킨다. 임시 HOME 과 빈 설정 파일을 쓰므로
진짜 foldmicd·마이크·기본 입력 장치는 건드리지 않는다(폰 주소가 비어 있어 직접 실행 경로도 장치에 닿기 전에 멈춘다).
"""
import json, os, shutil, socket, subprocess, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(ROOT, "bin", "foldmic")


class FakeAgent(BaseHTTPRequestHandler):
    token = ""
    seen = []

    def do_POST(self):
        auth = self.headers.get("Authorization", "")
        FakeAgent.seen.append((self.path, auth))
        if FakeAgent.token and auth != f"Bearer {FakeAgent.token}":
            body, code = {"error": "unauthorized"}, 401
        else:
            body, code = {"ok": True, "message": f"✓ fake {self.path[1:]}"}, 200
        b = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


class CliForwardTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="foldmic-cli-test-")
        self.conf = os.path.join(self.home, "empty-config")
        open(self.conf, "w").close()
        FakeAgent.seen = []
        FakeAgent.token = ""

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def env(self, port, token=None):
        e = {"HOME": self.home, "PATH": "/usr/bin:/bin", "FOLDMIC_CONFIG": self.conf,
             "FOLDMIC_PHONE": "", "FOLDMICD_PORT": str(port)}
        if token is not None:
            e["FOLDMICD_TOKEN"] = token
        return e

    def agent(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeAgent)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def run_cli(self, *args, env):
        return subprocess.run(["/bin/bash", CLI, *args], env=env, capture_output=True, text=True, timeout=60)

    def test_on_off_go_through_agent_with_token(self):
        FakeAgent.token = "t0ken-for-test"
        port = self.agent()
        r = self.run_cli("on", env=self.env(port, "t0ken-for-test"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✓ fake on", r.stdout)
        r = self.run_cli("off", env=self.env(port, "t0ken-for-test"))
        self.assertEqual(r.returncode, 0)
        self.assertEqual(FakeAgent.seen, [("/on", "Bearer t0ken-for-test"), ("/off", "Bearer t0ken-for-test")])

    def test_env_token_wins_over_empty_config_line(self):
        # config.example 을 그대로 복사하면 FOLDMICD_TOKEN="" 줄이 있다. 환경변수 토큰이 지워지면 안 된다
        with open(self.conf, "w") as f:
            f.write('FOLDMICD_TOKEN=""\n')
        FakeAgent.token = "t0ken-for-test"
        r = self.run_cli("on", env=self.env(self.agent(), "t0ken-for-test"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(FakeAgent.seen, [("/on", "Bearer t0ken-for-test")])

    def test_config_token_used_when_env_empty(self):
        with open(self.conf, "w") as f:
            f.write('FOLDMICD_TOKEN="from-config"\n')
        FakeAgent.token = "from-config"
        r = self.run_cli("on", env=self.env(self.agent()))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_wrong_token_explains_401(self):
        FakeAgent.token = "right"
        r = self.run_cli("on", env=self.env(self.agent(), "wrong"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("401", r.stdout)

    def test_without_agent_runs_directly(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()  # 아무도 듣지 않는 포트
        r = self.run_cli("on", env=self.env(port))
        self.assertEqual(r.returncode, 1)
        self.assertIn("폰 주소가 없습니다", r.stdout)

    def test_broken_agent_does_not_fall_back_to_direct_run(self):
        # 연결은 됐는데 응답이 비면(시간 초과·중간 끊김과 같은 부류) 직접 실행하지 않는다 — 브리지를 겹쳐 띄우지 않게
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        port = s.getsockname()[1]

        def accept_and_close():
            c, _ = s.accept()
            c.recv(4096)
            c.close()
        t = threading.Thread(target=accept_and_close, daemon=True)
        t.start()
        try:
            r = self.run_cli("on", env=self.env(port))
        finally:
            t.join(5)
            s.close()
        self.assertEqual(r.returncode, 1)
        self.assertIn("제대로 응답하지 않았습니다", r.stdout)
        self.assertNotIn("폰 주소가 없습니다", r.stdout)

    def test_agent_context_skips_forwarding(self):
        port = self.agent()
        e = self.env(port)
        e["FOLDMIC_VIA_AGENT"] = "1"
        r = self.run_cli("on", env=e)
        self.assertIn("폰 주소가 없습니다", r.stdout)
        self.assertEqual(FakeAgent.seen, [])


if __name__ == "__main__":
    unittest.main()
