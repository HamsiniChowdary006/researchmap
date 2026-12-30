"""Download one arXiv paper and extract its text into the local cache."""

from __future__ import annotations

import argparse
from pathlib import Path

import fitz
import requests


DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "pdfs"


def normalized_id(arxiv_id: str) -> str:
    return arxiv_id.replace("/", "_").replace(".", "_")


def ingest_paper(arxiv_id: str) -> tuple[Path, str, str]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    paper_id = normalized_id(arxiv_id)
    pdf_path = DATA_DIR / f"{paper_id}.pdf"
    text_path = DATA_DIR / f"{paper_id}.txt"
    if not pdf_path.exists():
        response = requests.get(f"https://arxiv.org/pdf/{arxiv_id}", timeout=(10, 45))
        response.raise_for_status()
        pdf_path.write_bytes(response.content)

    # Extraction only sends ~36k chars to Gemini, so stop parsing once we
    # have enough head text, plus the last page (limitations/conclusion).
    with fitz.open(pdf_path) as document:
        parts: list[str] = []
        total = 0
        last_read = -1
        for index, page in enumerate(document):
            page_text = page.get_text()
            parts.append(page_text)
            total += len(page_text)
            last_read = index
            if total >= 32000:
                break
        if document.page_count > 1 and last_read < document.page_count - 1:
            parts.append(document[document.page_count - 1].get_text())
    text = "\n".join(parts)[:40000]
    source = "pdf"
    if len(text.strip()) < 1000:
        response = requests.get(f"https://export.arxiv.org/api/query?id_list={arxiv_id}", timeout=30)
        response.raise_for_status()
        text = response.text
        source = "arxiv_api_fallback"
    text_path.write_text(text, encoding="utf-8")
    return text_path, text, source


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arxiv_id")
    arguments = parser.parse_args()
    path, text, source = ingest_paper(arguments.arxiv_id)
    print(f"CACHE_PATH={path}")
    print(f"TEXT_SOURCE={source}")
    print(f"TEXT_LENGTH={len(text)}")
    print("TEXT_SNIPPET=" + " ".join(text.split())[:500])


if __name__ == "__main__":
    main()
