"""RAG: find the right part of the bank's PDFs, so Maya answers from it instead of guessing.

When the program starts:   read the PDFs -> cut them into sections -> index them in two ways
When a customer asks:      search both ways -> combine the two rankings -> return the best 3

  BM25 (Best Matching 25)  matches WORDS.   Strong on exact terms: "MITC", "Voyager".
  Embeddings               match MEANING.   Strong on paraphrases and other languages.
"""
import re
from pathlib import Path

import numpy as np
from loguru import logger
from pypdf import PdfReader
from rank_bm25 import BM25Okapi

DOCUMENTS = Path(__file__).parent / "documents"
BUNDLED_MODEL = DOCUMENTS.parent / "model" / "bundled"  # only on Vercel, from scripts/download_model.py
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"  # free, runs locally
NUMBERED_HEADING = re.compile(r"^\d+\. [A-Z]")  # "3. Late payment charges"
COMMON_WORDS = set("a an and are as at be by can do does for from how i if in is it my of on or that the "
                   "to what when which who will with you your lumen card cards bank credit".split())


# ---------------------------------------------------------------- Reading the PDFs

def read_sections():
    """One section per numbered heading. A PDF without them is cut every 80 words instead."""
    sections = []
    for pdf in sorted(DOCUMENTS.glob("*.pdf")):
        lines = [line.strip() for page in PdfReader(pdf).pages for line in page.extract_text().splitlines()]
        found = []
        for line in lines:
            if NUMBERED_HEADING.match(line):
                found.append({"document": pdf.stem, "title": line, "text": ""})
            elif found:
                found[-1]["text"] += line + " "
        if not found:
            words = " ".join(lines).split()
            found = [{"document": pdf.stem, "title": f"part {i // 80 + 1}", "text": " ".join(words[i:i + 80])}
                     for i in range(0, len(words), 80)]
        sections += found
    return sections


# ---------------------------------------------------------------- Search 1: words

def to_words(text):
    """Keep the first 5 letters of each word, so expire / expiry / expired count as the same."""
    found = re.findall(r"[a-z0-9]+", text.lower().replace(",", ""))
    return [word[:5] for word in found if word not in COMMON_WORDS]


def rank_by_words(keywords):
    scores = WORD_INDEX.get_scores(to_words(keywords))
    return [int(i) for i in np.argsort(-scores, kind="stable") if scores[i] > 0]


# ---------------------------------------------------------------- Search 2: meaning

def load_embedding_model():
    try:
        from fastembed import TextEmbedding
        if BUNDLED_MODEL.exists():
            return TextEmbedding(EMBEDDING_MODEL, specific_model_path=str(BUNDLED_MODEL))
        # Downloads about 220 MB the first time, then reuses the saved copy.
        return TextEmbedding(EMBEDDING_MODEL, cache_dir=str(DOCUMENTS.parent / "model"))
    except Exception as error:
        logger.warning(f"Embedding model not available, so using word search only: {error}")
        return None


def to_vectors(texts):
    """Text -> 384 numbers. Scaled to length 1, so multiplying two vectors gives their similarity."""
    vectors = np.array(list(MODEL.embed(texts)))
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def rank_by_meaning(question):
    if MODEL is None:
        return []
    similarity = VECTOR_INDEX @ to_vectors([question])[0]
    return [int(i) for i in np.argsort(-similarity)]


# ---------------------------------------------------------------- Combining both

def combine(*rankings):
    """Reciprocal Rank Fusion: a section earns 1/(60 + position) from each ranking.
    We combine positions because the two searches' scores are on different scales."""
    points = {}
    for ranking in rankings:
        for position, section in enumerate(ranking[:20], start=1):
            points[section] = points.get(section, 0) + 1 / (60 + position)
    return sorted(points, key=points.get, reverse=True)


def search(customer_question, english_keywords, how_many=3):
    best = combine(rank_by_words(english_keywords), rank_by_meaning(customer_question))[:how_many]
    return [{"source": f"{SECTIONS[i]['document']}, {SECTIONS[i]['title']}", "text": SECTIONS[i]["text"].strip()}
            for i in best]


# ---------------------------------------------------------------- Built once, when the program starts

SECTIONS = read_sections()
SEARCHABLE = [f"{s['document']}. {s['title']}. {s['text']}" for s in SECTIONS]
WORD_INDEX = BM25Okapi([to_words(text) for text in SEARCHABLE])
MODEL = load_embedding_model()
VECTOR_INDEX = to_vectors(SEARCHABLE) if MODEL else None
logger.info(f"Knowledge ready: {len(SECTIONS)} sections, {'hybrid' if MODEL else 'word-only'} search")
