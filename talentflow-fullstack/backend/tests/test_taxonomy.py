from app import skills_taxonomy as taxonomy


def test_aliases_map_to_one_skill():
    assert taxonomy.canonical("JS") == taxonomy.canonical("JavaScript")
    assert taxonomy.canonical("ReactJS") == taxonomy.canonical("React.js") == "react"
    assert taxonomy.canonical("k8s") == "kubernetes"
    assert taxonomy.canonical("Python 3.11") == "python"
    assert taxonomy.canonical("Some Niche Tool") == "some niche tool"


def test_compare_gives_partial_credit_for_related_skills():
    matched, related, missing, credit = taxonomy.compare(["ReactJS", "Postgres"], ["React", "MySQL", "Kubernetes", "Vue"])
    assert matched == ["React"]
    assert related == ["MySQL", "Vue"]
    assert missing == ["Kubernetes"]
    assert credit == (1 + 0.5 * 2) / 4


def test_text_mentions_aliases_but_not_substrings():
    text = "Built services in NodeJS and Golang, deployed on k8s. Strong in React."
    assert taxonomy.text_mentions(text, "Node.js")
    assert taxonomy.text_mentions(text, "Go")
    assert taxonomy.text_mentions(text, "Kubernetes")
    assert taxonomy.text_mentions(text, "React")
    assert not taxonomy.text_mentions("I like JavaScript", "Java")
    # Short aliases of other skills are ignored to avoid false positives ("ai" inside prose).
    assert not taxonomy.text_mentions("We are an ai-first team", "Artificial Intelligence")


def test_education_levels_and_role_similarity():
    assert taxonomy.education_level("M.Sc Computer Science") > taxonomy.education_level("Bachelor of Engineering")
    assert taxonomy.education_level("We will be happy to help") == 0
    assert taxonomy.role_similarity("Backend Developer", "Senior Backend Developer", "Engineering") == 1.0
    assert taxonomy.role_similarity("Data Scientist", "Frontend Developer", "Engineering") == 0.0
    assert taxonomy.role_similarity(None, "Anything", "Any") == 1.0


def test_implied_skills_count_toward_requirements():
    assert {"react", "javascript"} <= taxonomy.expand(["Next.js"])
    matched, related, missing, _ = taxonomy.compare(["Next.js", "Django"], ["JavaScript", "Python", "SQL", "Go"])
    assert matched == ["JavaScript", "Python", "SQL"] and missing == ["Go"]
