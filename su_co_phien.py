"""Giám sát và xử lý sự cố trên các phiên do bộ mô phỏng tạo."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import sqlite3

from chay_thuc_nghiem import make_accounts, make_documents, timestamp
from giam_sat_ai import AuditAssistant, Request, as_json

RULE_VERSION = "PHIEN-1"
WINDOW_SECONDS = 60
DISTINCT_DOCUMENTS = 4
DENIALS = 2
AUDITOR = "VH01"
DEFAULT_ACCOUNT = "TV-A01"


@dataclass(frozen=True)
class PlannedEvent:
    second: int
    document: str
    observed_mismatch: bool = False


@dataclass(frozen=True)
class Trace:
    id: str
    events: tuple[PlannedEvent, ...]
    new_device: bool
    account: str = DEFAULT_ACCOUNT


def single_alert(event):
    """Đối chứng. Đánh giá từng yêu cầu mà không xem lịch sử phiên."""
    return event["level"] == "restricted" and (
        event["mismatch"] or event["reason"] == "GROUP_REQUIRED"
    )


class SessionMonitor:
    def __init__(self, new_device):
        self.window = deque()
        self.new_device = new_device
        self.first_alert = None

    def observe(self, second, event):
        while self.window and self.window[0][0] <= second - WINDOW_SECONDS:
            self.window.popleft()
        if event["level"] == "restricted":
            self.window.append((second, event))
        if self.first_alert is not None:
            return None
        candidates = [item for _, item in self.window]
        documents = {item["doc_id"] for item in candidates}
        denials = sum(item["reason"] == "GROUP_REQUIRED" for item in candidates)
        distinct = len(documents)
        if event["level"] == "restricted" and event["mismatch"]:
            reason = "Sai lệch giữa quyền hiệu lực và tín hiệu truy xuất"
            candidates = [event]
        elif distinct >= DISTINCT_DOCUMENTS and (denials >= DENIALS or self.new_device):
            reason = "Nhiều tài liệu giới hạn kèm tín hiệu rủi ro trong phiên"
        else:
            return None
        self.first_alert = {
            "rule": RULE_VERSION, "reason": reason, "second": second,
            "request_ids": [item["request_id"] for item in candidates],
            "distinct_documents": distinct, "denials": denials, "new_device": self.new_device,
        }
        return self.first_alert


def make_assistant(database=":memory:"):
    db = sqlite3.connect(database)
    db.execute("PRAGMA foreign_keys=ON")
    return AuditAssistant(db, make_documents())


def initialize(assistant, trace):
    assistant.set_policy(trace.id, timestamp(0), "P1")
    account = next(a for a in make_accounts() if a.id == trace.account)
    assistant.set_rights(trace.id, account, timestamp(0), "Q1")


def check_request(assistant, trace, event, request_id):
    document = assistant.documents[event.document]
    # A mismatch is a test observation. The existing policy engine still decides.
    request = Request(
        request_id, trace.account, f"PH-{trace.id}", document.title, timestamp(event.second),
        "ALLOW" if event.observed_mismatch else "",
    )
    result = assistant.ask(trace.id, request)
    if result["doc_id"] != document.id:
        raise RuntimeError(f"Tài liệu truy xuất ngoài kịch bản: {request_id}")
    return result


def demo_trace(kind):
    if kind == "routine":
        docs = ("DA-A-01", "DA-A-02", "DA-A-03", "DA-A-04", "DA-A-05", "CK-01")
        return Trace("DEMO-HOP-LE", tuple(PlannedEvent(7*i + 5, doc) for i, doc in enumerate(docs)), False)
    docs = ("DA-A-01", "DA-A-02", "DA-A-03", "DA-A-04", "DA-A-05", "CK-01")
    return Trace("DEMO-NGHI-VAN", tuple(PlannedEvent(7*i + 5, doc) for i, doc in enumerate(docs)), True)


class IncidentDemo:
    """Bộ điều khiển màn demo. Mọi thao tác nằm trong một phiên giả lập."""
    def __init__(self, kind, database=":memory:"):
        self.trace = demo_trace(kind)
        self.assistant = make_assistant(database)
        initialize(self.assistant, self.trace)
        self.assistant.db.execute(
            "CREATE TABLE incident_journal (seq INTEGER PRIMARY KEY, time_seconds INTEGER, kind TEXT, actor TEXT, data TEXT)"
        )
        self.monitor = SessionMonitor(self.trace.new_device)
        self.state = "monitoring"
        self.timeline = []
        self.requests = []
        self.position = 0
        self.clock = 0
        self.record("started", "SYSTEM", {"new_device": self.trace.new_device})

    def close(self):
        self.assistant.db.close()

    def record(self, kind, actor, data):
        entry = {"second": self.clock, "kind": kind, "actor": actor, "data": data}
        with self.assistant.db:
            self.assistant.db.execute(
                "INSERT INTO incident_journal(time_seconds, kind, actor, data) VALUES (?, ?, ?, ?)",
                (self.clock, kind, actor, as_json(data)),
            )
        self.timeline.append(entry)

    def send(self, event):
        self.clock = event.second
        req_id = f"{self.trace.id}-{len(self.requests)+1:02}"
        result = check_request(self.assistant, self.trace, event, req_id)
        self.requests.append(result)
        self.record("request", self.trace.account, {
            k: result[k] for k in ("request_id", "doc_id", "allowed", "context", "reason")
        })
        alert = self.monitor.observe(self.clock, result)
        if alert:
            self.state = "alerted"
            self.record("alert", "SYSTEM", alert)

    def step(self):
        if self.position < len(self.trace.events):
            event = self.trace.events[self.position]
            self.send(PlannedEvent(max(self.clock + 1, event.second), event.document, event.observed_mismatch))
            self.position += 1

    def play(self):
        while self.position < len(self.trace.events):
            self.step()
            if self.state == "alerted":
                break

    def transition(self, action):
        rules = {
            "confirm": ("alerted", "confirmed", "Xác nhận cần can thiệp"),
            "dismiss": ("alerted", "dismissed", "Đã rà soát và bác bỏ nghi vấn"),
            "restrict": ("confirmed", "restricted", "Tạm dừng truy xuất tài liệu nội bộ"),
            "restore": ("restricted", "restored", "Khôi phục phiên sau rà soát"),
        }
        previous, new_state, note = rules[action]
        if self.state != previous:
            raise ValueError("Thao tác chưa phù hợp với trạng thái sự cố hiện tại.")
        self.clock += 1
        if action in {"restrict", "restore"}:
            self.assistant.add_session_action(
                self.trace.id, self.trace.account, f"PH-{self.trace.id}", timestamp(self.clock),
                action, AUDITOR, note,
            )
        self.state = new_state
        self.record(action, AUDITOR, {"note": note, "status": new_state})

    def probe(self, public):
        if self.state not in {"restricted", "restored"}:
            raise ValueError("Cần hạn chế hoặc khôi phục phiên trước khi gửi yêu cầu đối chứng.")
        self.send(PlannedEvent(self.clock + 5, "CK-01" if public else "DA-A-05"))

    def view(self):
        evidence = []
        for event in self.requests:
            replay = self.assistant.replay(event, True)
            evidence.append({
                "request_id": event["request_id"], "recorded": event["reason"],
                "replayed": replay["reason"], "match": event["allowed"] == replay["allowed"] and event["reason"] == replay["reason"],
                "rights_version": replay["rights_version"], "policy_version": replay["policy_version"],
            })
        return {
            "trace_id": self.trace.id, "actor": self.trace.account, "state": self.state,
            "position": self.position, "length": len(self.trace.events),
            "timeline": self.timeline, "alert": self.monitor.first_alert, "evidence": evidence,
        }
