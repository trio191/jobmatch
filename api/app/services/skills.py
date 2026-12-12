"""Skill taxonomy and fast skill extraction from free text.

Every skill has one display name and a list of aliases. Text is scanned once
with a single compiled regex, so extracting skills from thousands of job
descriptions stays cheap (no LLM needed).
"""

import re
from functools import lru_cache

# Display name -> aliases (lowercase). The display name itself is always an alias.
SKILLS: dict[str, list[str]] = {
    # Languages
    "Python": ["python3"],
    "JavaScript": ["js", "es6", "ecmascript"],
    "TypeScript": ["ts"],
    "Java": [],
    "Kotlin": [],
    "Swift": ["swiftui"],
    "Objective-C": ["objective c"],
    "C++": ["cpp"],
    "C#": ["c sharp", "csharp"],
    "Go": ["golang"],
    "Rust": [],
    "Ruby": [],
    "PHP": [],
    "Scala": [],
    "Elixir": [],
    "Dart": [],
    "R": ["r programming", "rstudio"],
    "MATLAB": [],
    "Solidity": [],
    "Bash": ["shell scripting", "shell script"],
    "SQL": ["t-sql", "pl/sql", "plsql"],
    "HTML": ["html5"],
    "CSS": ["css3"],
    # Frontend
    "React": ["react.js", "reactjs", "react js"],
    "Next.js": ["nextjs", "next js"],
    "Vue.js": ["vue", "vuejs", "vue js", "nuxt", "nuxt.js"],
    "Angular": ["angularjs", "angular.js"],
    "Svelte": ["sveltekit"],
    "Redux": ["redux toolkit"],
    "Tailwind CSS": ["tailwind", "tailwindcss"],
    "Bootstrap": [],
    "Sass": ["scss"],
    "jQuery": [],
    "Three.js": ["threejs", "three js", "webgl"],
    "React Native": ["react-native"],
    "Flutter": [],
    "Electron": [],
    "Webpack": ["vite"],
    # Backend
    "Node.js": ["node", "nodejs", "node js"],
    "Express.js": ["express", "expressjs"],
    "NestJS": ["nest.js", "nestjs"],
    "Django": [],
    "Flask": [],
    "FastAPI": [],
    "Spring Boot": ["spring", "spring framework"],
    "Laravel": [],
    "Symfony": [],
    "Ruby on Rails": ["rails", "ror"],
    "ASP.NET": ["asp.net core", ".net core", "dotnet"],
    ".NET": [".net framework"],
    "GraphQL": ["apollo"],
    "REST APIs": ["rest api", "restful", "rest apis", "restful api", "restful apis"],
    "gRPC": [],
    "Microservices": ["microservice", "micro-services"],
    "WebSockets": ["websocket", "socket.io"],
    "WordPress": ["wordpress", "woocommerce"],
    "Shopify": ["liquid"],
    # Data / databases
    "PostgreSQL": ["postgres", "postgresql", "psql"],
    "MySQL": ["mariadb"],
    "MongoDB": ["mongo", "mongoose"],
    "Redis": [],
    "Elasticsearch": ["elastic search", "opensearch"],
    "SQLite": [],
    "DynamoDB": [],
    "Firebase": ["firestore"],
    "Supabase": [],
    "Snowflake": [],
    "BigQuery": [],
    "Kafka": ["apache kafka"],
    "RabbitMQ": [],
    "Celery": [],
    "Prisma": [],
    "SQLAlchemy": [],
    "Pandas": [],
    "NumPy": ["numpy"],
    "Apache Spark": ["spark", "pyspark"],
    "Airflow": ["apache airflow"],
    "dbt": [],
    "ETL": ["elt", "data pipelines", "data pipeline"],
    "Data Analysis": ["data analytics", "data analyst"],
    "Power BI": ["powerbi"],
    "Tableau": [],
    "Looker": ["looker studio", "google data studio"],
    "Excel": ["microsoft excel", "ms excel", "spreadsheets", "google sheets"],
    "Statistics": ["statistical analysis"],
    # AI / ML
    "Machine Learning": ["ml", "machine-learning"],
    "Deep Learning": [],
    "NLP": ["natural language processing"],
    "Computer Vision": ["opencv"],
    "TensorFlow": ["keras"],
    "PyTorch": ["torch"],
    "scikit-learn": ["sklearn", "scikit learn"],
    "LLMs": ["llm", "large language models", "large language model", "gpt", "openai", "claude", "anthropic", "gemini", "llama"],
    "Generative AI": ["genai", "gen ai", "generative ai"],
    "Prompt Engineering": ["prompt engineer", "prompting"],
    "RAG": ["retrieval augmented generation", "retrieval-augmented generation"],
    "LangChain": ["langgraph"],
    "LlamaIndex": [],
    "Vector Databases": ["vector database", "vector db", "pinecone", "weaviate", "qdrant", "chroma", "pgvector", "milvus"],
    "AI Agents": ["ai agent", "agentic", "autonomous agents"],
    "Hugging Face": ["huggingface", "transformers"],
    "MLOps": [],
    "Fine-tuning": ["fine tuning", "finetuning", "lora", "qlora"],
    "AI Automation": ["n8n", "zapier", "make.com", "workflow automation"],
    # Cloud / DevOps
    "AWS": ["amazon web services", "ec2", "s3", "lambda", "aws lambda"],
    "Google Cloud": ["gcp", "google cloud platform"],
    "Azure": ["microsoft azure"],
    "Docker": ["containers", "containerization"],
    "Kubernetes": ["k8s", "eks", "gke", "aks"],
    "Terraform": ["infrastructure as code", "iac"],
    "Ansible": [],
    "CI/CD": ["ci / cd", "continuous integration", "continuous delivery", "continuous deployment"],
    "GitHub Actions": [],
    "Jenkins": [],
    "Linux": ["unix", "ubuntu"],
    "Nginx": [],
    "Vercel": [],
    "Serverless": [],
    "Git": ["github", "gitlab", "bitbucket"],
    "Monitoring": ["datadog", "prometheus", "grafana", "new relic", "sentry"],
    # Quality / security
    "Testing": ["unit testing", "test automation", "automated testing", "tdd"],
    "Jest": [],
    "Cypress": [],
    "Playwright": [],
    "Selenium": [],
    "Pytest": [],
    "QA": ["quality assurance", "manual testing"],
    "Cybersecurity": ["security engineering", "information security", "infosec", "appsec"],
    "Penetration Testing": ["pentesting", "pen testing"],
    "OAuth": ["oauth2", "openid connect", "jwt", "sso"],
    # Mobile
    "iOS": [],
    "Android": [],
    # Design
    "Figma": [],
    "UI/UX Design": ["ui/ux", "ux design", "ui design", "user experience", "user interface design", "product design"],
    "Adobe Photoshop": ["photoshop"],
    "Adobe Illustrator": ["illustrator"],
    "Graphic Design": ["graphic designer"],
    "Canva": [],
    "Video Editing": ["video editor", "premiere pro", "adobe premiere", "final cut", "davinci resolve", "capcut"],
    "After Effects": ["motion graphics"],
    "Blender": ["3d modeling"],
    # Marketing / growth
    "SEO": ["search engine optimization", "on-page seo", "technical seo"],
    "SEM": ["search engine marketing", "ppc", "pay per click"],
    "Google Ads": ["adwords", "google adwords"],
    "Meta Ads": ["facebook ads", "instagram ads", "meta ads manager"],
    "Google Analytics": ["ga4", "google tag manager"],
    "Content Marketing": ["content strategy", "content creation", "content writer", "content writing"],
    "Copywriting": ["copywriter"],
    "Social Media Marketing": ["social media", "smm", "social media management", "tiktok", "instagram"],
    "Email Marketing": ["mailchimp", "klaviyo", "email campaigns"],
    "Marketing Automation": ["marketo", "pardot"],
    "HubSpot": [],
    "Salesforce": ["sfdc"],
    "CRM": ["customer relationship management"],
    "Lead Generation": ["lead gen", "demand generation", "outbound", "cold email", "cold outreach"],
    "Growth Marketing": ["growth hacking", "growth marketer"],
    "Go-To-Market": ["gtm", "gtm strategy", "go to market", "go-to-market strategy", "gtm engineer"],
    "Performance Marketing": ["paid media", "paid social", "paid acquisition"],
    "Conversion Rate Optimization": ["cro", "a/b testing", "ab testing"],
    "Affiliate Marketing": [],
    "Product Marketing": [],
    "Brand Strategy": ["branding"],
    "Public Relations": ["pr"],
    # Business / product
    "Product Management": ["product manager", "product owner"],
    "Project Management": ["project manager", "pmp"],
    "Agile": ["agile methodologies"],
    "Scrum": ["scrum master"],
    "Jira": ["confluence"],
    "Business Analysis": ["business analyst"],
    "Sales": ["b2b sales", "saas sales", "account executive", "inside sales"],
    "Business Development": ["bizdev", "biz dev"],
    "Customer Success": ["account management", "account manager"],
    "Customer Support": ["customer service", "technical support", "help desk", "zendesk", "intercom"],
    "Recruiting": ["talent acquisition", "recruiter", "sourcing"],
    "Accounting": ["bookkeeping", "quickbooks", "xero"],
    "Financial Analysis": ["financial modeling", "fp&a"],
    "People Management": ["team leadership", "people manager", "managing a team"],
    "Technical Writing": ["documentation", "technical writer"],
    # Web3
    "Blockchain": ["web3", "smart contracts", "ethereum"],
}

_BOUNDARY_BEFORE = r"(?<![a-z0-9+#.])"
_BOUNDARY_AFTER = r"(?![a-z0-9+#])"

# Aliases that are too ambiguous as plain words; they only count if cased or in context
_AMBIGUOUS = {"go", "r", "node", "spring", "express", "rails", "ml", "pr", "ts", "js", "gtm", "spark", "torch",
              "lambda", "s3", "liquid", "claude", "gemini", "llama", "outbound", "sourcing", "containers", "social media",
              "instagram", "tiktok", "documentation", "transformers", "chroma", "branding", "prompting", "excel",
              "sales", "recruiter", "product manager", "project manager", "business analyst", "data analyst",
              "content creation", "account manager", "customer service", "dotnet", "product design"}


def _norm(s: str) -> str:
    return s.strip().lower()


@lru_cache
def _alias_map() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for display, aliases in SKILLS.items():
        for alias in [display, *aliases]:
            mapping.setdefault(_norm(alias), display)
    return mapping


@lru_cache
def _pattern() -> re.Pattern:
    aliases = sorted(_alias_map().keys(), key=len, reverse=True)
    parts = []
    for a in aliases:
        if a in _AMBIGUOUS:
            continue
        parts.append(re.escape(a))
    return re.compile(_BOUNDARY_BEFORE + "(" + "|".join(parts) + ")" + _BOUNDARY_AFTER)


# Ambiguous words that still count when they appear in clear phrases
_CONTEXT_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b(?:golang|go\s+(?:developer|engineer|programming|language|lang))\b|\bgo\s*/\s*golang\b|(?:^|[\s,(/])go(?=\s*[,/)]\s*(?:python|java|rust|node|kotlin|ruby|c\+\+|typescript))"), "Go"),
    (re.compile(r"\bnode(?:\.js|js)?\s+(?:developer|engineer|backend|apis?)\b|\bnode\s*/\s*(?:express|typescript)\b"), "Node.js"),
    (re.compile(r"\bspring\s+(?:boot|framework|mvc)\b"), "Spring Boot"),
    (re.compile(r"\bexpress(?:\.js|js)\b|\bnode\s*/\s*express\b|\bexpress\s+(?:framework|server)\b"), "Express.js"),
    (re.compile(r"\b(?:ruby on rails|rails\s+(?:developer|engineer|api))\b"), "Ruby on Rails"),
    (re.compile(r"\b(?:ml engineer|ml models?|ml ops|ml pipelines?|ai\s*/\s*ml|ml\s*/\s*ai)\b"), "Machine Learning"),
    (re.compile(r"\baws lambda\b|\bamazon s3\b"), "AWS"),
    (re.compile(r"\bprompt(?:ing)? (?:design|engineering)\b"), "Prompt Engineering"),
    (re.compile(r"\bsocial media (?:marketing|manager|management|strategy|ads|campaigns)\b"), "Social Media Marketing"),
    (re.compile(r"\b(?:r programming|in r\b|r\s*/\s*python|python\s*/\s*r\b|python or r\b|python and r\b)"), "R"),
    (re.compile(r"\bapache spark\b|\bpyspark\b"), "Apache Spark"),
    (re.compile(r"\bgoogle tag manager\b"), "Google Analytics"),
    (re.compile(r"\b(?:advanced|proficient in|proficiency in|knowledge of|experience with|strong)\s+excel\b|\bexcel\s*(?:,|/|and)\s*(?:google sheets|powerpoint|word|sql|power bi)\b|\bexcel (?:skills|formulas|spreadsheets|vba|models?)\b"), "Excel"),
    (re.compile(r"\bsales (?:experience|role|representative|development|quota|targets|cycle|pipeline|skills)\b|\b(?:closing|selling) (?:deals|skills)\b"), "Sales"),
    (re.compile(r"\bhugging ?face transformers\b"), "Hugging Face"),
]


@lru_cache
def _loose_pattern() -> re.Pattern:
    aliases = sorted(_alias_map().keys(), key=len, reverse=True)
    return re.compile(_BOUNDARY_BEFORE + "(" + "|".join(re.escape(a) for a in aliases) + ")" + _BOUNDARY_AFTER)


def extract_skills(text: str, limit: int = 40, strict: bool = True) -> list[str]:
    """Return display names of skills found in text, in order of first appearance.

    strict=True skips ambiguous words ("go", "excel", "sales"...) unless they appear in a clear
    phrase; use strict=False for short clean text such as job titles, tags or a user's skill list.
    """
    if not text:
        return []
    low = text.lower()
    amap = _alias_map()
    seen: dict[str, int] = {}
    pattern = _pattern() if strict else _loose_pattern()
    for m in pattern.finditer(low):
        display = amap.get(m.group(1))
        if display and display not in seen:
            seen[display] = m.start()
    for pat, display in _CONTEXT_PATTERNS:
        if display not in seen:
            m = pat.search(low)
            if m:
                seen[display] = m.start()
    ordered = sorted(seen.items(), key=lambda kv: kv[1])
    return [d for d, _ in ordered][:limit]


def canonicalize(skill: str) -> str:
    """Map a user-typed skill to its display name when known, else tidy it up."""
    s = _norm(skill)
    if not s:
        return ""
    known = _alias_map().get(s)
    if known:
        return known
    found = extract_skills(skill, limit=1, strict=False)
    if found and len(s) <= len(found[0]) + 4:
        return found[0]
    return skill.strip()[:60]


def canonicalize_list(skills: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for s in skills:
        c = canonicalize(s)
        if c and c.lower() not in seen:
            seen.add(c.lower())
            out.append(c)
    return out


def suggest(prefix: str, limit: int = 10) -> list[str]:
    p = _norm(prefix)
    if not p:
        return []
    starts = [d for d in SKILLS if d.lower().startswith(p)]
    contains = [d for d in SKILLS if d not in starts and any(w.startswith(p) for w in re.split(r"[\s/.\-]+", d.lower()))]
    alias_hits = []
    for alias, d in _alias_map().items():
        if alias.startswith(p) and d not in starts and d not in contains and d not in alias_hits:
            alias_hits.append(d)
    return (starts + contains + alias_hits)[:limit]
