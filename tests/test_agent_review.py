"""Auslöser, tatsächliche Prüfergebnisse und Fehlerfälle der Agentenpipeline."""

import json
import subprocess
from pathlib import Path

import pytest
import yaml
from scripts import agent_review as review

ROOT = Path(__file__).resolve().parents[1]


def changed(path="src/realestate/formatting.py", additions=1, deletions=0, **extra):
    return {"filename": path, "additions": additions, "deletions": deletions, "status": "modified", **extra}


@pytest.mark.parametrize(
    ("files", "forced", "expected"),
    [
        ([changed(additions=299)], False, False),
        ([changed(additions=150, deletions=150)], False, True),
        ([changed(f"tests/fall_{i}.py") for i in range(10)], False, True),
        ([changed("README.md", 1000)], False, False),
        ([changed("src/realestate/tax.py")], False, True),
        ([changed(".claude/skills/pruefe-code/SKILL.md")], False, True),
        ([changed("neuer_name.py", previous_filename="src/realestate/finance.py")], False, True),
        ([], True, True),
    ],
)
def test_ausloeser(files, forced, expected):
    assert bool(review.review_reasons(files, forced)) == expected


@pytest.fixture
def plan():
    return {
        "number": 123,
        "head_sha": "a" * 40,
        "base_sha": "b" * 40,
        "eligible": True,
        "required": True,
        "can_run": True,
        "credentials": True,
        "reasons": ["Testauslöser"],
        "files": [changed("src/realestate/tax.py")],
    }


def valid_report():
    return {"summary": "Keine konkreten Fehler gefunden.", "findings": [], "limitations": ["Keine visuelle Prüfung."]}


def records():
    return {agent: {"agent": agent, "status": "success", "report": valid_report()} for agent in review.AGENTS}


def evidence():
    return {"checks": [{"name": name, "exit_code": 0} for name, _ in review.CHECKS]}


def test_bericht_ist_ohne_vollstaendige_belege_nicht_gruen(plan):
    body, ok = review.render(plan, evidence(), records(), "https://example.test/run", "owner/repo")
    assert ok
    assert "Keine gemeldeten Blocker" in body
    for missing in review.AGENTS:
        incomplete = records()
        del incomplete[missing]
        body, ok = review.render(plan, evidence(), incomplete, "https://example.test/run", "owner/repo")
        assert not ok
        assert "Unvollständig" in body
    failed = evidence()
    failed["checks"][0]["exit_code"] = 1
    assert not review.render(plan, failed, records(), "", "owner/repo")[1]
    assert not review.render(plan, {}, records(), "", "owner/repo")[1]
    plan["credentials"] = False
    assert not review.render(plan, evidence(), records(), "", "owner/repo")[1]


def test_blocker_und_modelltext_werden_korrekt_behandelt(plan):
    reports = records()
    reports["code-reviewer"]["report"]["findings"] = [
        {
            "severity": "blocker",
            "path": "src/realestate/tax.py",
            "line": 12,
            "title": "<script> @everyone",
            "impact": "Fehlende Eingabe führt zu einer Ausnahme.",
            "suggestion": "Fehlende Werte abfangen.",
        }
    ]
    body, ok = review.render(plan, evidence(), reports, "https://example.test/run", "owner/repo")
    assert not ok
    assert "<script>" not in body and "@everyone" not in body
    assert "/blob/" + "a" * 40 + "/src/realestate/tax.py#L12" in body
    plan["files"][0]["status"] = "removed"
    deleted_body, _ = review.render(plan, evidence(), reports, "", "owner/repo")
    assert "/blob/" + "b" * 40 + "/src/realestate/tax.py#L12" in deleted_body
    reports["code-reviewer"]["report"]["findings"][0]["path"] = "nicht-im-diff.py"
    assert not review.render(plan, evidence(), reports, "", "owner/repo")[1]


def fake_pr(plan):
    return {
        "state": "open",
        "draft": False,
        "labels": [],
        "changed_files": 1,
        "head": {"sha": plan["head_sha"], "repo": {"full_name": "owner/repo"}},
        "base": {"sha": plan["base_sha"]},
        "user": {"type": "User"},
    }


@pytest.mark.parametrize("kind", ["normal", "fork", "draft", "bot", "anderes-label", "manual"])
def test_vorbereitung_und_zugangsdaten(monkeypatch, tmp_path, plan, kind):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch" if kind == "manual" else "pull_request")
    monkeypatch.setenv("PR_NUMBER", "123")
    monkeypatch.setenv("HAS_CLAUDE_CREDENTIALS", "false")
    event = {"pull_request": {"number": 123}, "action": "synchronize"}
    pr = fake_pr(plan)
    if kind == "fork":
        pr["head"]["repo"]["full_name"] = "fremd/repo"
    if kind in ("draft", "manual"):
        pr["draft"] = True
    if kind == "bot":
        pr["user"]["type"] = "Bot"
    if kind == "anderes-label":
        event.update(action="labeled", label={"name": "dokumentation"})
    event_path = tmp_path / "event.json"
    event_path.write_text(json.dumps(event), encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_path))
    monkeypatch.setattr(review, "github", lambda *args: pr)
    monkeypatch.setattr(review, "pages", lambda resource: plan["files"])
    review.prepare()
    result = review.read_json(review.OUT / "plan.json")
    assert result["required"] == (kind in ("normal", "manual"))
    assert not result["can_run"]  # Keine Zugangsdaten: niemals einen erfolgreichen KI-Lauf vortäuschen.


def test_unvollstaendige_dateiliste_bricht_ab(monkeypatch, tmp_path, plan):
    monkeypatch.chdir(tmp_path)
    event = tmp_path / "event.json"
    event.write_text('{"pull_request":{"number":123}}', encoding="utf-8")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setattr(review, "github", lambda *args: fake_pr(plan))
    monkeypatch.setattr(review, "pages", lambda resource: [])
    with pytest.raises(RuntimeError, match="Dateiliste"):
        review.prepare()


def test_abgebrochene_pruefungen_bleiben_sichtbar(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    results = iter(
        [
            subprocess.CompletedProcess([], 1, "Fehler", ""),
            FileNotFoundError(),
            subprocess.TimeoutExpired([], 1),
            subprocess.CompletedProcess([], 0, "bestanden", ""),
        ]
    )

    def run(*args, **kwargs):
        result = next(results)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(review.subprocess, "run", run)
    review.checks()
    saved = review.read_json(review.OUT / "checks" / "checks.json")
    assert [item["exit_code"] for item in saved["checks"]] == [1, 1, 1, 0]
    assert len(list((review.OUT / "checks").glob("*.log"))) == 4


def test_save_verlangt_erfolgreichen_lauf_und_gueltigen_bericht(monkeypatch, tmp_path, plan):
    monkeypatch.chdir(tmp_path)
    review.write_json(review.OUT / "plan.json", plan)
    monkeypatch.setenv("CLAUDE_OUTCOME", "failure")
    monkeypatch.setenv("CLAUDE_CONCLUSION", "failure")
    monkeypatch.setenv("CLAUDE_STRUCTURED_OUTPUT", json.dumps(valid_report()))
    review.save("test-agent")
    assert review.read_json(review.OUT / "reports" / "test-agent.json")["status"] == "error"
    monkeypatch.setenv("CLAUDE_OUTCOME", "success")
    monkeypatch.setenv("CLAUDE_CONCLUSION", "success")
    review.save("test-agent")
    assert review.read_json(review.OUT / "reports" / "test-agent.json")["status"] == "success"
    monkeypatch.setenv("CLAUDE_STRUCTURED_OUTPUT", "{}")
    review.save("test-agent")
    assert review.read_json(review.OUT / "reports" / "test-agent.json")["status"] == "error"


def test_bericht_aktualisiert_eigenen_kommentar_und_ignoriert_alten_stand(monkeypatch, tmp_path, plan):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_RUN_ID", "456")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary.md"))
    review.write_json(review.OUT / "plan.json", plan)
    review.write_json(review.OUT / "checks" / "checks.json", evidence())
    for agent, record in records().items():
        review.write_json(review.OUT / "reports" / f"{agent}.json", record)
    writes = []
    pr = fake_pr(plan)

    def api(method, resource, payload=None):
        if method == "GET":
            return pr
        writes.append((method, resource, payload))

    monkeypatch.setattr(review, "github", api)
    monkeypatch.setattr(
        review,
        "pages",
        lambda _: [
            {"id": 8, "body": review.MARKER, "user": {"login": "anderer-nutzer"}},
            {"id": 9, "body": review.MARKER, "user": {"login": "github-actions[bot]"}},
        ],
    )
    assert review.report()
    assert writes[0][:2] == ("PATCH", "issues/comments/9")
    assert "code-reviewer" in writes[0][2]["body"]
    writes.clear()
    pr["head"]["sha"] = "c" * 40
    assert review.report()
    assert not writes


def test_agenten_skills_und_workflow_sind_verbunden():
    workflow = yaml.load(
        (ROOT / ".github/workflows/agent-review.yml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader
    )
    assert "pull_request" in workflow["on"] and "workflow_dispatch" in workflow["on"]
    assert workflow["concurrency"]["cancel-in-progress"] == "true"
    job = workflow["jobs"]["agents"]
    assert tuple(job["strategy"]["matrix"]["agent"]) == review.AGENTS
    assert job["permissions"]["contents"] == "read"
    action = next(s for s in job["steps"] if s.get("id") == "claude")
    assert '--tools "Read,Glob,Grep"' in action["with"]["claude_args"]
    assert "--json-schema" in action["with"]["claude_args"]
    for name in review.AGENTS:
        text = (ROOT / f".claude/agents/{name}.md").read_text(encoding="utf-8")
        config = yaml.safe_load(text.split("---", 2)[1])
        assert config["name"] == name
        for skill in config["skills"]:
            path = ROOT / f".claude/skills/{skill}/SKILL.md"
            metadata = yaml.safe_load(path.read_text(encoding="utf-8").split("---", 2)[1])
            assert metadata["name"] == skill and metadata["description"]
