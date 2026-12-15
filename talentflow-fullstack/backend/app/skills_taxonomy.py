"""Skill normalization and relatedness used by resume extraction and job matching.

Exact skill names rarely line up between resumes and job posts ("JS" vs "JavaScript",
"ReactJS" vs "React"). This module maps common aliases to one canonical key and
gives partial credit for closely related skills, so matching reflects real ability
rather than spelling.
"""

import re
from collections.abc import Iterable

# canonical key -> aliases (all lower case). The canonical key itself is also an alias.
ALIASES: dict[str, set[str]] = {
    "javascript": {"js", "ecmascript", "es6", "es2015", "vanilla js"},
    "typescript": {"ts"},
    "react": {"reactjs", "react.js", "react js"},
    "react native": {"react-native"},
    "angular": {"angularjs", "angular.js", "angular 2+"},
    "vue": {"vuejs", "vue.js", "vue js"},
    "next.js": {"nextjs", "next js"},
    "node.js": {"node", "nodejs", "node js"},
    "express": {"express.js", "expressjs"},
    "python": {"python3", "python 3"},
    "django": {"django rest framework", "drf"},
    "fastapi": {"fast api"},
    "flask": set(),
    "java": {"java 8", "java 11", "java 17", "core java"},
    "spring boot": {"springboot", "spring"},
    "c#": {"c sharp", "csharp"},
    ".net": {"dotnet", ".net core", "asp.net", "asp.net core", "dot net"},
    "c++": {"cpp"},
    "go": {"golang"},
    "kotlin": set(),
    "swift": set(),
    "php": set(),
    "laravel": set(),
    "ruby": set(),
    "ruby on rails": {"rails", "ror"},
    "rust": set(),
    "sql": {"structured query language", "t-sql", "tsql", "pl/sql", "plsql"},
    "postgresql": {"postgres", "psql"},
    "mysql": {"my sql"},
    "sql server": {"mssql", "ms sql", "microsoft sql server"},
    "oracle database": {"oracle db", "oracle"},
    "mongodb": {"mongo"},
    "redis": set(),
    "aws": {"amazon web services"},
    "azure": {"microsoft azure", "ms azure"},
    "gcp": {"google cloud", "google cloud platform"},
    "docker": {"containers", "containerization"},
    "kubernetes": {"k8s", "aks", "eks", "gke"},
    "terraform": {"iac", "infrastructure as code"},
    "ci/cd": {"cicd", "ci cd", "continuous integration", "continuous delivery", "continuous deployment"},
    "jenkins": set(),
    "github actions": set(),
    "azure devops": {"ado", "vsts"},
    "git": {"github", "gitlab", "bitbucket"},
    "linux": {"unix", "ubuntu", "rhel"},
    "machine learning": {"ml"},
    "deep learning": {"dl", "neural networks"},
    "artificial intelligence": {"ai"},
    "natural language processing": {"nlp"},
    "data science": set(),
    "data analysis": {"data analytics", "analytics"},
    "power bi": {"powerbi"},
    "tableau": set(),
    "excel": {"ms excel", "microsoft excel", "advanced excel"},
    "pandas": set(),
    "tensorflow": set(),
    "pytorch": {"torch"},
    "html": {"html5"},
    "css": {"css3"},
    "sass": {"scss"},
    "tailwind css": {"tailwind", "tailwindcss"},
    "graphql": set(),
    "rest api": {"rest", "restful", "restful api", "rest apis", "restful apis", "web api"},
    "microservices": {"microservice", "micro services"},
    "agile": {"scrum", "kanban"},
    "project management": {"pmp", "program management"},
    "product management": set(),
    "ui/ux design": {"ui design", "ux design", "ui/ux", "ux", "user experience"},
    "figma": set(),
    "selenium": set(),
    "testing": {"qa", "quality assurance", "software testing", "test automation"},
    "communication": {"communication skills"},
    "leadership": {"team leadership", "people management"},
    "salesforce": {"sfdc"},
    "sap": set(),
}

# canonical key -> related canonical keys earning partial credit.
RELATED: dict[str, set[str]] = {
    "javascript": {"typescript"},
    "react": {"vue", "angular", "next.js", "react native"},
    "vue": {"react", "angular"},
    "angular": {"react", "vue"},
    "next.js": {"react"},
    "react native": {"react"},
    "node.js": {"express"},
    "django": {"flask", "fastapi"},
    "flask": {"django", "fastapi"},
    "fastapi": {"django", "flask"},
    "java": {"kotlin", "c#"},
    "kotlin": {"java"},
    "c#": {"java", ".net"},
    ".net": {"c#"},
    "spring boot": {"java"},
    "sql": {"postgresql", "mysql", "sql server", "oracle database"},
    "postgresql": {"mysql", "sql server", "sql"},
    "mysql": {"postgresql", "sql server", "sql"},
    "sql server": {"postgresql", "mysql", "sql"},
    "oracle database": {"postgresql", "sql server", "sql"},
    "aws": {"azure", "gcp"},
    "azure": {"aws", "gcp"},
    "gcp": {"aws", "azure"},
    "docker": {"kubernetes"},
    "kubernetes": {"docker"},
    "jenkins": {"github actions", "azure devops", "ci/cd"},
    "github actions": {"jenkins", "azure devops", "ci/cd"},
    "azure devops": {"jenkins", "github actions", "ci/cd"},
    "ci/cd": {"jenkins", "github actions", "azure devops"},
    "machine learning": {"deep learning", "data science", "artificial intelligence"},
    "deep learning": {"machine learning", "tensorflow", "pytorch"},
    "tensorflow": {"pytorch"},
    "pytorch": {"tensorflow"},
    "data science": {"machine learning", "data analysis"},
    "data analysis": {"data science", "power bi", "tableau", "excel"},
    "power bi": {"tableau"},
    "tableau": {"power bi"},
    "css": {"sass", "tailwind css"},
    "sass": {"css"},
    "tailwind css": {"css"},
    "ruby on rails": {"ruby"},
    "laravel": {"php"},
    "selenium": {"testing"},
    "figma": {"ui/ux design"},
    "ui/ux design": {"figma"},
    "project management": {"agile", "product management"},
    "product management": {"project management"},
}

# canonical key -> skills that someone with this skill almost certainly has too.
# Used to infer skills a resume implies without naming them ("Next.js" implies React and JavaScript).
IMPLIES: dict[str, set[str]] = {
    "typescript": {"javascript"},
    "react": {"javascript", "html", "css"},
    "react native": {"react", "javascript"},
    "next.js": {"react", "javascript"},
    "vue": {"javascript", "html", "css"},
    "angular": {"typescript", "javascript", "html", "css"},
    "node.js": {"javascript"},
    "express": {"node.js", "javascript", "rest api"},
    "django": {"python", "sql"},
    "flask": {"python"},
    "fastapi": {"python", "rest api"},
    "pandas": {"python"},
    "tensorflow": {"python", "machine learning"},
    "pytorch": {"python", "machine learning"},
    "deep learning": {"machine learning"},
    "spring boot": {"java", "rest api"},
    "kotlin": {"java"},
    ".net": {"c#"},
    "laravel": {"php"},
    "ruby on rails": {"ruby"},
    "postgresql": {"sql"},
    "mysql": {"sql"},
    "sql server": {"sql"},
    "oracle database": {"sql"},
    "kubernetes": {"docker"},
    "github actions": {"ci/cd", "git"},
    "jenkins": {"ci/cd"},
    "azure devops": {"ci/cd", "git"},
    "power bi": {"data analysis"},
    "tableau": {"data analysis"},
    "sass": {"css"},
    "tailwind css": {"css"},
    "microservices": {"rest api"},
}


def expand(names: Iterable[str]) -> set[str]:
    """Canonical keys for the given skills plus everything they imply (transitively)."""
    keys = {canonical(name) for name in names}
    pending = list(keys)
    while pending:
        for implied in IMPLIES.get(pending.pop(), set()):
            if implied not in keys:
                keys.add(implied)
                pending.append(implied)
    return keys


# Canonical keys that describe a technical stack (languages, frameworks, platforms, tools).
NON_TECHNICAL = {"agile", "project management", "product management", "communication", "leadership", "ui/ux design", "data analysis", "excel"}

RELATED_CREDIT = 0.5

_ALIAS_TO_CANONICAL: dict[str, str] = {}
for _canonical, _aliases in ALIASES.items():
    _ALIAS_TO_CANONICAL[_canonical] = _canonical
    for _alias in _aliases:
        _ALIAS_TO_CANONICAL.setdefault(_alias, _canonical)


def _clean(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().casefold())


def canonical(name: str) -> str:
    """Return the canonical key for a skill name; unknown skills map to their cleaned name."""
    cleaned = _clean(name)
    if cleaned in _ALIAS_TO_CANONICAL:
        return _ALIAS_TO_CANONICAL[cleaned]
    # Tolerate trailing version numbers such as "Python 3.11" or "Angular 16".
    stripped = re.sub(r"\s*v?\d+(?:\.\d+)*\+?$", "", cleaned)
    return _ALIAS_TO_CANONICAL.get(stripped, cleaned)


def is_technical(name: str) -> bool:
    key = canonical(name)
    return key in ALIASES and key not in NON_TECHNICAL


def aliases_for(name: str) -> set[str]:
    """Every spelling that should count as this skill in free text, including the name itself."""
    key = canonical(name)
    return {_clean(name), key, *ALIASES.get(key, set())}


def _pattern(term: str) -> re.Pattern[str]:
    return re.compile(r"(?<![a-z0-9+#.])" + re.escape(term) + r"(?![a-z0-9+#])")


def text_mentions(text: str, name: str) -> bool:
    """True when free text mentions the skill or one of its aliases as a whole term."""
    normalized = text.casefold()
    # Very short aliases (e.g. "ts", "ai", "ml") are only trusted when they are the skill's own name.
    own = _clean(name)
    for term in aliases_for(name):
        if len(term) <= 2 and term != own:
            continue
        if _pattern(term).search(normalized):
            return True
    return False


def compare(candidate_skills: Iterable[str], required_skills: Iterable[str]) -> tuple[list[str], list[str], list[str], float]:
    """Compare a candidate's skills with a job's required skills.

    Returns (matched, related, missing, credit) where matched/related/missing hold the job's
    skill names, related ones earn partial credit, and credit is the earned share in 0..1.
    """
    held = expand(candidate_skills)
    matched: list[str] = []
    related: list[str] = []
    missing: list[str] = []
    required = list(required_skills)
    for skill in required:
        key = canonical(skill)
        if key in held:
            matched.append(skill)
        elif RELATED.get(key, set()) & held:
            related.append(skill)
        else:
            missing.append(skill)
    credit = (len(matched) + RELATED_CREDIT * len(related)) / len(required) if required else 0.0
    return matched, related, missing, credit


EDUCATION_LEVELS = [
    ("phd", 5, ("phd", "ph.d", "ph. d", "doctorate", "doctoral")),
    ("master", 4, ("master", "masters", "master's", "msc", "m.sc", "mba", "m.tech", "mtech", "mca", "postgraduate", "post graduate", "post-graduate")),
    ("bachelor", 3, ("bachelor", "bachelors", "bachelor's", "bsc", "b.sc", "b.tech", "btech", "b.e.", "bca", "bcom", "b.com", "b.a.", "undergraduate", "graduate degree")),
    ("diploma", 2, ("diploma", "associate degree")),
    ("high school", 1, ("high school", "higher secondary", "hsc", "12th grade")),
]


def education_level(value: str | None) -> int:
    """Highest education level mentioned in the text (0 when none is recognised)."""
    if not value:
        return 0
    text = value.casefold()
    for _, level, terms in EDUCATION_LEVELS:
        if any(re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", text) for term in terms):
            return level
    return 0


_STOPWORDS = {"and", "or", "of", "the", "a", "an", "for", "in", "to", "with", "senior", "junior", "lead", "sr", "jr", "i", "ii", "iii"}


def role_tokens(text: str | None) -> set[str]:
    words = re.findall(r"[a-z0-9+#.]+", (text or "").casefold())
    return {canonical(word) for word in words if word not in _STOPWORDS}


def role_similarity(desired: str | None, title: str, category: str) -> float:
    """Share of the employee's desired-role words found in the job title or category (0..1)."""
    wanted = role_tokens(desired)
    if not wanted:
        return 1.0
    offered = role_tokens(title) | role_tokens(category)
    return len(wanted & offered) / len(wanted)
