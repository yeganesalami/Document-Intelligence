"""Chunk every CUAD contract, embed the chunks, and save them in ChromaDB."""
import json
import re
from pathlib import Path

import chromadb
import ollama

# Lines like "ARTICLE II", "Section 5", "1.", "1.11 Term", "12. GOVERNING LAW"
CONTRACTS_DIR = Path("data/CUAD_v1/full_contract_txt")
HEADING = re.compile(r"^[ \t]*((ARTICLE|Article|SECTION|Section)[ \t]+[\dIVXLC]+|\d{1,2}(\.\d+)*\.?[ \t]+[A-Z\"(])", re.M)


class ContractChunker:
    def __init__(self, chunk_size=2000, overlap=200, db_path="chroma_db"):
        self.chunk_size = chunk_size
        self.overlap = overlap
        self.collection = chromadb.PersistentClient(path=db_path).get_or_create_collection(
            "cuad", metadata={"hnsw:space": "cosine"}
        )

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

    def embed(self, texts, task="search_document"):
        # nomic-embed-text wants a "search_document: " or "search_query: " prefix
        return ollama.embed(model="nomic-embed-text", input=[f"{task}: {t}" for t in texts])["embeddings"]

    def save(self, doc_id, chunks):
        vectors = []
        for i in range(0, len(chunks), 64):
            batch = chunks[i : i + 64]
            embeddings = self.embed([c["text"] for c in batch])
            self.collection.upsert(
                ids=[f"{doc_id}:{c['start']}" for c in batch],
                embeddings=embeddings,
                documents=[c["text"] for c in batch],
                metadatas=[{"doc_id": doc_id, "start": c["start"], "end": c["end"]} for c in batch],
            )
            vectors += embeddings
        return vectors

    def chunk_all(self, json_path="results/chunks.json"):
        """Chunk and embed every contract, save them in ChromaDB, and write a summary JSON."""
        loaded = self.load_contracts()
        contracts = []

        for n, (name, text) in enumerate(loaded, 1):
            chunks = self.structural_chunks(text)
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

    def search(self, query, doc_id=None, k=5):
        return self.collection.query(
            query_embeddings=self.embed([query], task="search_query"),
            n_results=k,
            where={"doc_id": doc_id} if doc_id else None,
        )


if __name__ == "__main__":
    result = ContractChunker().chunk_all("results/chunks.json")
    print(f"\nContracts:          {result['total_contracts']}")
    print(f"Chunks:             {result['total_chunks']}")
    print(f"Average chunk size: {result['average_chunk_characters']} characters")
    print(f"Chunks in ChromaDB: {result['chunks_in_chromadb']}")
    print("Saved to results/chunks.json")
