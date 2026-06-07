#!/usr/bin/env python
"""
索引白皮书到 ChromaDB：扫描 data/documents/ 下的 PDF，
切分 → 嵌入 → 存入 ChromaDB 持久化。

首次运行自动下载 fastembed 嵌入模型（~130MB）。
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.rag.loader import load_all_pdfs
from src.rag.embedder import embed_texts
from src.rag.chroma_store import get_white_papers_collection
import config


def main():
    pdf_dir = config.DOCUMENTS_DIR
    pdfs = list(pdf_dir.glob("*.pdf"))

    if not pdfs:
        print(f"[ERROR] 未在 {pdf_dir} 找到任何 PDF 文件")
        print("请将行业白皮书/研究报告 PDF 放入此目录后重试。")
        return

    print(f"Found {len(pdfs)} PDF(s):")
    for p in pdfs:
        print(f"  - {p.name} ({p.stat().st_size / 1024:.0f} KB)")

    print("\nLoading and chunking...")
    docs = load_all_pdfs(pdf_dir)
    if not docs:
        print("[ERROR] 未能从 PDF 中提取到文本")
        return

    total_chunks = sum(len(chunks) for chunks in docs.values())
    print(f"Total chunks: {total_chunks} from {len(docs)} documents")

    print("Embedding (first run will download ~130MB model)...")
    coll = get_white_papers_collection()

    for name, chunks in docs.items():
        print(f"  Embedding {name}: {len(chunks)} chunks...", end=" ", flush=True)
        embeddings = embed_texts(chunks)
        ids = [f"{name}_{i}" for i in range(len(chunks))]
        metadatas = [{"source": name, "chunk_index": i} for i in range(len(chunks))]
        coll.add(
            documents=chunks,
            embeddings=embeddings,
            ids=ids,
            metadatas=metadatas,
        )
        print("done")

    print(f"\nDone! Collection has {coll.count()} total chunks.")
    print("You can now use RAG retrieval in the app.")


if __name__ == "__main__":
    main()
