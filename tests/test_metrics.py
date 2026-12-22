import json
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path

from metrics import build, language_shares, longest_streak, plural, wrap


def repo(name, description="Opis", **languages):
    edges = [{"size": size, "node": {"name": lang, "color": "#123456"}} for lang, size in languages.items()]
    return {"name": name, "description": description, "languages": {"edges": edges}, "primaryLanguage": edges[0]["node"] if edges else None}


def user(repos, count=lambda i: i % 9):
    start = date(2025, 12, 21)
    weeks = [
        {"contributionDays": [{"date": str(start + timedelta(days=w * 7 + d)), "contributionCount": count(w * 7 + d)} for d in range(7)]}
        for w in range(53)
    ]
    calendar = {"totalContributions": sum(count(i) for i in range(371)), "weeks": weeks}
    return {"createdAt": "2024-03-01T00:00:00Z", "contributionsCollection": {"contributionCalendar": calendar}, "repositories": {"nodes": repos}}


CONFIG = json.loads((Path(__file__).parent.parent / "config.json").read_text(encoding="utf-8"))


def test_every_file_is_valid_xml_even_with_unsafe_descriptions():
    files = build(CONFIG, user([repo("snake-game", '<script>"&</script>', JavaScript=10), repo("Kacpero1406"), repo("puste", None)]))
    assert "projects/snake-game.svg" in files
    assert "projects/Kacpero1406.svg" not in files
    for content in files.values():
        assert "<script" not in content
        ET.fromstring(content)


def test_empty_account():
    for content in build(CONFIG, user([], lambda i: 0)).values():
        ET.fromstring(content)


def test_streak():
    start = date(2026, 1, 1)
    days = [(start + timedelta(days=i), c) for i, c in enumerate([1, 2, 0, 1, 1, 1, 0])]
    assert longest_streak(days) == 3
    assert longest_streak([(start, 1), (start + timedelta(days=5), 1)]) == 1


def test_language_shares_sum_to_one():
    shares = language_shares([repo("a", Python=60, JavaScript=30), repo("b", **{f"J{i}": 2 for i in range(5)})])
    assert shares[0][0] == "Python"
    assert shares[-1][0] == "Inne"
    assert abs(sum(s for _, _, s in shares) - 1) < 1e-9


def test_polish_plurals():
    forms = [plural(n, "język", "języki", "języków") for n in (1, 3, 5, 12, 22, 112)]
    assert forms == ["język", "języki", "języków", "języków", "języki", "języków"]


def test_wrap():
    assert wrap("raz dwa trzy cztery", 7, 2) == ["raz dwa", "trzy…"]
