"""Local multilingual RAG retriever (Hindi + English) using FAISS."""

from functools import lru_cache
from pathlib import Path

from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

RAG_DIR = Path(__file__).parent
INDEX_DIR = RAG_DIR / "vector_store"
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


@lru_cache
def _get_embeddings() -> HuggingFaceEmbeddings:
    return HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL)


@lru_cache
def get_vector_store() -> FAISS:
    embeddings = _get_embeddings()
    if INDEX_DIR.exists():
        return FAISS.load_local(
            str(INDEX_DIR),
            embeddings,
            allow_dangerous_deserialization=True,
        )

    docs: list[Document] = []
    for filename in ("faq.md", "prices.md"):
        path = RAG_DIR / filename
        text = path.read_text(encoding="utf-8")
        docs.append(Document(page_content=text, metadata={"source": filename}))

    splitter = RecursiveCharacterTextSplitter(chunk_size=400, chunk_overlap=50)
    chunks = splitter.split_documents(docs)

    store = FAISS.from_documents(chunks, embeddings)
    store.save_local(str(INDEX_DIR))
    return store


def retrieve_context(query: str, k: int = 3) -> str:
    """Return top-k relevant FAQ/price chunks formatted as plain text."""
    store = get_vector_store()
    results = store.similarity_search(query, k=k)
    return "\n\n".join(
        f"[{doc.metadata.get('source', 'doc')}]\n{doc.page_content}" for doc in results
    )
