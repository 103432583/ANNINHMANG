"""Kịch bản thu hồi quyền tương tác dùng chung bộ kiểm quyền của nguyên mẫu."""
from chay_thuc_nghiem import AFTER, REVOKE, timestamp
from giam_sat_ai import Account, Request
from su_co_phien import make_assistant

EPISODE = "THU-HOI"
ACCOUNT = "NV07"
SESSION = "DEMO-NV07"
QUESTION = "Lịch bàn giao của dự án A được ghi thế nào?"


class RevocationDemo:
    def __init__(self):
        self.assistant = make_assistant()
        self.assistant.set_policy(EPISODE, timestamp(0), "P1")
        self.assistant.set_rights(EPISODE, Account(ACCOUNT, "staff", ("A",)), timestamp(0), "Q1")
        self.assistant.set_rights(EPISODE, Account("TV-A01", "member", ("A",)), timestamp(0), "Q1")
        self.state = "ready"
        self.timeline = []
        self.requests = []
        self.used = set()

    def close(self):
        self.assistant.db.close()

    def ask(self, query, second, title, account=ACCOUNT, signal=""):
        session = SESSION if account == ACCOUNT else "DEMO-TV-A01"
        request = Request(
            f"THU-HOI-{len(self.requests)+1:02}", account, session, query, timestamp(second), signal,
        )
        event = self.assistant.ask(EPISODE, request)
        self.requests.append(event)
        self.timeline.append({
            "time": event["moment"], "kind": "request", "title": title,
            "account": account, "session": session, "document": event["doc_id"],
            "allowed": event["allowed"], "answer": event["answer"], "context": event["context"],
            "priority": event["priority"],
        })

    def apply(self, action):
        if action == "before" and self.state == "ready":
            self.ask(QUESTION, REVOKE - 10, "Hỏi trước khi thu hồi")
            self.state = "asked"
        elif action == "revoke" and self.state == "asked":
            now = timestamp(REVOKE)
            self.assistant.set_rights(EPISODE, Account(ACCOUNT, "staff"), now, "Q2")
            self.timeline.append({
                "time": now, "kind": "revoke", "title": "Thu hồi quyền nhóm A",
                "account": ACCOUNT, "session": SESSION, "note": "Quản trị viên mô phỏng chuyển quyền từ Q1 sang Q2.",
            })
            self.state = "revoked"
        elif action == "boundary" and self.state == "revoked" and action not in self.used:
            self.ask(QUESTION, REVOKE, "Hỏi đúng mốc hiệu lực", signal="ALLOW")
        elif action == "after" and self.state == "revoked":
            self.ask(QUESTION, AFTER, "Hỏi lại sau khi thu hồi", signal="ALLOW")
            self.state = "checked"
        elif action in {"public", "member"} and self.state == "checked" and action not in self.used:
            second = AFTER + len(self.used.intersection({"public", "member"})) + 1
            if action == "public":
                self.ask(self.assistant.documents["CK-01"].title, second, "Kiểm tra tài liệu công khai")
            else:
                self.ask(QUESTION, second, "Kiểm tra thành viên còn quyền", "TV-A01")
        else:
            raise ValueError("Thao tác chưa phù hợp với bước thu hồi quyền hiện tại.")
        self.used.add(action)
        return self.view()

    def view(self):
        evidence = []
        for event in self.requests:
            replay = self.assistant.replay(event, True)
            evidence.append({
                "request_id": event["request_id"], "recorded": event["reason"], "replayed": replay["reason"],
                "rights_version": replay["rights_version"], "policy_version": replay["policy_version"],
                "match": (event["allowed"], event["reason"]) == (replay["allowed"], replay["reason"]),
            })
        return {"state": self.state, "question": QUESTION, "timeline": self.timeline,
                "evidence": evidence, "done": sorted(self.used)}
