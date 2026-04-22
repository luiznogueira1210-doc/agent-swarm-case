import chromadb, csv
from pathlib import Path

PERSIST_DIR = str(Path(__file__).parent / "chroma_db")

client = chromadb.PersistentClient(path=PERSIST_DIR)  # use the variable
col = client.get_collection("infinitepay_docs")
data = col.get()

with open("rag_export.csv", "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(["id", "source", "content"])
    for id_, doc, meta in zip(data["ids"], data["documents"], data["metadatas"]):
        writer.writerow([id_, meta.get("source", ""), doc])

print(f"Exported {len(data['ids'])} chunks to rag_export.csv")