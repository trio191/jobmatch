from app.services.skills import canonicalize_list, extract_skills
from app.services.text import (
    detect_level,
    detect_min_years,
    detect_regions,
    html_to_text,
    parse_salary_text,
    region_of_country,
)


def test_extract_skills_basic():
    text = "We use React, Next.js, Node.js and PostgreSQL. Experience with LLMs and RAG is a plus."
    skills = extract_skills(text)
    for s in ["React", "Next.js", "Node.js", "PostgreSQL", "LLMs", "RAG"]:
        assert s in skills


def test_ambiguous_words_need_context():
    assert "Excel" not in extract_skills("You will excel at teamwork.")
    assert "Sales" not in extract_skills("Work closely with our sales team.")
    assert "Go" not in extract_skills("Ready to go the extra mile.")
    assert "Go" in extract_skills("Backend in Go, Python or Rust.")
    assert extract_skills("Go Developer", strict=False) == ["Go"]


def test_canonicalize():
    assert canonicalize_list(["reactjs", "React", "next js", "Kubeflow"]) == ["React", "Next.js", "Kubeflow"]


def test_regions():
    assert detect_regions("Worldwide") == {"worldwide"}
    assert detect_regions("Remote - USA") == {"americas"}
    assert "europe" in detect_regions("Remote - EMEA")
    assert region_of_country("Pakistan") == "asia"
    assert region_of_country("Lahore") == "asia"


def test_level_and_years():
    assert detect_level("Senior Backend Engineer") == "senior"
    assert detect_level("Junior Frontend Developer") == "junior"
    assert detect_level("Staff Engineer") == "lead"
    assert detect_min_years("You have 4+ years of experience with Python") == 4
    assert detect_min_years("Minimum 3 years in a similar role") == 3
    assert detect_min_years("Founded 20 years ago") is None


def test_salary_and_html():
    assert parse_salary_text("$80k - $120k") == (80000, 120000)
    assert parse_salary_text("negotiable") == (None, None)
    t = html_to_text("<p>Hello &amp; welcome</p><ul><li>One</li><li>Two</li></ul><script>x()</script>")
    assert "Hello & welcome" in t and "• One" in t and "x()" not in t
