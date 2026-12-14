"""Load SKILL.md files: simple front matter parser (no YAML library needed)."""
import os


def parse_skill(text: str) -> dict:
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        raise ValueError("SKILL.md must start with '---'")
    try:
        end = lines[1:].index("---") + 1
    except ValueError:
        raise ValueError("SKILL.md front matter is not closed")
    meta = {}
    for line in lines[1:end]:
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip()
    for key in ("name", "description"):
        if not meta.get(key):
            raise ValueError("front matter is missing '%s'" % key)
    meta["body"] = "\n".join(lines[end + 1:]).strip()
    return meta


def load_skills(skills_dir: str) -> dict:
    skills = {}
    for entry in sorted(os.listdir(skills_dir)):
        path = os.path.join(skills_dir, entry, "SKILL.md")
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        meta = parse_skill(text)
        if meta["name"] != entry:
            raise ValueError("skill name %r does not match folder %r" % (meta["name"], entry))
        meta["text"] = text
        skills[meta["name"]] = meta
    return skills


def catalog(skills: dict) -> str:
    return "\n".join("- %s: %s" % (s["name"], s["description"]) for s in skills.values())
