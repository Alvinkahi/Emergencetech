#!/usr/bin/env python3

import csv
import json
import sys
from pathlib import Path

CHUNK_WORDS = 200      # target chunk size
OVERLAP_WORDS = 40     # overlap between chunks on the same page
MIN_WORDS = 40         # skip near-empty chunks (headers, page numbers)
DB_DIR = "data/chroma"
COLLECTION = "kenya_finance"


def load_sources(path="kenya_financial_sources.csv"):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return {row["id"]: row for row in csv.DictReader(f)}


def chunk_words(text, size=CHUNK_WORDS, overlap=OVERLAP_WORDS):
    """Split text into overlapping word windows."""
    words = text.split()
    if not words:
        return []
    step = size - overlap
    chunks = []
    for start in range(0, len(words), step):
        piece = words[start:start + size]
        if len(piece) >= MIN_WORDS:
            chunks.append(" ".join(piece))
        if start + size >= len(words):
            break
    return chunks


def iter_chunks(text_dir, sources):
    for jf in sorted(Path(text_dir).glob("*.jsonl")):
        src_id = jf.stem
        meta = sources.get(src_id, {})
        with open(jf, encoding="utf-8") as f:
            for line in f:
                rec = json.loads(line)
                for n, chunk in enumerate(chunk_words(rec["text"])):
                    yield {
                        "id": f"{src_id}-p{rec['page']}-c{n}",
                        "text": chunk,
                        "meta": {
                            "source_id": src_id,
                            "publisher": meta.get("publisher", ""),
                            "title": meta.get("title", ""),
                            "category": meta.get("category", ""),
                            "published": meta.get("published", ""),
                            "url": meta.get("url", ""),
                            "page": rec["page"],
                        },
                    }


def build():
    import chromadb

    sources = load_sources()
    client = chromadb.PersistentClient(path=DB_DIR)
    try:
        client.delete_collection(COLLECTION)  # clean rebuild, no stale chunks
    except Exception:
        pass
    col = client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})
    batch_ids, batch_docs, batch_meta, total = [], [], [], 0
    for ch in iter_chunks("data/text", sources):
        batch_ids.append(ch["id"])
        batch_docs.append(ch["text"])
        batch_meta.append(ch["meta"])
        if len(batch_ids) == 200:
            col.upsert(ids=batch_ids, documents=batch_docs, metadatas=batch_meta)
            total += len(batch_ids)
            batch_ids, batch_docs, batch_meta = [], [], []
            print(f"  indexed {total} chunks...")
    if batch_ids:
        col.upsert(ids=batch_ids, documents=batch_docs, metadatas=batch_meta)
        total += len(batch_ids)
    print(f"Done. {total} chunks in '{COLLECTION}' ({DB_DIR}).")


STOP = {"what","did","the","on","of","a","an","is","was","are","in","to","and","for","how","much","does","do","by"}


def keyword_score(question, text):
    """Cheap exact-term score: rewards chunks containing the question's words,
    with a bonus for whole phrases (e.g. 'central bank rate')."""
    q = [w for w in "".join(c.lower() if c.isalnum() else " " for c in question).split()
         if w not in STOP]
    t = text.lower()
    score = sum(t.count(w) > 0 for w in q) / max(len(q), 1)
    for a, b, c in zip(q, q[1:], q[2:]):
        if f"{a} {b} {c}" in t:
            score += 0.5
    for a, b in zip(q, q[1:]):
        if f"{a} {b}" in t:
            score += 0.25
    return score


def retrieve(question, k=6, pool=60):
    """Hybrid search: wide semantic pool, reranked by exact-term overlap."""
    import chromadb

    col = chromadb.PersistentClient(path=DB_DIR).get_collection(COLLECTION)
    res = col.query(query_texts=[question], n_results=pool)
    cands = []
    for rank, (doc, meta) in enumerate(zip(res["documents"][0], res["metadatas"][0])):
        sem = 1.0 - rank / pool
        cands.append((keyword_score(question, doc) + 0.5 * sem, doc, meta))
    cands.sort(key=lambda x: x[0], reverse=True)
    return [(doc, meta, score) for score, doc, meta in cands[:k]]


def snippet(text, question, width=420):
    """Return the short stretch of text that best matches the question."""
    words = text.split()
    q = {w for w in "".join(c.lower() if c.isalnum() else " " for c in question).split()
         if w not in STOP}
    if not words:
        return ""
    win = max(10, width // 6)
    best, best_i = -1, 0
    for i in range(0, max(1, len(words) - win + 1), 3):
        s = sum(w.lower().strip(".,;:()") in q for w in words[i:i + win])
        if s > best:
            best, best_i = s, i
    return "..." + " ".join(words[best_i:best_i + win + 20]) + "..."


def cite(meta):
    return f"{meta['title']}, p.{meta['page']}"


def load_glossary(path="glossary.csv"):
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        return []


def _norm(s):
    return " ".join("".join(c.lower() if c.isalnum() else " " for c in s).split())


def match_glossary(question, rows, limit=6):
    """Return glossary entries whose term or alias appears in the question."""
    q = f" {_norm(question)} "
    found = []
    for r in rows:
        names = [r["term"]] + [a for a in r["aliases"].split(";") if a.strip()]
        if any(f" {_norm(n)} " in q for n in names):
            found.append(r)
    return found[:limit]


SYSTEM = (
    "You are a friendly guide to Kenyan finance for complete beginners. "
    "Use simple everyday words and short sentences. "
    "Rules: (1) Lead with the direct answer in 1-3 sentences, no preamble. "
    "(2) The first time you use any finance term or acronym (MPC, CBR, NSE, NASI, T-bill, "
    "bond, yield, etc.), spell it out and explain it in a few plain words, using the GLOSSARY "
    "entries when provided. Never assume the reader knows jargon. "
    "(3) Cite each figure as (Document title, p.N). Use only the SOURCES for facts and numbers; "
    "ignore irrelevant excerpts. If sources disagree, prefer the most recent period. "
    "(4) If the sources do not contain the answer, say 'Not in the indexed documents.' and, "
    "if it is a general finance concept, explain it in 2-4 plain sentences using the glossary "
    "and general knowledge, labelled 'General knowledge (not from your documents):'. "
    "Never invent figures. "
    "(5) Never tell the user what to buy or sell. For 'should I invest' questions, give the "
    "relevant facts and risks, and suggest speaking to a licensed adviser. "
    "(6) End with one short suggested follow-up question the user could ask next."
)


def ask(question, k=6):
    hits = retrieve(question, k=k)
    sources = [(d, m) for d, m, _ in hits]
    gloss = match_glossary(question, load_glossary())
    import os

    if os.environ.get("ANTHROPIC_API_KEY"):
        import anthropic

        ctx = "\n\n".join(f"[{cite(m)}]\n{d}" for d, m in sources)
        gtxt = "\n".join(f"- {g['term']}: {g['meaning']}" for g in gloss)
        if gtxt:
            ctx += "\n\nGLOSSARY (plain-English definitions, cite as Beginner glossary):\n" + gtxt
        msg = anthropic.Anthropic().messages.create(
            model=os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5"),
            max_tokens=400,
            system=SYSTEM,
            messages=[{"role": "user",
                       "content": f"SOURCES:\n{ctx}\n\nQUESTION: {question}"}],
        )
        print(msg.content[0].text.strip())
    else:
        # No API key: show the single best matching passage per top source.
        print("(No ANTHROPIC_API_KEY set: showing best matching passages. "
              "Set a key for a written answer.)\n")
        for g in gloss:
            print(f"* {g['term']}: {g['meaning']}")
        if gloss:
            print()
        for d, m, score in hits[:3]:
            print(f"- {snippet(d, question)}\n  [{cite(m)}]")
        return
    print("\nSources: " + "; ".join(dict.fromkeys(cite(m) for _, m in sources[:3])))


def query(question, k=3):
    """Debug view: top matches as short snippets only."""
    for d, m, score in retrieve(question, k=k):
        print(f"- [{cite(m)}] {snippet(d, question)}")


if __name__ == "__main__":
    a = sys.argv
    if len(a) >= 3 and a[1] == "define":
        found = match_glossary(" ".join(a[2:]), load_glossary())
        for g in found:
            print(f"{g['term']}: {g['meaning']}\n")
        if not found:
            print("No glossary entry found.")
    elif len(a) >= 2 and a[1] == "build":
        build()
    elif len(a) >= 3 and a[1] == "ask":
        ask(" ".join(a[2:]))
    elif len(a) >= 3 and a[1] == "query":
        query(" ".join(a[2:]))
    else:
        print(__doc__)
