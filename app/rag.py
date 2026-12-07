"""RAG layer: load campus IT docs, chunk, embed, store in Chroma, retrieve with relevance scores.

Ingest:   python -m app.rag --rebuild
"""
from __future__ import annotations

import argparse
import pickle
import re
from functools import lru_cache
from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from app import config

COLLECTION = "campus_it_kb"


_SYNONYMS = {
    r"wi-?fi|wireless": "wifi eduroam",
    r"e-?mail": "email outlook",
    r"canvas|\blms\b": "canvas lms",
    r"log ?in|sign ?in": "signin login",
    r"globalprotect": "vpn globalprotect",
    r"printer|printing|prints?\b": "print printing ridgeprint",
    r"pass ?word": "password",
    r"locked|lockout|lock out": "locked lockout unlock",
    r"iphone|android|mobile|cell": "phone",
    r"laptop|macbook|computer|pc\b": "laptop computer device",
}


def normalize_text(text: str) -> str:
    """Lower-case and expand campus IT synonyms so 'Wi-Fi', 'wifi' and 'eduroam' match each other."""
    text = text.lower()
    for pattern, repl in _SYNONYMS.items():
        text = re.sub(pattern, f" {repl} ", text)
    return text


class TfidfEmbeddings(Embeddings):
    """Offline embeddings (TF-IDF + LSA) so the project runs without an API key.

    Fitted on the knowledge base at ingest time and saved next to the vector store.
    Good enough for a small KB; use OpenAI embeddings for semantic matching in production.
    """

    def __init__(self, path: Path):
        self.path = path
        self.vectorizer = None
        if path.exists():
            self.vectorizer = pickle.loads(path.read_bytes())

    def fit(self, texts: list[str]) -> None:
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
        self.vectorizer.fit([normalize_text(t) for t in texts])
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_bytes(pickle.dumps(self.vectorizer))

    def _embed(self, texts: list[str]) -> list[list[float]]:
        if self.vectorizer is None:
            raise RuntimeError("Local embeddings not fitted. Run: python -m app.rag --rebuild")
        return self.vectorizer.transform([normalize_text(t) for t in texts]).toarray().tolist()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text])[0]


def get_embeddings() -> Embeddings:
    if config.EMBEDDINGS_PROVIDER == "openai":
        from langchain_openai import OpenAIEmbeddings
        return OpenAIEmbeddings(model=config.OPENAI_EMBEDDING_MODEL)
    return TfidfEmbeddings(config.CHROMA_DIR / "tfidf.pkl")


def load_documents(kb_dir: Path = config.KB_DIR) -> list[Document]:
    """Load Markdown and PDF files from the knowledge base folder and split them into chunks."""
    header_splitter = MarkdownHeaderTextSplitter([("#", "title"), ("##", "section")], strip_headers=False)
    char_splitter = RecursiveCharacterTextSplitter(chunk_size=900, chunk_overlap=150)
    chunks: list[Document] = []

    for path in sorted(kb_dir.glob("*")):
        if path.suffix == ".md":
            text = path.read_text()
            meta_line = re.search(r"Category: (.+?) \| Audience: (.+?) \| Owner: (.+)", text)
            base = {"source": path.name}
            if meta_line:
                base.update(category=meta_line.group(1), audience=meta_line.group(2), owner=meta_line.group(3).strip())
            for doc in header_splitter.split_text(text):
                doc.metadata.update(base)
                chunks.extend(char_splitter.split_documents([doc]))
        elif path.suffix == ".pdf":
            from langchain_community.document_loaders import PyPDFLoader
            for page in PyPDFLoader(str(path)).load():
                page.metadata.update(source=path.name, title=path.stem)
                chunks.extend(char_splitter.split_documents([page]))

    # Drop chunks that are only a heading/metadata line (no useful content)
    chunks = [c for c in chunks if len(re.sub(r"^(#.*|Category:.*)$", "", c.page_content, flags=re.M).strip()) > 40]
    for i, c in enumerate(chunks):
        c.metadata["chunk_id"] = f"{c.metadata['source']}#{i}"
        # Prepend the title so each chunk carries its context (improves retrieval)
        title = c.metadata.get("title", "")
        if title and not c.page_content.startswith("#"):
            c.page_content = f"{title}\n{c.page_content}"
    return chunks


def build_vectorstore(rebuild: bool = False) -> Chroma:
    embeddings = get_embeddings()
    if rebuild and config.CHROMA_DIR.exists():
        import shutil
        shutil.rmtree(config.CHROMA_DIR)
        embeddings = get_embeddings()
    chunks = load_documents()
    if isinstance(embeddings, TfidfEmbeddings):
        embeddings.fit([c.page_content for c in chunks])
    store = Chroma(
        collection_name=COLLECTION,
        embedding_function=embeddings,
        persist_directory=str(config.CHROMA_DIR),
        collection_metadata={"hnsw:space": "cosine"},
    )
    store.add_documents(chunks, ids=[c.metadata["chunk_id"] for c in chunks])
    return store


@lru_cache(maxsize=1)
def get_vectorstore() -> Chroma:
    if not (config.CHROMA_DIR / "chroma.sqlite3").exists():
        return build_vectorstore(rebuild=True)
    return Chroma(
        collection_name=COLLECTION,
        embedding_function=get_embeddings(),
        persist_directory=str(config.CHROMA_DIR),
        collection_metadata={"hnsw:space": "cosine"},
    )


def retrieve(query: str, k: int = config.RETRIEVAL_K) -> list[tuple[Document, float]]:
    """Return (chunk, relevance) pairs, relevance in 0..1 (1 = identical)."""
    results = get_vectorstore().similarity_search_with_score(query, k=k)
    # Chroma cosine returns distance (0 = identical); convert to relevance
    return [(doc, max(0.0, 1.0 - dist)) for doc, dist in results]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build the campus IT knowledge base vector store")
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--query", help="Test a retrieval query")
    args = parser.parse_args()
    if args.rebuild:
        store = build_vectorstore(rebuild=True)
        print(f"Indexed {store._collection.count()} chunks from {config.KB_DIR} into {config.CHROMA_DIR}")
    if args.query:
        for doc, score in retrieve(args.query):
            print(f"{score:.2f}  {doc.metadata['source']}  |  {doc.metadata.get('section', '')}")
