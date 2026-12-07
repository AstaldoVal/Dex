import os
os.environ["EVALS_AI_MODE"] = "offline"

from fastapi.testclient import TestClient

import app as stand
from evalkit import store


def client_as(c, user):
    c.cookies.set("user", user)
    return c


def test_demo_flow(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB", tmp_path / "t.db")
    store.reset()
    c = TestClient(stand.app)
    assert c.get("/").status_code == 200
    client_as(c, "Katie Weigel")
    r = c.post("/new", data={"text": (stand.ROOT / "seed/demo_prompt.txt").read_text()})
    assert r.status_code == 200 and "Валиден" in r.text
    import yaml, re, html
    draft = html.unescape(re.search(r'name="case_yaml" rows="26">(.*?)</textarea>', r.text, re.S).group(1))
    cid = yaml.safe_load(draft)["id"]
    c.post("/save", data={"case_yaml": draft}, follow_redirects=False)
    c.post(f"/case/{cid}/submit", follow_redirects=False)
    # author cannot approve own case
    r = c.post(f"/case/{cid}/approve", follow_redirects=False)
    assert "msg=" in r.headers["location"]
    client_as(c, "Alexey Mykhaliov")
    r = c.post(f"/case/{cid}/approve", follow_redirects=False)
    assert "msg=" not in r.headers["location"]
    c.post("/run", data={"build": "26.15"})
    r = c.get("/run?build=26.15")
    assert "6 из 7 PASS" in r.text
    c.post("/run", data={"build": "26.16"})
    assert "7 из 7 PASS" in c.get("/run").text
    assert c.get("/coverage").status_code == 200
    assert c.get(f"/case/{cid}").status_code == 200
