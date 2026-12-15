import argparse
import os
import re
import time
from pathlib import Path

import chromadb
from chromadb.errors import NotFoundError
from openai import APIError, OpenAI
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DB_DIR = ROOT / "chroma_db"
PROMPT_PATH = ROOT / "prompts" / "rag_prompt.txt"
COLLECTION = "rag_kb"
CHUNK_SIZE = 500
CHUNK_OVERLAP = 80
TOP_K = 3


def load_documents():
    for path in sorted(DATA_DIR.iterdir()):
        if not path.is_file():
            continue
        if path.suffix.lower() == ".txt":
            content = path.read_text(encoding="utf-8-sig")
        elif path.suffix.lower() == ".pdf":
            content = "\n\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
        else:
            continue
        if content.strip():
            yield path.name, content


def split_text(text, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            boundary = text.rfind("\n", start + max(size // 2, overlap), end)
            if boundary != -1:
                end = boundary + 1
        chunk = text[start:end].strip()
        if chunk:
            yield chunk
        if end == len(text):
            break
        start = end - overlap


def build():
    started = time.perf_counter()
    documents = list(load_documents())
    records = [
        (f"{source}:{number}", text, {"source": source, "chunk": number})
        for source, content in documents
        for number, text in enumerate(split_text(content), start=1)
    ]
    if not records:
        raise ValueError("data/ 没有可提取文本的 TXT 或 PDF。")
    ids, chunks, metadata = map(list, zip(*records))
    db = chromadb.PersistentClient(path=str(DB_DIR))
    collection = db.get_or_create_collection(COLLECTION)
    previous_ids = set(collection.get(include=[])["ids"])
    collection.upsert(ids=ids, documents=chunks, metadatas=metadata)
    stale_ids = previous_ids.difference(ids)
    if stale_ids:
        collection.delete(ids=sorted(stale_ids))
    print(f"文档：{len(documents)} 份")
    print(f"入库：{len(chunks)} 个片段（分块长度 {CHUNK_SIZE}，重叠 {CHUNK_OVERLAP}）")
    print(f"向量库：{DB_DIR}")
    print(f"构建耗时：{time.perf_counter() - started:.2f} 秒")


def retrieve(question, top_k):
    db = chromadb.PersistentClient(path=str(DB_DIR))
    try:
        collection = db.get_collection(COLLECTION)
    except NotFoundError as error:
        raise ValueError("尚未建库，请先运行 python main.py build。") from error
    count = collection.count()
    if not count:
        raise ValueError("向量库为空，请先运行 python main.py build。")
    hits = {}

    def add_results(results):
        hits.update(
            (id_, (text, meta, distance))
            for id_, text, meta, distance in zip(
                results["ids"][0],
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0],
            )
            if id_ not in hits
        )

    for title in dict.fromkeys(re.findall(r"《([^》]+)》", question)):
        add_results(
            collection.query(
                query_texts=[title], where_document={"$contains": f"《{title}》"}, n_results=1
            )
        )
        if len(hits) >= top_k:
            break
    if len(hits) < top_k:
        add_results(collection.query(query_texts=[question], n_results=min(top_k, count)))
    return list(hits.values())[:top_k]


def render_prompt(path, question, context):
    return path.read_text(encoding="utf-8").format(query=question, context=context)


def generate(prompt):
    base_url = os.environ.get("RAG_BASE_URL", "http://127.0.0.1:8080/v1")
    model = os.environ.get("RAG_MODEL", "qwen3.5-2b")
    with OpenAI(base_url=base_url, api_key="local", timeout=1800, max_retries=0) as client:
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=1024,
            seed=42,
        )
    choice = response.choices[0]
    if choice.finish_reason == "length":
        print("生成达到输出长度上限。")
    return (choice.message.content or "").strip()


def answer(question, top_k, prompt_path):
    if not question.strip():
        raise ValueError("问题不能为空。")
    started = time.perf_counter()
    hits = retrieve(question, top_k)
    print(f"问题：{question}")
    print(f"召回：{len(hits)} 个片段")
    context = []
    for text, meta, distance in hits:
        entry = f"【来源：{meta['source']}，片段 {meta['chunk']}】\n{text}"
        print(f"距离 {distance:.4f} {entry}")
        context.append(entry)
    prompt = render_prompt(prompt_path, question, "\n\n".join(context))
    print(f"\n回答（{prompt_path.name}）：\n{generate(prompt)}")
    print(f"总耗时：{time.perf_counter() - started:.2f} 秒")


def main():
    parser = argparse.ArgumentParser(description="博物馆馆藏 RAG")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("build", help="构建或更新向量库")
    query = commands.add_parser("query", help="查询一次")
    query.add_argument("question")
    chat = commands.add_parser("chat", help="在同一终端连续查询")
    for command in (query, chat):
        command.add_argument("--top-k", type=int, default=TOP_K)
        command.add_argument("--prompt", type=Path, default=PROMPT_PATH)
    args = parser.parse_args()
    if args.command == "build":
        build()
        return
    if args.top_k < 1:
        parser.error("--top-k 必须大于零")
    if args.command == "query":
        answer(args.question, args.top_k, args.prompt)
        return
    try:
        while (question := input("\n问题（exit 退出）> ").strip()) != "exit":
            if question:
                answer(question, args.top_k, args.prompt)
    except (EOFError, KeyboardInterrupt):
        print()


if __name__ == "__main__":
    try:
        main()
    except (APIError, OSError, ValueError) as error:
        raise SystemExit(f"实验运行失败：{error}") from error
