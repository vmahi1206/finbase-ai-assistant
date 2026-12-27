"""
Document Preprocessing Script for FinBase Financial PDFs

Uses the reusable document_loader.py and text_preprocessor.py modules
to clean and preprocess all six financial PDFs.

Output goes to backend/data/processed/ directory.
"""

import json
import sys
from pathlib import Path

# Add the project root to path so we can import backend modules
project_root = Path.cwd()
sys.path.insert(0, str(project_root / "backend"))

from app.services.document_loader import DocumentLoader
from app.services.text_preprocessor import preprocess_text


def main():
    """Main preprocessing function - process all six financial PDFs through the pipeline."""
    
    project_root = Path.cwd()
    data_dir = project_root / "backend" / "data"
    processed_dir = project_root / "backend" / "data" / "processed"
    
    # Create output directory
    processed_dir.mkdir(parents=True, exist_ok=True)
    
    print("=" * 70)
    print("FINBASE DOCUMENT PREPROCESSING")
    print("=" * 70)
    
    # Step 1: Load all documents
    print("\nStep 1: Loading all six PDF documents...")
    loader = DocumentLoader()
    blocks = loader.load_all_documents()
    print(f"  Loaded {len(blocks)} text blocks from {len(loader.documents)} PDFs")
    
    # Step 2: Preprocess each block's text
    print("\nStep 2: Preprocessing text blocks...")
    preprocessed_blocks = []
    
    for i, block in enumerate(blocks):
        original_text = block.original_text if block.original_text else ""
        
        # Preprocess the text
        result = preprocess_text(original_text)
        
        # Update the block with cleaned text and metadata
        block.cleaned_text = result["cleaned_text"]
        block.preprocessing_metadata = result
        
        # Preserve original text for traceability
        block.original_text_preserved = original_text
        
        # Track flags
        block.preprocessing_flags = result.get("flags", [])
        block.square_rupee_flags = result.get("square_rupee_flags", 0)
        
        preprocessed_blocks.append(block)
        
        if (i + 1) % 25 == 0 or i < 3:
            print(f"  Processed block {i+1}/{len(blocks)} (Page {block.page_number})")
            if result.get("has_square_rupee_issue", False):
                print(f"    Square Rs symbol issue flagged for review")
            if result.get("total_flags", 0) > 0:
                print(f"    {result['total_flags']} flags generated")
    
    print(f"  Preprocessed all {len(preprocessed_blocks)} blocks")
    
    # Step 3: Write JSONL output
    print("\nStep 3: Writing JSONL output...")
    jsonl_path = processed_dir / "documents.jsonl"
    with open(jsonl_path, "w", encoding="utf-8") as f:
        for block in preprocessed_blocks:
            record = {
                "block_id": block.block_id,
                "source_filename": block.source_filename,
                "document_title": block.document_title,
                "document_code": block.document_code,
                "category": block.category,
                "effective_date": block.effective_date,
                "page_number": block.page_number,
                "content_type": block.content_type,
                "original_text": block.original_text_preserved,
                "cleaned_text": block.cleaned_text,
                "metadata": {
                    "section_number": block.section_number,
                    "subsection": block.subsection,
                },
                "preprocessing": block.preprocessing_metadata,
                "flags": block.preprocessing_flags,
                "square_rupee_flags": block.square_rupee_flags,
            }
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    
    print(f"  -> Wrote {jsonl_path}")
    
    # Step 4: Write preprocessing report
    print("\nStep 4: Writing preprocessing report...")
    
    # Aggregate statistics properly across ALL blocks
    total_blocks = len(preprocessed_blocks)
    total_original_chars = sum(len(b.original_text_preserved) if b.original_text_preserved else 0 for b in preprocessed_blocks)
    total_cleaned_chars = sum(len(b.cleaned_text) if b.cleaned_text else 0 for b in preprocessed_blocks)
    
    # Aggregate flags properly
    total_flags = 0
    total_square_rupee = 0
    blocks_with_flags = 0
    blocks_with_rupee_issue = 0
    flag_categories = set()
    
    for b in preprocessed_blocks:
        meta = b.preprocessing_metadata
        tf = meta.get("total_flags", 0)
        srf = meta.get("square_rupee_flags", 0)
        total_flags += tf
        total_square_rupee += srf
        if tf > 0:
            blocks_with_flags += 1
        if meta.get("has_square_rupee_issue", False):
            blocks_with_rupee_issue += 1
        for cat in meta.get("flag_categories", []):
            flag_categories.add(cat)
    
    reduction = ((total_original_chars - total_cleaned_chars) / total_original_chars * 100) if total_original_chars > 0 else 0
    
    report_lines = []
    report_lines.append("# FinBase Document Preprocessing Report")
    report_lines.append("")
    report_lines.append("## Overview")
    report_lines.append(f"- **Blocks Processed:** {total_blocks}")
    report_lines.append(f"- **Original Text Characters:** {total_original_chars:,}")
    report_lines.append(f"- **Cleaned Text Characters:** {total_cleaned_chars:,}")
    report_lines.append(f"- **Character Reduction:** {reduction:.1f}%")
    report_lines.append(f"- **Total Flags Generated:** {total_flags}")
    report_lines.append(f"- **Blocks with Flags:** {blocks_with_flags}/{total_blocks}")
    report_lines.append(f"- **Blocks with Rs Symbol Issues:** {blocks_with_rupee_issue}/{total_blocks}")
    report_lines.append("")
    report_lines.append("## Per-Block Details")
    report_lines.append("")
    
    for block in preprocessed_blocks:
        report_lines.append(f"### {block.source_filename} — Page {block.page_number} ({block.category})")
        report_lines.append(f"- **Block ID:** {block.block_id}")
        orig_len = len(block.original_text_preserved) if block.original_text_preserved else 0
        clean_len = len(block.cleaned_text) if block.cleaned_text else 0
        report_lines.append(f"- **Original Text Length:** {orig_len} chars")
        report_lines.append(f"- **Cleaned Text Length:** {clean_len} chars")
        report_lines.append(f"- **Operations Performed:** {block.preprocessing_metadata.get('operations_performed', 0)}")
        report_lines.append(f"- **Total Flags:** {block.preprocessing_metadata.get('total_flags', 0)}")
        report_lines.append(f"- **Square Rs Issues:** {block.preprocessing_metadata.get('square_rupee_flags', 0)}")
        report_lines.append("")
    
    report_lines.append("## Flag Summary")
    report_lines.append("- Comma-separated large numbers: May be Rs amounts; verify during review")
    report_lines.append("- Isolated percentages: Percentages without clear rate context; review required")
    report_lines.append("- Square Rs symbol: PyMuPDF rendering issue; do not auto-correct")
    report_lines.append("- Rupee symbol present: Explicit ₹ symbol detected in text")
    report_lines.append("- Flag categories detected: " + ", ".join(sorted(flag_categories)) if flag_categories else "None")
    report_lines.append("- Preserved financial data: All amounts, percentages, and currency symbols retained")
    report_lines.append("- No financial values removed or corrected: Per assignment requirements")
    report_lines.append("")
    
    report_path = processed_dir / "preprocessing_report.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(report_lines))
    print(f"  -> Wrote {report_path}")
    
    # Step 5: Write summary JSON
    print("\nStep 5: Writing summary JSON...")
    summary = {
        "total_blocks": total_blocks,
        "total_original_characters": total_original_chars,
        "total_cleaned_characters": total_cleaned_chars,
        "character_reduction_pct": round(reduction, 1) if total_original_chars > 0 else 0,
        "total_flags": total_flags,
        "blocks_with_flags": blocks_with_flags,
        "total_square_rupee_flags": total_square_rupee,
        "blocks_with_rupee_issue": blocks_with_rupee_issue,
        "flag_categories": sorted(list(flag_categories)),
        "processed_by": "TextPreprocessor v2.0 - conservative cleaning preserving all financial data",
        "constraints_observed": [
            "No financial values removed or corrected",
            "No automatic Rs symbol replacement",
            "No guesswork on ambiguous amounts",
            "Section headings preserved",
            "Financial figures retained with original formatting",
            "Cleaned text never longer than original text",
        ],
    }
    
    summary_path = processed_dir / "preprocessing_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"  -> Wrote {summary_path}")
    
    # Final summary
    print("\n" + "=" * 70)
    print("PREPROCESSING COMPLETE")
    print("=" * 70)
    print(f"  Blocks processed: {total_blocks}")
    print(f"  Flags generated: {total_flags}")
    print(f"  Blocks with flags: {blocks_with_flags}")
    print(f"  Rs symbol issues: {blocks_with_rupee_issue}")
    print(f"  Output files:")
    print(f"    - {jsonl_path}")
    print(f"    - {report_path}")
    print(f"    - {summary_path}")
    print("\nAll financial data preserved. No values corrected or removed.")


if __name__ == "__main__":
    main()