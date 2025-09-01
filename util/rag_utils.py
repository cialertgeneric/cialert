import os
from pathlib import Path
import chromadb
from chromadb.utils import embedding_functions
from langchain.text_splitter import MarkdownTextSplitter
from PyPDF2 import PdfReader
import openai
import streamlit as st
import json

# -------------------------
# CHROMA DB SETUP
# -------------------------
CHROMA_DIR = "data/chroma_db"
COLLECTION_NAME = "internal_kb"

client = chromadb.PersistentClient(path=CHROMA_DIR)
ef = embedding_functions.OpenAIEmbeddingFunction(
        api_key=st.secrets["OPENAI_API_KEY"],
        model_name="text-embedding-ada-002"
    )

if COLLECTION_NAME in [c.name for c in client.list_collections()]:
    collection = client.get_collection(name=COLLECTION_NAME, embedding_function=ef)
else:
    ef = embedding_functions.OpenAIEmbeddingFunction(
        api_key=st.secrets["OPENAI_API_KEY"],
        model_name="text-embedding-ada-002"
    )
    collection = client.create_collection(
        name=COLLECTION_NAME,
        embedding_function=ef
    )

# -------------------------
# UTILITIES
# -------------------------
def read_file(file_path: str) -> str:
    ext = Path(file_path).suffix.lower()
    if ext == ".pdf":
        text = ""
        with open(file_path, "rb") as f:
            reader = PdfReader(f)
            for page in reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
        return text
    elif ext in [".md", ".txt"]:
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()
    else:
        raise ValueError(f"Unsupported file type: {ext}")

def chunk_text_smart(text: str, chunk_size: int = 2000, chunk_overlap: int = 200) -> list:
    splitter = MarkdownTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap
    )
    return splitter.split_text(text)

def enrich_metadata(chunk_text: str) -> dict:
    prompt = f"""
    Extract key metadata from the following text. 
    Return strictly in JSON format with keys:
    topic, keywords (list of keywords), summary (short), entities (list).
    
    Text:
    {chunk_text}
    """
    try:
        response = openai.ChatCompletion.create(
            model="gpt-4",
            messages=[{"role": "user", "content": prompt}],
            temperature=0
        )
        content = response.choices[0].message.content.strip()
        metadata = json.loads(content)
    except Exception as e:
        print("Metadata enrichment failed:", e)
        metadata = {}
    metadata["source"] = str(chunk_text[:50])
    return metadata

# -------------------------
# MAIN FUNCTIONS
# -------------------------
def add_document(file_path: str, doc_id=None, enrich=True):
    text = read_file(file_path)
    chunks = chunk_text_smart(text)
    ids = [f"{doc_id}_{i}" if doc_id else f"{Path(file_path).stem}_{i}" for i in range(len(chunks))]

    if enrich:
        metadatas = [enrich_metadata(c) for c in chunks]
    else:
        metadatas = [{"source": file_path} for _ in chunks]

    collection.add(
        documents=chunks,
        metadatas=metadatas,
        ids=ids
    )
    print(f"✅ Stored {len(chunks)} chunks from {file_path}")

def get_full_knowledge_base(merge: bool = True, sort_by: str = "id", chunk_overlap: int = 200):
    """
    Retrieve the entire knowledge base, with optional merging that factors out chunk overlap.
    
    Args:
        merge (bool): If True, returns one big merged string. 
                      If False, returns a list of (id, metadata, document).
        sort_by (str): Field to sort by ("id" or "source").
        chunk_overlap (int): Expected overlap between consecutive chunks.
    
    Returns:
        str | list: Merged string if merge=True, else list of tuples.
    """
    result = collection.get(include=["metadatas", "documents"])
    ids = result["ids"]
    metadatas = result["metadatas"]
    documents = result["documents"]

    records = list(zip(ids, metadatas, documents))

    # Sort records for consistency
    if sort_by == "id":
        records.sort(key=lambda x: x[0])  # sort by id string
    elif sort_by == "source" and all("source" in m for m in metadatas):
        records.sort(key=lambda x: str(x[1].get("source", "")))

    if not merge:
        return records

    # Merge while trimming overlaps
    merged_parts = []
    last_tail = ""
    for _, _, doc in records:
        # if this chunk starts with the tail of the previous, trim it
        if last_tail and doc.startswith(last_tail):
            merged_parts.append(doc[chunk_overlap:])
        else:
            merged_parts.append(doc)
        # update last_tail for next iteration
        last_tail = doc[-chunk_overlap:] if len(doc) >= chunk_overlap else doc

    return "\n\n".join(merged_parts).strip()

def retrieve(query: str, top_k: int = 5):
    """
    Retrieve top_k documents from the KB along with metadata and similarity scores.
    """
    results = collection.query(
        query_texts=[query],
        n_results=top_k
    )

    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]  # smaller distance = more similar

    # Convert distance to similarity score (optional scaling)
    scores = [1 - d for d in distances] if distances else [None] * len(docs)

    return list(zip(docs, metas, scores))

def delete_document(doc_id: str = None, metadata_filter: dict = None):
    """
    Delete document(s) from the collection.
    Provide either a doc_id or a metadata_filter.
    """
    if doc_id:
        collection.delete(ids=[doc_id])
        print(f"🗑️ Deleted document with ID: {doc_id}")
    elif metadata_filter:
        collection.delete(where=metadata_filter)
        print(f"🗑️ Deleted documents matching metadata filter: {metadata_filter}")
    else:
        raise ValueError("Provide either doc_id or metadata_filter to delete documents.")

def list_documents():
    """
    Returns a list of all documents in the collection with their metadata and IDs.
    """
    result = collection.get()  # no 'ids' in include
    ids = result["ids"]
    metadatas = result["metadatas"]
    documents = result["documents"]
    return list(zip(ids, metadatas, documents))

