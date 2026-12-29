"""Show where each answer comes from: the contract, the section and the key sentence.

race.py uses this after every answer. It also works on saved results:
    python sources.py results/race.json
"""
import json
import sys

from rich.console import Console

from questions import QUESTIONS
from tools import TOOLS

screen = Console(highlight=False)
PROOF = {q["id"]: q["proof"] for q in QUESTIONS}


def rag_sources(steps, collection):
    """The chunks Gemma got, best first. The section name is the header saved with each chunk."""
    stored = collection.get(ids=steps, include=["documents"])
    text = dict(zip(stored["ids"], stored["documents"]))
    for chunk_id in steps:
        contract, section = text[chunk_id].split("\n")[:2]
        yield contract.removeprefix("Contract: "), section, text[chunk_id]


def tool_sources(steps):
    """The parts of contracts the agent saw. The tools give the same result every time, so we call them again."""
    for step in steps:
        name, inputs = step[:-1].split("(", 1)
        if name == "find_contract" or ".txt, " not in inputs:
            continue
        file, value = inputs.split(".txt, ", 1)
        try:
            yield file, f"{name}: {value}", TOOLS[name](file + ".txt", value)
        except Exception:  # this call also failed for Gemma, so it saw nothing
            continue


def show_sources(question_id, steps, collection):
    """Print every place the player looked, and mark the ones that contain a key sentence."""
    if not steps:
        return
    is_tools = steps[0].startswith(tuple(f"{name}(" for name in TOOLS))
    found = tool_sources(steps) if is_tools else rag_sources(steps, collection)
    seen = set()
    screen.print("  Where it looked:")
    for contract, place, text in found:
        text = " ".join(text.split())
        here = [section for section, words in PROOF[question_id] if words in text]
        seen.update(here)
        screen.print(f"   {'✓' if here else '·'} {contract[:22]} | {' '.join(place.split())[:48]}", markup=False)
        for section in here:
            screen.print(f"[green]       answer is here: {section}[/]")
    total = len(PROOF[question_id])
    color = "green" if len(seen) == total else "yellow"
    screen.print(f"  [{color}]Key sentences it saw: {len(seen)} of {total}[/]")


if __name__ == "__main__":
    from src.chunking import ContractChunker

    collection = ContractChunker().collection
    with open(sys.argv[1], encoding="utf-8") as file:
        for r in json.load(file):
            screen.print(f"\n[bold]Question {r['id']}, {r['player']}:[/] {r['short_answer']} ({r['grade']})")
            show_sources(r["id"], r["steps"], collection)
