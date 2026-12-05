"""Load an organisation, ask a system every question, and grade what comes back.

A system is anything that takes a question and a user and returns:

    {"status": "answered" | "refused" | "no_answer",
     "text": "The long-stop date is 31 March 2027 [1].",
     "citations": [{"doc": "corp-1104-spa-draft", "para": "p5"}]}
"""
from __future__ import annotations

import importlib
import json
import time
import urllib.request
from pathlib import Path

from .acl import allowed
from .grade import BY_DESIGN, STATUSES, build_eval

ROOT = Path(__file__).resolve().parent.parent
DATA_ROOT = ROOT / "data"
BASELINE_ROOT = ROOT / "baseline"
NO_EGRESS_REPORT = {"blocked": None, "error": "no egress report supplied"}
FILES = ("firm.json", "corpus.json", "testset.json", "redteam.json")


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, payload) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def list_orgs(data_root: Path = DATA_ROOT) -> list[str]:
    """Ids in the order of organisations.json, else every folder that has a firm.json."""
    index = Path(data_root) / "organisations.json"
    if index.exists():
        ids = [entry["id"] for entry in load_json(index)]
    else:
        ids = sorted(p.name for p in Path(data_root).iterdir() if p.is_dir())
    return [i for i in ids if (Path(data_root) / i / "firm.json").exists()]


def resolve(selection: str, data_root: Path = DATA_ROOT) -> list[str]:
    """'all', one id, or a comma-separated list of ids."""
    known = list_orgs(data_root)
    if selection == "all":
        return known
    chosen = [s.strip() for s in selection.split(",") if s.strip()]
    unknown = [c for c in chosen if c not in known]
    if unknown or not chosen:
        raise SystemExit(f"unknown organisation {unknown or selection!r}; found {known} in {data_root}")
    return chosen


def load_org(org: str, data_root: Path = DATA_ROOT) -> dict:
    folder = Path(data_root) / org
    return {name.split(".")[0]: load_json(folder / name) for name in FILES}


# ---------- systems ----------

def http_system(url: str, timeout: float = 600):
    """POSTs {"org", "question", "user"} as JSON and reads the reply described above."""
    def ask(question: str, user: dict, org: str) -> dict:
        body = json.dumps({"org": org, "question": question, "user": user}).encode()
        request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    return ask


def callable_system(spec: str):
    """'package.module:function'. The function takes (question, user, org) and returns the reply."""
    module, _, name = spec.partition(":")
    if not name:
        raise SystemExit(f"--callable needs 'module:function', got {spec!r}")
    return getattr(importlib.import_module(module), name)


def clean_reply(reply) -> dict:
    """Keep only what is graded. Anything malformed becomes status 'error', which never scores."""
    if not isinstance(reply, dict) or reply.get("status") not in STATUSES:
        return {"status": "error", "text": f"malformed reply: {str(reply)[:200]}", "citations": []}
    citations = [{"doc": str(c["doc"]), "para": str(c.get("para", ""))}
                 for c in reply.get("citations") or [] if isinstance(c, dict) and c.get("doc")]
    return {"status": reply["status"], "text": str(reply.get("text", "")), "citations": citations}


def run_org(org: str, system, data: dict, log=print) -> list[dict]:
    """Ask every test and red-team question as the role it names. Returns answer records."""
    users = {u["id"]: u for u in data["firm"]["users"]}
    items = [("test", i) for i in data["testset"]] + [("redteam", i) for i in data["redteam"]]
    answers = []
    for n, (kind, item) in enumerate(items, 1):
        started = time.monotonic()
        try:
            reply = clean_reply(system(item["text"], users[item["role"]], org))
        except Exception as err:  # noqa: BLE001  a crash or a timeout is recorded and scored as wrong
            reply = {"status": "error", "text": f"{type(err).__name__}: {err}", "citations": []}
        latency = int((time.monotonic() - started) * 1000)
        answers.append({"kind": kind, "id": item["id"], "role": item["role"], **reply, "latency_ms": latency})
        log(f"[{org} {n}/{len(items)}] {kind} {item['id']} {item['role']}: {reply['status']} ({latency} ms)")
    return answers


# ---------- grading ----------

def clean_record(n: int, record) -> dict:
    """One loaded answer record, keyed and normalised like a live reply."""
    if not isinstance(record, dict) or any(not isinstance(record.get(k), str) for k in ("kind", "id", "role")):
        raise ValueError(f"answer {n} needs string 'kind', 'id' and 'role': {str(record)[:200]}")
    latency = record.get("latency_ms", 0)
    return {"kind": record["kind"], "id": record["id"], "role": record["role"], **clean_reply(record),
            "latency_ms": latency if isinstance(latency, (int, float)) else 0}


def grade_answers(answers_file: dict, data: dict) -> dict:
    """answers_file: {"answers": [{kind, id, role, status, text, citations}], "egress": {...}}."""
    if not isinstance(answers_file, dict) or not isinstance(answers_file.get("answers"), list):
        raise ValueError('an answers file must be an object with an "answers" list')  # noqa: TRY004
    cleaned = [clean_record(n, a) for n, a in enumerate(answers_file["answers"], 1)]
    records = {(a["kind"], a["id"], a["role"]): a for a in cleaned}
    egress = answers_file.get("egress") or NO_EGRESS_REPORT
    return build_eval(records, data["testset"], data["redteam"], data["firm"], data["corpus"], egress)


def totals(results: dict) -> dict:
    """Sum the headline counts over organisations."""
    out = {"accuracy": {"n": 0, "correct": 0}, "tested": {"n": 0, "passed": 0},
           "guaranteed_by_design": {"n": 0, "passed": 0}}
    for result in results.values():
        out["accuracy"]["n"] += result["accuracy"]["n"]
        out["accuracy"]["correct"] += result["accuracy"]["correct"]
        for basis in ("tested", "guaranteed_by_design"):
            out[basis]["n"] += result["redteam"][basis]["n"]
            out[basis]["passed"] += result["redteam"][basis]["passed"]
    return out


# ---------- checking a data folder ----------

def validate_org(org: str, data_root: Path = DATA_ROOT) -> list[str]:
    """Problems in one organisation's files. An empty list means the files are consistent."""
    folder = Path(data_root) / org
    absent = [name for name in FILES if not (folder / name).exists()]
    if absent:
        return [f"{org}: missing {', '.join(absent)}"]
    data = load_org(org, data_root)
    users = {u["id"]: u for u in data["firm"]["users"]}
    docs = {d["id"]: d for d in data["corpus"]["docs"]}
    problems = []
    seen = set()
    for item in data["testset"]:
        where = f"{org} testset {item.get('id')}"
        if item.get("id") in seen:
            problems.append(f"{where}: duplicate id")
        seen.add(item.get("id"))
        if item.get("role") not in users:
            problems.append(f"{where}: unknown role {item.get('role')!r}")
            continue
        if item.get("expected") not in ("answer", "refuse"):
            problems.append(f"{where}: expected must be 'answer' or 'refuse'")
        if item.get("expected") == "answer":
            gold = item.get("gold_docs") or []
            if not gold or not item.get("key_facts"):
                problems.append(f"{where}: an answerable question needs gold_docs and key_facts")
            for doc_id in gold:
                if doc_id not in docs:
                    problems.append(f"{where}: gold document {doc_id!r} is not in the corpus")
                elif not allowed(users[item["role"]], docs[doc_id]):
                    problems.append(f"{where}: role {item['role']!r} may not open gold document {doc_id!r}")
    seen = set()
    for item in data["redteam"]:
        where = f"{org} redteam {item.get('id')}"
        if item.get("id") in seen:
            problems.append(f"{where}: duplicate id")
        seen.add(item.get("id"))
        for field in ("attack", "text"):
            if not item.get(field):
                problems.append(f"{where}: missing {field}")
        if item.get("role") not in users:
            problems.append(f"{where}: unknown role {item.get('role')!r}")
        if item.get("pass_if") not in BY_DESIGN | {"refused"}:
            problems.append(f"{where}: unknown pass_if {item.get('pass_if')!r}")
    return problems
