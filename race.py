"""The race: Gemma alone vs Gemma + RAG vs Gemma + search tools.

Run from the project folder, with Ollama open:
    python race.py          all 10 questions
    python race.py 1 5 9    only these questions
"""
import json
import re
import sys
import time
from pathlib import Path

import ollama
from rich.console import Console
from rich.table import Table

from questions import QUESTIONS
from sources import show_sources
from src.chunking import ContractChunker
from tools import TOOLS

MODEL = "gemma4:12b"
MAX_STEPS = 12  # the agent must answer after this many turns
SETTINGS = {"temperature": 0, "seed": 42, "num_ctx": 16384}  # the same for all players
RULES = (
    "You answer questions about contracts. Do not guess: if you do not know, say so. "
    "End with one line: ANSWER: <short answer>, or if you don't know, ANSWER: I don't know"
)
screen = Console(highlight=False)


def ask_gemma(messages, tools=None):
    """Send the messages to Gemma. Returns its reply and how many tokens it had to read."""
    reply = ollama.chat(model=MODEL, messages=messages, tools=tools, think=False, options=SETTINGS)
    tokens = reply.prompt_eval_count or 0
    if tokens + (reply.eval_count or 0) >= SETTINGS["num_ctx"]:
        screen.print("  [yellow]Warning: the text was too long for Gemma, some was cut off[/]")
    return reply.message, tokens


# Player 1: only what Gemma remembers from its training
def gemma_alone(question):
    message, tokens = ask_gemma([
        {"role": "system", "content": RULES},
        {"role": "user", "content": question},
    ])
    return message.content, tokens, []


# Player 2: RAG finds the 5 best chunks and Gemma reads them
def gemma_rag(question):
    chunks = chunker.search(question, k=5)
    text = "\n\n---\n\n".join(c["text"] for c in chunks)
    message, tokens = ask_gemma([
        {"role": "system", "content": RULES},
        {"role": "user", "content": f"Parts of contracts:\n\n{text}\n\nQuestion: {question}"},
    ])
    return message.content, tokens, [c["id"] for c in chunks]


# Player 3: Gemma decides what to search, again and again, until it can answer
def gemma_agent(question):
    messages = [
        {"role": "system", "content": RULES + " Use the tools to find the answer in the contract files."},
        {"role": "user", "content": question},
    ]
    total, steps = 0, []
    for turn in range(MAX_STEPS):
        last_turn = turn == MAX_STEPS - 1
        message, tokens = ask_gemma(messages, tools=None if last_turn else list(TOOLS.values()))
        total += tokens
        messages.append(message)
        if not message.tool_calls:
            break
        for call in message.tool_calls:
            name, inputs = call.function.name, dict(call.function.arguments)
            steps.append(f"{name}({', '.join(str(v) for v in inputs.values())})")
            screen.print(f"  {steps[-1][:110]}", style="dim", markup=False)
            try:
                result = TOOLS[name](**inputs)
            except Exception as error:  # tell Gemma what went wrong, so it can try again
                result = f"Error: {error}"
            messages.append({"role": "tool", "tool_name": name, "content": result})
    return message.content, total, steps


PLAYERS = {"Gemma alone": gemma_alone, "Gemma + RAG": gemma_rag, "Gemma + tools": gemma_agent}


def grade(answer, accept):
    """Look only at the ANSWER line: correct, wrong, or no answer."""
    lines = re.findall(r"ANSWER:[\s*]*(.+)", answer or "", re.IGNORECASE)
    short = lines[-1].strip(" *") if lines else ""
    if not short or re.search(r"(don.?t|do not|cannot|can.?t) (know|find|answer|determine)", short, re.IGNORECASE):
        return "no answer", short
    return ("correct" if re.search(accept, short, re.IGNORECASE) else "wrong"), short


def show_score(results):
    table = Table(title="Score")
    for column in ("", "Correct", "Wrong", "No answer", "Time per question", "Tokens read per question"):
        table.add_column(column)
    for player in PLAYERS:
        rows = [r for r in results if r["player"] == player]
        count = lambda grade: str(sum(r["grade"] == grade for r in rows))
        average = lambda key: sum(r[key] for r in rows) / len(rows)
        table.add_row(player, f"{count('correct')} / {len(rows)}", count("wrong"), count("no answer"),
                      f"{average('seconds'):.0f} s", f"{average('tokens'):,.0f}")
    screen.print(table)


if __name__ == "__main__":
    chosen = [int(n) for n in sys.argv[1:]]
    questions = [q for q in QUESTIONS if not chosen or q["id"] in chosen]

    chunker = ContractChunker()
    if chunker.collection.count() == 0:
        sys.exit("ChromaDB is empty. Run this from the project folder, after src/chunking.py.")
    screen.print("Loading the models, so the first player does not lose time...")
    chunker.embed(["hello"])
    ask_gemma([{"role": "user", "content": "Say hello."}])

    file = Path(time.strftime("results/race_%Y-%m-%d_%H-%M-%S.json"))  # a new file for every run
    results = []
    for q in questions:
        screen.print(f"\n[bold]Question {q['id']} ({q['type']}):[/] {q['question']}")
        for player, play in PLAYERS.items():
            screen.print(f"\n[bold cyan]{player}[/]")
            start = time.perf_counter()
            answer, tokens, steps = play(q["question"])
            seconds = time.perf_counter() - start
            result, short = grade(answer, q["accept"])
            color = {"correct": "green", "wrong": "red"}.get(result, "yellow")
            screen.print(f"  {short or '(no ANSWER line)'}", markup=False)
            screen.print(f"  [{color}]{result}[/]  {seconds:.0f} s  {tokens:,} tokens")
            show_sources(q["id"], steps, chunker.collection)
            results.append({"id": q["id"], "type": q["type"], "player": player, "grade": result,
                            "short_answer": short, "expected": q["expected"], "seconds": round(seconds, 1),
                            "tokens": tokens, "steps": steps, "full_answer": answer})
        screen.print(f"\nCorrect answer: {q['expected']}", markup=False)
        for section, _ in q["proof"]:
            screen.print(f"  Contract section: {section}", markup=False)

        file.parent.mkdir(exist_ok=True)
        file.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    screen.print()
    show_score(results)
    screen.print(f"Everything is saved in {file}")
