from app.ingest.pipeline import enrich
from app.ingest.sources import parse_arbeitnow, parse_jobicy, parse_remoteok, parse_remotive


def test_remotive():
    data = {"jobs": [{"id": 1, "url": "https://remotive.com/x", "title": "Python Dev", "company_name": "Acme",
                      "category": "Software Development", "tags": ["python"], "job_type": "full_time",
                      "publication_date": "2026-12-10T10:00:00", "candidate_required_location": "Worldwide",
                      "salary": "$60k - $80k", "description": "<p>Python and FastAPI</p>"}]}
    [j] = parse_remotive(data)
    assert j["external_id"] == "1" and j["job_type"] == "full_time" and j["salary_min"] == 60000
    e = enrich(j)
    assert e["region"] == "worldwide" and "FastAPI" in e["skills"]


def test_arbeitnow():
    data = {"data": [{"slug": "dev-berlin-1", "company_name": "B GmbH", "title": "Frontend Developer",
                      "description": "<p>React</p>", "remote": False, "url": "https://arbeitnow.com/1",
                      "tags": [], "job_types": ["full time"], "location": "Berlin", "created_at": 1797036918}],
            "links": {"next": None}}
    [j] = parse_arbeitnow(data)
    assert j["remote"] is False and j["location"] == "Berlin"
    assert enrich(j)["region"] == "europe"


def test_remoteok_skips_legal_notice():
    data = [{"last_updated": 1, "legal": "terms"},
            {"id": "99", "position": "Go Engineer", "company": "R", "tags": ["golang"], "description": "x",
             "location": "UK Only", "url": "https://remoteok.com/99", "date": "2026-12-10T17:20:04+00:00",
             "salary_min": 0, "salary_max": 0}]
    [j] = parse_remoteok(data)
    assert j["external_id"] == "99" and j["salary_min"] is None
    assert enrich(j)["region"] == "uk"


def test_jobicy():
    data = {"jobs": [{"id": 5, "url": "https://jobicy.com/5", "jobTitle": "Account Manager", "companyName": "S",
                      "jobIndustry": ["Customer Support & Success"], "jobType": ["Full-Time"], "jobGeo": "USA",
                      "jobLevel": "Any", "jobDescription": "<p>HubSpot</p>", "pubDate": "2026-12-12T09:31:32+00:00",
                      "salaryMin": 50000, "salaryMax": 70000, "salaryCurrency": "USD", "salaryPeriod": "yearly"}]}
    [j] = parse_jobicy(data)
    assert j["job_type"] == "full_time" and j["salary_max"] == 70000
    assert enrich(j)["region"] == "americas"
