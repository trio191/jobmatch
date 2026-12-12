PROFILE = {
    "headline": "Full Stack Developer | AI Integration",
    "summary": "Builds web apps and AI automations.",
    "desired_titles": ["Full Stack Developer", "AI Engineer"],
    "skills": ["python", "fastapi", "nextjs", "react", "llm", "prompt engineering"],
    "years_experience": 3,
    "location": "Islamabad",
    "country": "Pakistan",
    "remote_only": True,
    "job_types": ["full_time"],
    "min_salary": None,
}

CV = b"""Razi ur Rehman
Full Stack Developer
Islamabad, Pakistan | razi@example.com
EXPERIENCE
Meta Edge Solution - Developer, Jan 2023 - Dec 2023
DevSpire Digital - Full Stack Developer, 2024 - Present
Built Next.js and FastAPI apps, PostgreSQL, Docker, LLM integrations with Groq, RAG.
EDUCATION
BSCS, Arid University 2022 - 2026
"""


def test_auth_flow(client, auth_headers):
    r = client.get("/api/auth/me", headers=auth_headers)
    assert r.status_code == 200 and r.json()["email"] == "razi@example.com"
    assert client.post("/api/auth/login", json={"email": "razi@example.com", "password": "wrong-pass"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "RAZI@example.com", "password": "secret123"}).status_code == 200
    assert client.get("/api/matches").status_code == 401


def test_matches_need_profile(client):
    r = client.post("/api/auth/signup", json={"name": "New", "email": "new@example.com", "password": "secret123"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    body = client.get("/api/matches", headers=h).json()
    assert body["profile_ready"] is False and body["total_active_jobs"] == 28


def test_cv_upload(client, auth_headers):
    r = client.post("/api/profile/cv", headers=auth_headers, files={"file": ("cv.txt", CV, "text/plain")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["parsed_with"] == "rules"
    assert "Next.js" in d["skills"] and "FastAPI" in d["skills"]
    assert d["years_experience"] >= 3
    assert d["country"].lower() == "pakistan"
    assert d["headline"] == "Full Stack Developer"
    bad = client.post("/api/profile/cv", headers=auth_headers, files={"file": ("cv.exe", b"xx", "application/octet-stream")})
    assert bad.status_code == 422


def test_profile_and_matches(client, auth_headers):
    r = client.put("/api/profile", headers=auth_headers, json=PROFILE)
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["skills"][:3] == ["Python", "FastAPI", "Next.js"] and p["has_cv"] is True and p["completeness"] == 100

    m = client.get("/api/matches?size=5", headers=auth_headers).json()
    assert m["profile_ready"] and m["total"] > 0 and len(m["items"]) == 5
    scores = [i["score"] for i in m["items"]]
    assert scores == sorted(scores, reverse=True)
    top = m["items"][0]
    assert top["breakdown"]["skills"] >= 0 and top["job"]["url"].startswith("http")

    remote_only = client.get("/api/matches?remote=false", headers=auth_headers).json()
    assert all(not i["job"]["remote"] for i in remote_only["items"])


def test_detail_status_insights_stats(client, auth_headers):
    first = client.get("/api/matches?size=1", headers=auth_headers).json()["items"][0]
    jid = first["job"]["id"]
    d = client.get(f"/api/jobs/{jid}", headers=auth_headers).json()
    assert d["insight_source"] == "rules" and d["insight"] and d["description"]

    assert client.post(f"/api/jobs/{jid}/status", headers=auth_headers, json={"status": "saved"}).json()["status"] == "saved"
    saved = client.get("/api/matches?status=saved", headers=auth_headers).json()
    assert [i["job"]["id"] for i in saved["items"]] == [jid] and saved["items"][0]["status"] == "saved"

    client.post(f"/api/jobs/{jid}/status", headers=auth_headers, json={"status": "hidden"})
    ids = [i["job"]["id"] for i in client.get("/api/matches?size=100", headers=auth_headers).json()["items"]]
    assert jid not in ids
    client.post(f"/api/jobs/{jid}/status", headers=auth_headers, json={"status": "none"})

    ins = client.get("/api/matches/insights", headers=auth_headers).json()
    assert len(ins) == 5 and all(i["insight"] for i in ins)

    st = client.get("/api/stats", headers=auth_headers).json()
    assert st["total_active"] == 28 and st["embedding_backend"] == "hash" and st["llm_enabled"] is False

    assert client.get("/api/skills/suggest?q=rea").json()[0] == "React"
    assert client.post("/api/admin/ingest?sample=true", headers=auth_headers).status_code == 202
