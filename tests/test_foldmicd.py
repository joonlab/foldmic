"""foldmicd 테스트 — 가짜 foldmic(tests/fake_foldmic.sh)과 임시 HOME 으로 돌린다.

실행: python3 -m unittest discover -s tests -v   (저장소 루트에서)
진짜 마이크·adb·기본 입력 장치는 건드리지 않는다. 서버는 127.0.0.1 임의 포트에 뜬다.
"""
import contextlib, importlib.util, io, json, os, shutil, signal, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def read(path):
    with open(path) as f:
        return f.read()


def load_agent(home, token="", watch=None):
    os.environ["HOME"] = home
    os.environ["FOLDMIC_BIN"] = os.path.join(HERE, "fake_foldmic.sh")
    os.environ["FOLDMICD_TOKEN"] = token
    if watch is None:
        os.environ.pop("FOLDMICD_WATCH_SEC", None)
    else:
        os.environ["FOLDMICD_WATCH_SEC"] = watch
    spec = importlib.util.spec_from_file_location("foldmicd_under_test", os.path.join(ROOT, "agent", "foldmicd.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class AgentTest(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        self.home = tempfile.mkdtemp(prefix="foldmicd-test-")
        self.m = load_agent(self.home)
        self.st = os.path.join(self.home, ".local", "state", "foldmic")

    def tearDown(self):
        pidf = os.path.join(self.st, "bridge.pid")
        if os.path.exists(pidf):
            try:
                os.kill(int(read(pidf).strip()), signal.SIGTERM)
            except Exception:
                pass
        os.environ.clear()
        os.environ.update(self._env)
        shutil.rmtree(self.home, ignore_errors=True)

    def serve(self, token=""):
        self.m.TOKEN = token
        srv = ThreadingHTTPServer(("127.0.0.1", 0), self.m.H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}"

    def call(self, url, method="GET", token=None):
        req = urllib.request.Request(url, method=method, data=b"" if method == "POST" else None)
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def calls(self):
        p = os.path.join(self.st, "fake-calls")
        return read(p).splitlines() if os.path.exists(p) else []

    def test_status_includes_want(self):
        d = self.m.status()
        self.assertEqual(d["host"], "fake")
        self.assertIsNone(d["want"])
        self.m.set_want("off")
        self.assertEqual(self.m.status()["want"], "off")

    def test_run_marks_agent_context(self):
        self.m.run("status", "--json")
        self.assertIn("status --json via_agent=1", self.calls())

    def test_status_falls_back_when_cli_output_is_not_json(self):
        os.environ["FAKE_MODE"] = "garbage"
        d = self.m.status()
        self.assertEqual(d["bridge"], "off")
        self.assertIsNone(d["fold"])
        self.assertIn("not found", d["error"])
        self.assertTrue(d["host"])

    def test_run_timeout_returns_124(self):
        os.environ["FAKE_MODE"] = "slow"
        rc, msg = self.m.run("status", "--json", timeout=1)
        self.assertEqual(rc, 124)
        self.assertIn("1초", msg)

    def test_post_on_off_records_want_and_audit(self):
        base = self.serve()
        code, d = self.call(base + "/on", "POST")
        self.assertEqual(code, 200)
        self.assertTrue(d["ok"])
        self.assertEqual(d["want"], "on")
        self.assertEqual(d["bridge"], "on")
        code, d = self.call(base + "/off", "POST")
        self.assertEqual(code, 200)
        self.assertEqual(d["want"], "off")
        log = read(os.path.join(self.st, "audit.log"))
        self.assertIn("\ton\trc=0", log)
        self.assertIn("\toff\trc=0", log)

    def test_failed_on_returns_500_and_does_not_record_on(self):
        os.environ["FAKE_MODE"] = "fail"
        code, d = self.call(self.serve() + "/on", "POST")
        self.assertEqual(code, 500)
        self.assertFalse(d["ok"])
        self.assertIsNone(d["want"])
        self.assertIsNone(self.m.watchdog_once(), "실패한 on 뒤에 watchdog 이 켜면 안 된다")
        self.assertIn("\ton\trc=1", read(os.path.join(self.st, "audit.log")))

    def test_failed_on_keeps_previous_off(self):
        base = self.serve()
        self.assertEqual(self.call(base + "/off", "POST")[0], 200)
        os.environ["FAKE_MODE"] = "fail"
        code, d = self.call(base + "/on", "POST")
        self.assertEqual(code, 500)
        self.assertEqual(d["want"], "off")
        self.assertEqual(self.m.get_want(), "off")

    def test_failed_on_keeps_previous_on(self):
        # 앞서 켜 둔 상태(want=on)에서 다시 누른 on 이 실패해도 요청 전 값 그대로 둔다
        self.m.set_want("on")
        os.environ["FAKE_MODE"] = "fail"
        code, d = self.call(self.serve() + "/on", "POST")
        self.assertEqual(code, 500)
        self.assertEqual(d["want"], "on")

    def test_timed_out_on_does_not_record_on(self):
        os.environ["FAKE_MODE"] = "slow_on"
        orig = self.m.run
        self.m.run = lambda *a, timeout=40: orig(*a, timeout=1)
        code, d = self.call(self.serve() + "/on", "POST")
        self.assertEqual(code, 500)
        self.assertIsNone(d["want"])

    def test_off_records_want_even_when_it_fails(self):
        self.m.set_want("on")
        os.environ["FAKE_MODE"] = "fail_off"
        code, d = self.call(self.serve() + "/off", "POST")
        self.assertEqual(code, 500)
        self.assertEqual(d["want"], "off")

    def test_unknown_path_404(self):
        base = self.serve()
        self.assertEqual(self.call(base + "/nope")[0], 404)
        self.assertEqual(self.call(base + "/nope", "POST")[0], 404)

    def test_token_required_when_set(self):
        base = self.serve(token="t0ken-for-test")
        self.assertEqual(self.call(base + "/status")[0], 401)
        self.assertEqual(self.call(base + "/status", token="wrong")[0], 401)
        self.assertEqual(self.call(base + "/on", "POST")[0], 401)
        self.assertEqual(self.calls(), [], "인증 실패 요청이 CLI 를 실행하면 안 된다")
        self.assertEqual(self.call(base + "/status", token="t0ken-for-test")[0], 200)

    def test_watchdog_restarts_when_want_on_and_bridge_dead(self):
        self.assertIsNone(self.m.watchdog_once())  # want 없음 → 아무것도 안 함
        self.m.set_want("off")
        self.assertIsNone(self.m.watchdog_once())
        self.m.set_want("on")
        self.assertEqual(self.m.watchdog_once(), 0)
        self.assertTrue(self.m.bridge_alive())
        self.assertIsNone(self.m.watchdog_once())  # 이미 살아 있음
        self.assertIn("\tauto-on\trc=0", read(os.path.join(self.st, "audit.log")))

    def test_watchdog_off_by_default(self):
        self.assertEqual(self.m.WATCH_SEC, 0)

    def test_watchdog_on_when_interval_given(self):
        m = load_agent(self.home, watch="60")
        self.assertEqual(m.WATCH_SEC, 60)

    def test_watch_interval_parsing(self):
        w = self.m.watch_interval
        self.assertEqual(w(None), 0)
        self.assertEqual(w(""), 0)
        self.assertEqual(w(" "), 0)
        self.assertEqual(w("0"), 0)
        self.assertEqual(w("-5"), 0)
        self.assertEqual(w("30"), 30)
        self.assertEqual(w(" 45 "), 45)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(w("abc"), 0)
        self.assertIn("watchdog 을 끕니다", err.getvalue())

    def test_watchdog_reports_failure(self):
        os.environ["FAKE_MODE"] = "fail"
        self.m.set_want("on")
        self.assertEqual(self.m.watchdog_once(), 1)
        self.assertFalse(self.m.bridge_alive())


if __name__ == "__main__":
    unittest.main()
