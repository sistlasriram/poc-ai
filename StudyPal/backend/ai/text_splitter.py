def split_text(pages: list[dict], chunk_size: int = 900, overlap: int = 150) -> list[dict]:
    chunks = []
    for page in pages:
        text = page["text"]
        start = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            chunk = text[start:end].strip()
            if chunk:
                chunks.append({"text": chunk, "page": page["page"]})
            start = end - overlap if end - overlap > start else end
    return chunks
