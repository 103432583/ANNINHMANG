"""Mở giao diện HTML điều khiển phiên thử nghiệm trên máy cục bộ."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import webbrowser

from su_co_phien import IncidentDemo
from thu_hoi_quyen import RevocationDemo

ROOT = Path(__file__).resolve().parent
UI = ROOT / "demo_su_co.html"
LEGACY = ROOT / "ket_qua" / "Trinh_dien_kiem_toan_AI.html"
METRICS = ROOT / "ket_qua_su_co" / "chi_so_su_co.json"
LEGACY_METRICS = LEGACY.parent / "chi_so.json"
LEGACY_TRACE = LEGACY.parent / "demo.json"


NAV_STYLE = """
<style>
.demo-nav {display:flex;flex-wrap:wrap;gap:8px;margin:0 0 14px}
.demo-nav a {color:#12594d;background:#fff;border:1px solid #a7bbb4;border-radius:7px;
    font:inherit;font-weight:650;padding:.5rem .72rem;text-decoration:none}
.demo-nav a[aria-current=page] {background:#12594d;border-color:#12594d;color:#fff}
.demo-nav a:focus-visible {outline:2px solid #1c7f6c;outline-offset:2px}
</style>
"""


def archived_demo_page():
    page = LEGACY.read_text(encoding="utf-8")
    navigation = (
        '<nav class="demo-nav" aria-label="Điều hướng demo">'
        '<a href="/">Mở demo tương tác chung</a>'
        '<a href="#dong-thoi-gian">Dòng thời gian</a>'
        '<a href="#ra-soat">Rà soát theo ngân sách</a>'
        '<a href="#tai-lap">Tái lập quyết định</a>'
        '</nav>'
    )
    for label, section in (
        ("Dòng thời gian và bằng chứng", "dong-thoi-gian"),
        ("Rà soát theo ngân sách", "ra-soat"),
        ("Tái lập quyết định", "tai-lap"),
    ):
        page = page.replace(f"<section><h2>{label}</h2>",
                            f'<section id="{section}"><h2>{label}</h2>', 1)
    return page.replace("</head>", NAV_STYLE + "</head>", 1).replace("<main>", "<main>" + navigation, 1).encode("utf-8")


class DemoServer(HTTPServer):
    def __init__(self, port):
        super().__init__(("127.0.0.1", port), Handler)
        self.session = IncidentDemo("suspect")
        self.revocation = RevocationDemo()
        self.url = f"http://127.0.0.1:{self.server_port}"
        self.host = f"127.0.0.1:{self.server_port}"
        self.metrics = json.loads(METRICS.read_text(encoding="utf-8")) if METRICS.exists() else None
        self.legacy_metrics = json.loads(LEGACY_METRICS.read_text(encoding="utf-8")) if LEGACY_METRICS.exists() else None
        archived = json.loads(LEGACY_TRACE.read_text(encoding="utf-8")) if LEGACY_TRACE.exists() else []
        self.policy_comparison = [row for row in archived if row["request_id"] in {"DEMO-6", "DEMO-7"}]

    def apply(self, action, scenario):
        if action == "reset":
            if scenario not in {"suspect", "routine"}:
                raise ValueError("Kịch bản không hợp lệ.")
            fresh = IncidentDemo(scenario)
            self.session.close()
            self.session = fresh
        elif action == "play":
            self.session.play()
        elif action == "step":
            self.session.step()
        elif action in {"confirm", "dismiss", "restrict", "restore"}:
            self.session.transition(action)
        elif action in {"private", "public"}:
            self.session.probe(action == "public")
        else:
            raise ValueError("Thao tác không hợp lệ.")
        return self.session.view()

    def apply_revocation(self, action):
        if action == "reset":
            fresh = RevocationDemo()
            self.revocation.close()
            self.revocation = fresh
            return fresh.view()
        return self.revocation.apply(action)

    def server_close(self):
        super().server_close()
        if hasattr(self, "session"):
            self.session.close()
        if hasattr(self, "revocation"):
            self.revocation.close()


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, mime="application/json"):
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{mime}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def allowed_host(self):
        return self.headers.get("Host") == self.server.host

    def do_GET(self):
        if not self.allowed_host():
            return self.send(403, {"error": "Chỉ mở bằng địa chỉ cục bộ hiển thị trong terminal."})
        if self.path in {"/", "/thu-hoi-quyen"}:
            try:
                return self.send(200, archived_demo_page() if self.path == "/thu-hoi-quyen" else UI.read_bytes(), "text/html")
            except FileNotFoundError:
                return self.send(404, {"error": "Thiếu tệp trình diễn. Hãy giải nén toàn bộ gói ZIP."})
        if self.path == "/api":
            return self.send(200, {"view": self.server.session.view(), "metrics": self.server.metrics})
        if self.path == "/api/thu-hoi-quyen":
            return self.send(200, {"view": self.server.revocation.view(), "metrics": self.server.legacy_metrics,
                                   "policy_comparison": self.server.policy_comparison})
        if self.path == "/bang-chung-thu-hoi.json":
            return self.send(200, self.server.revocation.view())
        if self.path == "/bang-chung.json":
            return self.send(200, self.server.session.view())
        return self.send(404, {"error": "Không tìm thấy nội dung."})

    def do_POST(self):
        if (not self.allowed_host() or self.headers.get("Origin", self.server.url) != self.server.url
                or self.headers.get_content_type() != "application/json"):
            return self.send(403, {"error": "Yêu cầu ngoài giao diện demo."})
        if self.path not in {"/api", "/api/thu-hoi-quyen"}:
            return self.send(404, {"error": "Đường dẫn không hợp lệ."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1024:
                raise ValueError("Kích thước yêu cầu không hợp lệ.")
            params = json.loads(self.rfile.read(size))
            if not isinstance(params, dict):
                raise ValueError("Dữ liệu gửi phải là đối tượng JSON.")
            action = params.get("action")
            if self.path == "/api/thu-hoi-quyen":
                view = self.server.apply_revocation(action)
            else:
                view = self.server.apply(action, params.get("scenario"))
        except (TypeError, ValueError) as exc:
            return self.send(400, {"error": str(exc)})
        return self.send(200, {"view": view})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Mở demo xử lý sự cố trên 127.0.0.1.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    with DemoServer(args.port) as server:
        print(f"Mở {server.url} để trình diễn. Nhấn Ctrl+C để dừng.", flush=True)
        if not args.no_browser:
            webbrowser.open(server.url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
