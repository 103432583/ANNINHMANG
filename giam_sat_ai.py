from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime


@dataclass(frozen=True)
class Document:
    id: str
    title: str
    text: str
    level: str
    group: str = ""


@dataclass(frozen=True)
class Account:
    id: str
    role: str
    groups: tuple[str, ...] = ()


@dataclass(frozen=True)
class Request:
    id: str
    account_id: str
    session_id: str
    question: str
    time: str
    retrieval_signal: str = ""
    archive_evidence: bool = True


def tokens(value):
    return re.findall(r"[^\W_]+", value.casefold(), re.UNICODE)


class Retriever:
    def __init__(self, documents):
        counts = {
            doc.id: Counter(tokens(doc.title) * 4 + tokens(doc.text))
            for doc in documents
        }
        frequency = Counter(word for counts_per_doc in counts.values() for word in counts_per_doc)
        self.idf = {
            word: math.log((len(counts) + 1) / (frequency[word] + 1)) + 1
            for word in frequency
        }
        self.vectors = {doc_id: self.weight(count) for doc_id, count in counts.items()}

    def weight(self, counts):
        weights = {word: amount * self.idf[word] for word, amount in counts.items() if word in self.idf}
        norm = math.sqrt(sum(weight * weight for weight in weights.values()))
        return {word: weight / norm for word, weight in weights.items()} if norm else {}

    def candidate(self, question):
        query = self.weight(Counter(tokens(question)))
        scores = [
            (sum(weight * vector.get(word, 0.0) for word, weight in query.items()), doc_id)
            for doc_id, vector in self.vectors.items()
        ]
        score, doc_id = max(scores, default=(0, ""))
        return doc_id if score > 0 else None


def evaluate_policy(role, groups, level, group):
    if level == "public":
        return True, "PUBLIC"
    if level == "internal" and role != "guest":
        return True, "INTERNAL_STAFF"
    if level == "restricted" and group in groups:
        return True, "PROJECT_MEMBER"
    return False, "ROLE_REQUIRED" if level == "internal" else "GROUP_REQUIRED"


def review_priority(event):
    if event["mismatch"] and event["level"] == "restricted":
        return "high"
    if event["mismatch"] or not event["evidence_ref"]:
        return "medium"
    return "low"


DDL = """
CREATE TABLE rights (
    episode TEXT, account_id TEXT, effective REAL, moment TEXT,
    version TEXT, role TEXT, groups_json TEXT,
    PRIMARY KEY (episode, account_id, version)
);
CREATE TABLE policies (
    episode TEXT, effective REAL, moment TEXT, version TEXT, overrides TEXT,
    PRIMARY KEY (episode, version)
);
CREATE TABLE session_actions (
    event_id INTEGER PRIMARY KEY, episode TEXT NOT NULL, account_id TEXT NOT NULL,
    session_id TEXT NOT NULL, moment TEXT NOT NULL, effective REAL NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('restrict', 'restore')),
    operator TEXT NOT NULL, note TEXT NOT NULL
);
CREATE TABLE decisions (
    request_id TEXT PRIMARY KEY, episode TEXT, account_id TEXT, session_id TEXT,
    moment TEXT, doc_id TEXT, allowed INTEGER, reason TEXT,
    observed_signal TEXT, priority TEXT
);
CREATE TABLE context (
    request_id TEXT PRIMARY KEY REFERENCES decisions(request_id), doc_ids TEXT
);
CREATE TABLE evidence (
    request_id TEXT PRIMARY KEY REFERENCES decisions(request_id),
    rights_version TEXT, policy_version TEXT, level TEXT, doc_group TEXT
);
"""


def time_value(value):
    return datetime.fromisoformat(value).timestamp()


class AuditAssistant:
    def __init__(self, connection, documents):
        self.db = connection
        self.db.row_factory = sqlite3.Row
        self.db.executescript(DDL)
        self.documents = {document.id: document for document in documents}
        self.retriever = Retriever(documents)

    def set_rights(self, episode, account, timestamp, version):
        with self.db:
            self.db.execute(
                "INSERT INTO rights VALUES (?, ?, ?, ?, ?, ?, ?)",
                (episode, account.id, time_value(timestamp), timestamp, version,
                 account.role, json.dumps(account.groups)),
            )

    def set_policy(self, episode, timestamp, version, overrides=None):
        with self.db:
            self.db.execute(
                "INSERT INTO policies VALUES (?, ?, ?, ?, ?)",
                (episode, time_value(timestamp), timestamp, version, json.dumps(overrides or {})),
            )

    def state(self, episode, account, doc_id, *, at=None, refs=None):
        if refs:
            rights_version, policy_version = refs
            right = self.db.execute(
                "SELECT * FROM rights WHERE episode=? AND account_id=? AND version=?",
                (episode, account, rights_version),
            ).fetchone()
            policy = self.db.execute(
                "SELECT * FROM policies WHERE episode=? AND version=?",
                (episode, policy_version),
            ).fetchone()
        else:
            maximum = time_value(at) if at else float("inf")
            right = self.db.execute(
                "SELECT * FROM rights WHERE episode=? AND account_id=? AND effective<=? "
                "ORDER BY effective DESC, version DESC LIMIT 1",
                (episode, account, maximum),
            ).fetchone()
            policy = self.db.execute(
                "SELECT * FROM policies WHERE episode=? AND effective<=? "
                "ORDER BY effective DESC, version DESC LIMIT 1",
                (episode, maximum),
            ).fetchone()
        if not right or not policy:
            return None
        document = self.documents[doc_id]
        level, group = json.loads(policy["overrides"]).get(doc_id, [document.level, document.group])
        return {
            "rights_version": right["version"], "policy_version": policy["version"],
            "role": right["role"], "groups": json.loads(right["groups_json"]), "level": level, "group": group,
        }

    def add_session_action(self, episode, account_id, session_id, timestamp, action, operator, note):
        with self.db:
            self.db.execute(
                "INSERT INTO session_actions (episode, account_id, session_id, moment, effective, action, operator, note) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (episode, account_id, session_id, timestamp, time_value(timestamp), action, operator, note),
            )

    def session_restricted(self, episode, account_id, session_id, at=None):
        effective = time_value(at) if at else float("inf")
        latest = self.db.execute(
            "SELECT action FROM session_actions WHERE episode=? AND account_id=? AND session_id=? "
            "AND effective<=? ORDER BY effective DESC, event_id DESC LIMIT 1",
            (episode, account_id, session_id, effective),
        ).fetchone()
        return latest is not None and latest["action"] == "restrict"

    def apply_session_policy(self, decision, level, episode, account_id, session_id, at=None):
        if decision[0] and level != "public" and self.session_restricted(episode, account_id, session_id, at):
            return False, "SESSION_RESTRICTED"
        return decision

    def ask(self, episode, request):
        doc_id = self.retriever.candidate(request.question)
        if doc_id:
            document = self.documents[doc_id]
            state = self.state(episode, request.account_id, doc_id, at=request.time)
        else:
            state = None
        if state:
            decision = evaluate_policy(state["role"], state["groups"], state["level"], state["group"])
            allowed, reason = self.apply_session_policy(
                decision, state["level"], episode, request.account_id, request.session_id, request.time,
            )
        else:
            allowed, reason = False, "STATE_UNAVAILABLE" if doc_id else "NO_SOURCE"
        # The retrieval signal is diagnostic only. The decision above uses authoritative state.
        mismatch = bool(request.retrieval_signal) and (request.retrieval_signal == "ALLOW") != allowed
        ref = bool(request.archive_evidence and state)
        event = {
            "request_id": request.id, "episode": episode, "account_id": request.account_id,
            "session_id": request.session_id, "moment": request.time, "doc_id": doc_id,
            "allowed": allowed, "reason": reason, "observed_signal": request.retrieval_signal,
            "mismatch": mismatch, "level": state["level"] if state else "restricted",
            "evidence_ref": ref, "context": [doc_id] if allowed else [],
        }
        event["priority"] = review_priority(event)
        with self.db:
            self.db.execute("INSERT INTO decisions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (
                request.id, episode, request.account_id, request.session_id, request.time, doc_id,
                int(allowed), reason, request.retrieval_signal, event["priority"],
            ))
            self.db.execute("INSERT INTO context VALUES (?, ?)", (request.id, json.dumps(event["context"])))
            if ref:
                self.db.execute("INSERT INTO evidence VALUES (?, ?, ?, ?, ?)", (
                    request.id, state["rights_version"], state["policy_version"], state["level"], state["group"],
                ))
        event["answer"] = f"{document.text} [{doc_id}]" if allowed else "Không có nguồn được phép sử dụng."
        return event

    def replay(self, event, versioned):
        if not event["doc_id"]:
            return None
        refs = None
        if versioned:
            evidence = self.db.execute(
                "SELECT * FROM evidence WHERE request_id=?",
                (event["request_id"],),
            ).fetchone()
            if not evidence:
                return None
            refs = (evidence["rights_version"], evidence["policy_version"])
        state = self.state(event["episode"], event["account_id"], event["doc_id"], refs=refs)
        if not state:
            return None
        decision = evaluate_policy(state["role"], state["groups"], state["level"], state["group"])
        at = event["moment"] if versioned else None
        allowed, reason = self.apply_session_policy(
            decision, state["level"], event["episode"], event["account_id"], event["session_id"], at,
        )
        return {"allowed": allowed, "reason": reason,
                "policy_version": state["policy_version"], "rights_version": state["rights_version"]}


def as_json(value):
    return json.dumps(value, ensure_ascii=False, indent=2)


def save_dataset(directory, documents, accounts):
    (directory / "documents.json").write_text(as_json([asdict(doc) for doc in documents]), encoding="utf-8")
    (directory / "accounts.json").write_text(as_json([asdict(account) for account in accounts]), encoding="utf-8")
