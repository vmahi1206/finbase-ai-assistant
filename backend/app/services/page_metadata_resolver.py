"""
Verified PDF Page Metadata Resolver for FinBase RAG

The existing 1,254 indexed chunks all carry page_start=1/page_end=1/source_pages=[1],
which is a verified metadata error (see docs/phase7b_retrieval_quality_report.md).

This module derives verified PDF page numbers by matching chunk text anchors against
the original, unmodified PDFs. It performs query-time metadata resolution only:
embeddings and ChromaDB are NOT rebuilt or modified.

Used to correct source citations and page-match evaluation.
"""

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Optional

project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
if str(project_root / "backend") not in sys.path:
    sys.path.insert(0, str(project_root / "backend"))


DEFAULT_PDF_DIR = Path("backend/data")
DEFAULT_METADATA_PATH = Path("backend/data/embeddings/embedding_metadata.jsonl")
DEFAULT_CACHE_PATH = Path("backend/data/processed/verified_page_mapping.json")


def normalize_text(text: str) -> str:
    """Normalize text for PDF anchor matching."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]", " ", (text or "").lower())).strip()


class PageMetadataResolver:
    """Resolves verified PDF page numbers for each chunk_id."""

    def __init__(
        self,
        pdf_dir: Path = DEFAULT_PDF_DIR,
        metadata_path: Path = DEFAULT_METADATA_PATH,
        cache_path: Path = DEFAULT_CACHE_PATH,
    ):
        self.pdf_dir = Path(pdf_dir)
        self.metadata_path = Path(metadata_path)
        self.cache_path = Path(cache_path)
        self._mapping: Optional[Dict[str, int]] = None
        self._stats: Dict[str, Any] = {}

    @property
    def stats(self) -> Dict[str, Any]:
        self.get_mapping()
        return self._stats

    def get_mapping(self) -> Dict[str, int]:
        """Return chunk_id -> verified 1-based PDF page number mapping."""
        if self._mapping is not None:
            return self._mapping

        if self.cache_path.exists():
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
            self._mapping = data.get("mapping", {})
            self._stats = data.get("stats", {})
            return self._mapping

        import fitz

        pdf_pages: Dict[str, list] = {}
        for i in range(1, 7):
            filename = f"sample_{i}.pdf"
            path = self.pdf_dir / filename
            if not path.exists():
                continue
            doc = fitz.open(path)
            pdf_pages[filename] = [
                (page.number + 1, normalize_text(page.get_text())) for page in doc
            ]
            doc.close()

        mapping: Dict[str, int] = {}
        matched_by_type: Dict[str, int] = {}
        unmatched_by_type: Dict[str, int] = {}
        metadata = []
        with open(self.metadata_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    metadata.append(json.loads(line))

        for item in metadata:
            cid = item.get("chunk_id", "")
            filename = item.get("source_filename", "")
            ctype = item.get("content_type", "unknown")
            text = normalize_text(item.get("embedding_text", ""))
            pages = pdf_pages.get(filename, [])
            page_found: Optional[int] = None

            # Pass 1: exact normalized anchor (first 45 words/chars)
            anchor = text[:45]
            if anchor:
                for page_num, page_text in pages:
                    if anchor in page_text:
                        page_found = page_num
                        break

            # Pass 2: 8-word phrase search for reformatted table chunks
            if page_found is None and text:
                words = text.split()
                for start in range(0, min(len(words) - 7, 40), 5):
                    phrase = " ".join(words[start : start + 8])
                    for page_num, page_text in pages:
                        if phrase in page_text:
                            page_found = page_num
                            break
                    if page_found is not None:
                        break

            if page_found is not None:
                mapping[cid] = page_found
                matched_by_type[ctype] = matched_by_type.get(ctype, 0) + 1
            else:
                unmatched_by_type[ctype] = unmatched_by_type.get(ctype, 0) + 1

        self._mapping = mapping
        self._stats = {
            "total_chunks": len(metadata),
            "verified_count": len(mapping),
            "unverified_count": len(metadata) - len(mapping),
            "matched_by_type": matched_by_type,
            "unmatched_by_type": unmatched_by_type,
            "method": "normalized anchor match against original PDFs + 8-word phrase fallback",
            "embeddings_modified": False,
            "vector_store_rebuilt": False,
        }
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(
            json.dumps({"mapping": mapping, "stats": self._stats}, indent=2),
            encoding="utf-8",
        )
        return mapping

    def apply(self, chunk: Dict[str, Any]) -> Dict[str, Any]:
        """Return a copy of chunk dict with verified page metadata applied."""
        cid = chunk.get("chunk_id", "")
        if cid in self.get_mapping():
            page = self._mapping[cid]
            enriched = dict(chunk)
            enriched["page_start"] = page
            enriched["page_end"] = page
            enriched["source_pages"] = [page]
            enriched["page_verified"] = True
            enriched["verified_source_pages"] = [page]
            enriched["verified_page_number"] = page
            return enriched
        return chunk


_resolver: Optional[PageMetadataResolver] = None


def get_resolver() -> PageMetadataResolver:
    global _resolver
    if _resolver is None:
        _resolver = PageMetadataResolver()
    return _resolver


if __name__ == "__main__":
    resolver = PageMetadataResolver()
    resolver.get_mapping()
    print(json.dumps(resolver.stats, indent=2))
