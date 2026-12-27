"""Chunk every CUAD contract, embed the chunks, and save them in ChromaDB.

Contextual retrieval: each chunk is stored with a short header (contract name +
section heading), and search combines embeddings with BM25 keyword search.
"""
import bisect
import json
import re
from collections import defaultdict
from pathlib import Path

import chromadb
import ollama
from rank_bm25 import BM25Okapi

# Lines like "ARTICLE II", "Section 5", "1.", "1.11 Term", "12. GOVERNING LAW"
CONTRACTS_DIR = Path("data/CUAD_v1/full_contract_txt")
HEADING = re.compile(r"^[ \t]*((ARTICLE|Article|SECTION|Section)[ \t]+[\dIVXLC]+|\d{1,2}(\.\d+)*\.?[ \t]+[A-Z\"(])", re.M)


class ContractChunker:
    def __init__(self, chunk_size=2000, overlap=200, db_path="chroma_db", collection="cuad_contextual"):
        self.chunk_size = chunk_size
        self.overlap = overlap
        self.collection = chromadb.PersistentClient(path=db_path).get_or_create_collection(
            collection, metadata={"hnsw:space": "cosine"}
        )
        self.query_vectors = {}  # cache, so the same question is only embedded once

    def load_contracts(self):
        """Return (name, text) for all 510 contracts."""
        paths = sorted(CONTRACTS_DIR.glob("*.txt"))
        return [(path.stem, path.read_text(errors="ignore")) for path in paths]

    def fixed_chunks(self, text):
        step = self.chunk_size - self.overlap
        starts = range(0, max(len(text) - self.overlap, 1), step)
        return [self.chunk(text, s, min(s + self.chunk_size, len(text))) for s in starts]

    def structural_chunks(self, text):
        # cut at every heading, then join small sections until they reach chunk_size
        cuts = sorted({0, len(text), *(m.start() for m in HEADING.finditer(text))})
        chunks, start, end = [], 0, 0

        for s, e in zip(cuts, cuts[1:]):
            if e - start <= self.chunk_size:
                end = e
                continue
            if end - start < self.overlap:
                s = start  # keep a short heading with its section
            elif text[start:end].strip():
                chunks.append(self.chunk(text, start, end))
            if e - s > self.chunk_size:
                for c in self.fixed_chunks(text[s:e]):
                    chunks.append(self.chunk(text, s + c["start"], s + c["end"]))
                start = end = e
            else:
                start, end = s, e

        if text[start:end].strip():
            chunks.append(self.chunk(text, start, end))
        return chunks

    def chunk(self, text, start, end):
        return {"start": start, "end": end, "text": text[start:end]}

    def add_context(self, name, text, chunks):
        """Give each chunk a header: the contract it is from and the section it is in."""
        headings = [m.start() for m in HEADING.finditer(text)]
        for c in chunks:
            # the last heading at or before the chunk's start is the section it belongs to
            i = bisect.bisect_right(headings, c["start"]) - 1
            section = text[headings[i]:].split("\n", 1)[0].strip()[:100] if i >= 0 else "Opening (title, parties, recitals)"
            c["context"] = f"Contract: {name}\nSection: {section}\n\n"
        return chunks

    def embed(self, texts, task="search_document"):
        # nomic-embed-text wants a "search_document: " or "search_query: " prefix
        return ollama.embed(model="nomic-embed-text", input=[f"{task}: {t}" for t in texts])["embeddings"]

    def save(self, doc_id, chunks):
        vectors = []
        for i in range(0, len(chunks), 64):
            batch = chunks[i : i + 64]
            embeddings = self.embed([c["context"] + c["text"] for c in batch])
            self.collection.upsert(
                ids=[f"{doc_id}:{c['start']}" for c in batch],
                embeddings=embeddings,
                documents=[c["context"] + c["text"] for c in batch],
                metadatas=[{"doc_id": doc_id, "start": c["start"], "end": c["end"]} for c in batch],
            )
            vectors += embeddings
        return vectors

    def chunk_all(self, json_path="results/chunks.json"):
        """Chunk and embed every contract, save them in ChromaDB, and write a summary JSON."""
        loaded = self.load_contracts()
        contracts = []

        for n, (name, text) in enumerate(loaded, 1):
            chunks = self.add_context(name, text, self.structural_chunks(text))
            vectors = self.save(name, chunks)
            contracts.append({
                "doc_id": name,
                "characters": len(text),
                "num_chunks": len(chunks),
                "chunks": [
                    {
                        "id": f"{name}:{c['start']}",
                        "start": c["start"],
                        "end": c["end"],
                        "characters": len(c["text"]),
                        "context": c["context"],
                        "text": c["text"],
                        "embedding_size": len(v),
                        "embedding_preview": [round(x, 4) for x in v[:5]],
                    }
                    for c, v in zip(chunks, vectors)
                ],
            })
            print(f"{n}/{len(loaded)}  {len(chunks):>3} chunks  {name[:60]}", flush=True)

        sizes = [c["characters"] for doc in contracts for c in doc["chunks"]]
        result = {
            "settings": {"method": "structural", "chunk_size": self.chunk_size,
                         "overlap": self.overlap, "embedding_model": "nomic-embed-text"},
            "total_contracts": len(contracts),
            "total_chunks": len(sizes),
            "average_chunk_characters": round(sum(sizes) / len(sizes)),
            "chunks_in_chromadb": self.collection.count(),
            "contracts": contracts,
        }
        Path(json_path).parent.mkdir(exist_ok=True)
        Path(json_path).write_text(json.dumps(result, indent=2))
        return result

    def vector_search(self, query, doc_id=None, k=20):
        """Ids of the k chunks whose embedding is closest to the query."""
        if query not in self.query_vectors:
            self.query_vectors[query] = self.embed([query], task="search_query")[0]
        result = self.collection.query(
            query_embeddings=[self.query_vectors[query]],
            n_results=k,
            where={"doc_id": doc_id} if doc_id else None,
            include=[],
        )
        return result["ids"][0]

    def keyword_search(self, query, doc_id=None, k=20):
        """Ids of the k chunks that best match the query's words (BM25)."""
        stored = self.collection.get(where={"doc_id": doc_id} if doc_id else None, include=["documents"])
        bm25 = BM25Okapi([words(d) for d in stored["documents"]])
        scores = bm25.get_scores(words(query))
        best = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
        return [stored["ids"][i] for i in best]

    def search(self, query, doc_id=None, k=5):
        """Hybrid search: merge embedding and keyword results (reciprocal rank fusion)."""
        scores = defaultdict(float)
        for ranking in (self.vector_search(query, doc_id), self.keyword_search(query, doc_id)):
            for rank, chunk_id in enumerate(ranking):
                scores[chunk_id] += 1 / (60 + rank)
        best = sorted(scores, key=scores.get, reverse=True)[:k]

        stored = self.collection.get(ids=best, include=["documents", "metadatas"])
        by_id = {i: (d, m) for i, d, m in zip(stored["ids"], stored["documents"], stored["metadatas"])}
        return [{"id": i, "score": round(scores[i], 4), "text": by_id[i][0], **by_id[i][1]} for i in best]


def words(text):
    return re.findall(r"\w+", text.lower())


if __name__ == "__main__":
    chunker = ContractChunker()
    if chunker.collection.count() == 0:
        result = chunker.chunk_all("results/chunks.json")
        print(f"\nContracts: {result['total_contracts']}  Chunks: {result['total_chunks']}  Saved to results/chunks.json")

    for hit in chunker.search("governing law", k=5):
        print(f"{hit['score']}  {hit['doc_id'][:50]}  {' '.join(hit['text'].split())[:80]}")
