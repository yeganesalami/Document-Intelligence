"""The three tools the agent can use. They work like Ctrl+F on the contract files."""
import re
from pathlib import Path

FOLDER = Path("data/CUAD_v1/full_contract_txt")


def load(file: str) -> str:
    """Helper, not a tool: read one contract and turn line breaks into spaces."""
    if file not in [f.name for f in FOLDER.glob("*.txt")]:
        raise ValueError(f"There is no file called {file!r}. Use find_contract first.")
    return " ".join((FOLDER / file).read_text(encoding="utf-8", errors="ignore").split())


def simple(text: str) -> str:
    """Helper, not a tool: 'FTE Networks, Inc.' becomes 'ftenetworksinc'."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def find_contract(name: str) -> str:
    """Find contract files by company name. Use this first to get the exact file name.

    Args:
        name: One company name, or a part of it
    """
    files = sorted(f.name for f in FOLDER.glob("*.txt") if simple(name) in simple(f.name))
    return "\n".join(files[:20]) or f"No file name contains {name!r}. Try one shorter word."


def search_text(file: str, words: str) -> str:
    """Search inside one contract. Returns each match with its position and the text around it.

    Args:
        file: The exact file name from find_contract
        words: The word or short phrase to look for
    """
    text = load(file)
    found = [m.start() for m in re.finditer(re.escape(words), text, re.IGNORECASE)]
    hits = [f"[position {p}] ...{text[max(p - 150, 0) : p + 250]}..." for p in found[:10]]
    return "\n\n".join(hits) or f"{words!r} is not in this contract. Try another word."


def read_part(file: str, position: int) -> str:
    """Read about one page of a contract around a position.

    Args:
        file: The exact file name from find_contract
        position: A position number from search_text, or 0 for the start
    """
    start = max(int(position) - 500, 0)
    return load(file)[start : start + 3000]


TOOLS = {"find_contract": find_contract, "search_text": search_text, "read_part": read_part}
