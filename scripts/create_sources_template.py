"""
Script: create_sources_template.py
===================================
Generates a pre-formatted ``sources.xlsx`` template with:
  - A "Sources" sheet with all required + optional columns
  - Three example rows (one per source type: file, url, text)
  - Column header styling for clarity

Run:
    python scripts/create_sources_template.py
    python scripts/create_sources_template.py --output my_sources.xlsx
"""

from __future__ import annotations

import argparse
import os
import sys


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a sources.xlsx template")
    parser.add_argument(
        "--output",
        default="sources.xlsx",
        help="Output file path (default: sources.xlsx)",
    )
    args = parser.parse_args()

    try:
        import openpyxl
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        print("ERROR: openpyxl is required.  Install with: pip install openpyxl")
        sys.exit(1)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sources"

    # ── Column definitions ────────────────────────────────────────────────────
    columns = [
        # (header, width, description)
        ("source_id",    22, "Unique ID for this source (no spaces recommended)"),
        ("source_type",  14, "file | url | text"),
        ("source",       50, "File path / URL / raw text content"),
        ("title",        30, "Human-readable title"),
        ("description",  45, "Short description of the content"),
        ("category",     20, "Logical grouping (e.g. HR Policy, Product FAQ)"),
        ("tags",         30, "Comma-separated tags (e.g. benefits,leave,us)"),
        ("language",     12, "ISO-639-1 code (e.g. en, es, fr)"),
        ("author",       20, "Content author or owner team"),
        ("version",      12, "Document version (e.g. 1.0, 2024-Q3)"),
        ("last_updated", 15, "Last updated date (YYYY-MM-DD)"),
    ]

    header_fill  = PatternFill("solid", fgColor="1F4E79")   # dark blue
    header_font  = Font(color="FFFFFF", bold=True, size=11)
    notes_fill   = PatternFill("solid", fgColor="D9E1F2")   # light blue
    required_fill = PatternFill("solid", fgColor="2E75B6")  # medium blue

    # ── Row 1: Column notes (description row) ────────────────────────────────
    for col_idx, (_, _, desc) in enumerate(columns, start=1):
        cell = ws.cell(row=1, column=col_idx, value=desc)
        cell.fill = notes_fill
        cell.font = Font(italic=True, color="1F3864", size=9)
        cell.alignment = Alignment(wrap_text=True, vertical="top")

    ws.row_dimensions[1].height = 32

    # ── Row 2: Headers ────────────────────────────────────────────────────────
    required_cols = {"source_id", "source_type", "source"}
    for col_idx, (header, _, _) in enumerate(columns, start=1):
        cell = ws.cell(row=2, column=col_idx, value=header)
        cell.fill = required_fill if header in required_cols else header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    ws.row_dimensions[2].height = 22

    # ── Set column widths ─────────────────────────────────────────────────────
    for col_idx, (_, width, _) in enumerate(columns, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    # ── Example data rows (start at row 3) ───────────────────────────────────
    examples = [
        {
            "source_id":    "hr-benefits-policy-2024",
            "source_type":  "file",
            "source":       "data/files/hr_benefits_policy_2024.pdf",
            "title":        "HR Benefits Policy 2024",
            "description":  "Comprehensive guide to employee benefits for FY2024",
            "category":     "HR Policy",
            "tags":         "benefits,health,leave,compensation",
            "language":     "en",
            "author":       "People Operations Team",
            "version":      "3.2",
            "last_updated": "2024-01-15",
        },
        {
            "source_id":    "product-faq-returns",
            "source_type":  "url",
            "source":       "https://help.example.com/returns-policy",
            "title":        "Returns & Refunds FAQ",
            "description":  "Customer-facing FAQ on the returns and refunds process",
            "category":     "Customer Support",
            "tags":         "returns,refunds,shipping,faq",
            "language":     "en",
            "author":       "Support Team",
            "version":      "",
            "last_updated": "2024-03-01",
        },
        {
            "source_id":    "custom-greeting-response",
            "source_type":  "text",
            "source":       (
                "## Welcome to Our Assistant\n\n"
                "Hello! I'm your AI assistant.  I can help you with:\n\n"
                "- Product information and availability\n"
                "- Order tracking and returns\n"
                "- HR policies and benefits\n\n"
                "Just ask me anything!"
            ),
            "title":        "Assistant Introduction",
            "description":  "Custom greeting shown when users start a conversation",
            "category":     "Custom",
            "tags":         "greeting,intro,custom",
            "language":     "en",
            "author":       "Admin",
            "version":      "1.0",
            "last_updated": "2024-01-01",
        },
    ]

    col_names = [c[0] for c in columns]
    for row_idx, example in enumerate(examples, start=3):
        for col_idx, col_name in enumerate(col_names, start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=example.get(col_name, ""))
            cell.alignment = Alignment(vertical="top", wrap_text=(col_name == "source"))
        ws.row_dimensions[row_idx].height = 40 if row_idx == 5 else 20

    # ── Freeze panes below header ─────────────────────────────────────────────
    ws.freeze_panes = "A3"

    # ── Add a "Legend" sheet ──────────────────────────────────────────────────
    legend_ws = wb.create_sheet("Legend")
    legend_ws.column_dimensions["A"].width = 18
    legend_ws.column_dimensions["B"].width = 60

    legend_ws["A1"] = "Field"
    legend_ws["B1"] = "Description"
    legend_ws["A1"].font = Font(bold=True)
    legend_ws["B1"].font = Font(bold=True)

    legend_data = [
        ("source_id",    "REQUIRED. Unique identifier, no spaces (e.g. hr-policy-2024)"),
        ("source_type",  "REQUIRED. One of: file | url | text"),
        ("source",       "REQUIRED. File path, public URL, or raw text/markdown"),
        ("title",        "Optional. Human-readable document title"),
        ("description",  "Optional. Short summary (used in metadata for RAG context)"),
        ("category",     "Optional. Logical domain (HR, Product, Support, …)"),
        ("tags",         "Optional. Comma-separated tags for filtering"),
        ("language",     "Optional. ISO-639-1 language code (default: en)"),
        ("author",       "Optional. Author or owning team"),
        ("version",      "Optional. Version string"),
        ("last_updated", "Optional. Date in YYYY-MM-DD format"),
        ("",             ""),
        ("source_type: file",   "PDF (.pdf) or Word (.docx/.doc) file path"),
        ("source_type: url",    "Publicly accessible http/https URL to scrape"),
        ("source_type: text",   "Inline Markdown/plain text OR path to .txt/.md file"),
    ]

    for row_idx, (field, desc) in enumerate(legend_data, start=2):
        legend_ws.cell(row=row_idx, column=1, value=field)
        legend_ws.cell(row=row_idx, column=2, value=desc)

    # ── Save ─────────────────────────────────────────────────────────────────
    output_dir = os.path.dirname(os.path.abspath(args.output))
    os.makedirs(output_dir, exist_ok=True)

    wb.save(args.output)
    print(f"✅  Template created: {args.output}")
    print(f"   → Edit the 'Sources' sheet and run: python main.py --sources {args.output}")


if __name__ == "__main__":
    main()
