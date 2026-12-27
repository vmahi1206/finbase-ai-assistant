"""
Modular PDF Document Loader for FinBase Financial Knowledge Base

Uses PyMuPDF (fitz) to load and extract text content from the six financial PDFs.
Table extraction is handled separately using pdfplumber (see table_extractor.py).
Preserves metadata for each content block enabling traceable chunking and retrieval.

DO NOT modify original PDFs. Designed for Python 3.11 with PyMuPDF 2.3 and pdfplumber 0.11.11.
"""

from pathlib import Path
from typing import List, Dict, Any, Optional
import fitz  # PyMuPDF


# Configuration
DATA_DIR = Path("backend/data")
PDF_FILES = [
    "sample_1.pdf",  # Fixed Deposits & Wealth Products
    "sample_2.pdf",  # Payments, UPI & Refund Settlement
    "sample_3.pdf",  # Credit Cards
    "sample_4.pdf",  # Savings Accounts & Banking Operations
    "sample_5.pdf",  # Personal Loans
    "sample_6.pdf",  # KYC, Compliance & Security
]

# Document metadata mapped by filename
DOCUMENT_METADATA = {
    "sample_1.pdf": {
        "document_title": "FinBase Fixed Deposits & Wealth Products Master Guidelines",
        "document_code": "FB-POL-FDW-2026-V3",
        "category": "Fixed Deposits & Wealth Products",
        "effective_date": "October 1, 2026",
    },
    "sample_2.pdf": {
        "document_title": "FinBase Payments, UPI & Refund Settlement SOP",
        "document_code": "FB-SOP-PAY-2026-V4",
        "category": "Payments, UPI & Refund Settlement",
        "effective_date": "October 1, 2026",
    },
    "sample_3.pdf": {
        "document_title": "FinBase Credit Cards Comprehensive Handbook & Cardholder Agreement",
        "document_code": "FB-POL-CC-2026-V5",
        "category": "Credit Cards",
        "effective_date": "October 1, 2026",
    },
    "sample_4.pdf": {
        "document_title": "FinBase Digital Savings Accounts & Banking Operations Manual",
        "document_code": "FB-POL-SAV-2026-V3",
        "category": "Savings Accounts & Banking Operations",
        "effective_date": "October 1, 2026",
    },
    "sample_5.pdf": {
        "document_title": "FinBase Personal Loans Master Policy & Operational Manual",
        "document_code": "FB-POL-PL-2026-V4",
        "category": "Personal Loans",
        "effective_date": "October 1, 2026",
    },
    "sample_6.pdf": {
        "document_title": "FinBase KYC Verification, Compliance & Security Master Document",
        "document_code": "FB-POL-KYC-SEC-2026-V5",
        "category": "KYC, Compliance & Security",
        "effective_date": "October 1, 2026",
    },
}


class DocumentBlock:
    """Represents a single extractable content block with full metadata."""

    def __init__(
        self,
        source_filename: str,
        document_title: str,
        document_code: str,
        category: str,
        effective_date: str,
        page_number: int,
        section_number: Optional[str] = None,
        section_title: Optional[str] = None,
        subsection: Optional[str] = None,
        content_type: str = "text",
        block_id: Optional[str] = None,
        original_text: Optional[str] = None,
        table_data: Optional[List[List[str]]] = None,
        table_identifier: Optional[str] = None,
    ):
        self.source_filename = source_filename
        self.document_title = document_title
        self.document_code = document_code
        self.category = category
        self.effective_date = effective_date
        self.page_number = page_number  # 1-based for citations
        self.section_number = section_number
        self.section_title = section_title
        self.subsection = subsection
        self.content_type = content_type
        self.block_id = block_id or f"{source_filename}_p{page_number}"
        self.original_text = original_text
        self.table_data = table_data
        self.table_identifier = table_identifier

    def to_dict(self) -> Dict[str, Any]:
        """Convert block to dictionary for JSON serialization."""
        return {
            "source_filename": self.source_filename,
            "document_title": self.document_title,
            "document_code": self.document_code,
            "category": self.category,
            "effective_date": self.effective_date,
            "page_number": self.page_number,
            "section_number": self.section_number,
            "section_title": self.section_title,
            "subsection": self.subsection,
            "content_type": self.content_type,
            "block_id": self.block_id,
            "original_text": self.original_text,
            "table_data": self.table_data,
            "table_identifier": self.table_identifier,
        }

    def __repr__(self):
        return f"DocumentBlock(p{self.page_number}, {self.content_type}, {self.category})"


class DocumentLoader:
    """Loads and extracts content from FinBase financial PDF documents.

    Uses PyMuPDF for text extraction.
    """

    def __init__(self, data_dir: Path = DATA_DIR):
        self.data_dir = Path(data_dir)
        self.documents: Dict[str, Any] = {}
        self.blocks: List[DocumentBlock] = []
        self._loaded = False

    def load_all_documents(self) -> List[DocumentBlock]:
        """Load all six PDF documents and extract text content blocks.

        Returns:
            List of DocumentBlock instances, one per page (text content only).
            Tables are extracted separately by table_extractor.py.
        """
        self.blocks = []
        self.documents = {}

        for pdf_file in PDF_FILES:
            self._load_single_document(pdf_file)

        self._loaded = True
        return self.blocks

    def _load_single_document(self, pdf_filename: str) -> None:
        """Load a single PDF document and extract its text content blocks.

        Args:
            pdf_filename: Name of the PDF file (e.g., "sample_1.pdf").
        """
        pdf_path = self.data_dir / pdf_filename

        if not pdf_path.exists():
            print(f"PDF not found: {pdf_path}")
            return

        document_metadata = DOCUMENT_METADATA.get(pdf_filename, {
            "document_title": pdf_filename.replace(".pdf", ""),
            "document_code": "UNKNOWN",
            "category": "Unknown",
            "effective_date": "Unknown",
        })

        try:
            doc = fitz.open(pdf_path)
        except Exception as e:
            print(f"Failed to open {pdf_filename}: {e}")
            return

        # Store document-level info BEFORE closing
        self.documents[pdf_filename] = {
            "total_pages": len(doc),
            "metadata": document_metadata,
            "filename": pdf_filename,
        }

        # Extract text page by page
        for page_num in range(len(doc)):
            page = doc[page_num]
            page_number = page_num + 1  # 1-based for citations

            # Extract raw text using PyMuPDF
            raw_text = page.get_text("text")

            # Create a text content block for this page
            text_block = DocumentBlock(
                source_filename=pdf_filename,
                document_title=document_metadata["document_title"],
                document_code=document_metadata["document_code"],
                category=document_metadata["category"],
                effective_date=document_metadata["effective_date"],
                page_number=page_number,
                content_type="text",
                original_text=raw_text,
                block_id=f"{pdf_filename}_p{page_number}_text",
            )
            self.blocks.append(text_block)

        doc.close()

        block_count = sum(
            1 for b in self.blocks if b.source_filename == pdf_filename
        )
        print(f"Loaded {pdf_filename}: {block_count} text blocks")

    def get_blocks(self) -> List[DocumentBlock]:
        """Return all extracted document blocks."""
        return self.blocks

    def get_document_blocks(self, filename: str) -> List[DocumentBlock]:
        """Return blocks for a specific PDF filename."""
        return [b for b in self.blocks if b.source_filename == filename]

    def get_blocks_by_category(self, category: str) -> List[DocumentBlock]:
        """Return blocks matching a specific financial category."""
        return [b for b in self.blocks if b.category == category]

    def get_metadata(self, filename: str) -> Optional[Dict[str, Any]]:
        """Return document metadata for a given PDF filename."""
        return self.documents.get(filename)


def test_loader():
    """Test function to verify the loader works correctly."""
    loader = DocumentLoader()
    blocks = loader.load_all_documents()
    print(f"\nTotal text blocks extracted: {len(blocks)}")
    print(f"Expected: 152 blocks (one per page across 6 PDFs)")

    # Count by category
    categories = {}
    for b in blocks:
        cat = b.category
        categories[cat] = categories.get(cat, 0) + 1
    print(f"Blocks by category: {categories}")

    # Print first 3 blocks as examples
    print("\n--- First 5 blocks ---")
    for i, block in enumerate(blocks[:5]):
        print(f"Block {i+1}: {block}")
        print(f"  page_number: {block.page_number}")
        print(f"  content_type: {block.content_type}")
        print(f"  original_text length: {len(block.original_text) if block.original_text else 0}")
        preview = block.original_text[:100].replace("\n", " ") if block.original_text else ""
        print(f"  original_text preview: {preview}...")


if __name__ == "__main__":
    test_loader()