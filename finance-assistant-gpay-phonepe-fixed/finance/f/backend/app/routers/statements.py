import csv
import io
from collections import Counter

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from app.services.categorizer import categorize_transactions
from app.services.statement_converter import convert_statement

router = APIRouter()


def _validate_pdf_or_csv(filename: str):
    name = (filename or "").lower()
    if not name.endswith((".pdf", ".csv")):
        raise HTTPException(
            status_code=400,
            detail="Only PDF or CSV files are accepted.",
        )


async def _convert_uploaded_file(file: UploadFile):
    filename = file.filename or ""
    _validate_pdf_or_csv(filename)

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        transactions = convert_statement(filename, data)
    except Exception as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Could not read the statement: {exc}",
        ) from exc

    if not transactions:
        raise HTTPException(
            status_code=422,
            detail=(
                "0 transactions found. Upload the original Google Pay "
                "or PhonePe statement PDF."
            ),
        )

    categorized = categorize_transactions(transactions)
    return filename, categorized


@router.post("/convert")
async def convert(file: UploadFile = File(...)):
    filename, transactions = await _convert_uploaded_file(file)

    breakdown = Counter(
        t.get("category", "Other") for t in transactions
    )

    return {
        "filename": filename,
        "transaction_count": len(transactions),
        "category_breakdown": dict(breakdown),
        "transactions": transactions,
    }


# Compatibility route for older frontend builds.
# The current React frontend uses /api/statements/convert.
@router.post("/parse")
async def parse_compatibility(file: UploadFile = File(...)):
    filename, transactions = await _convert_uploaded_file(file)

    breakdown = Counter(
        t.get("category", "Other") for t in transactions
    )

    return {
        "filename": filename,
        "transaction_count": len(transactions),
        "category_breakdown": dict(breakdown),
        "transactions": transactions,
    }


@router.post("/convert/csv")
async def convert_to_csv(file: UploadFile = File(...)):
    filename, transactions = await _convert_uploaded_file(file)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Description", "Type", "Amount", "Category"])

    for t in transactions:
        writer.writerow([
            t["date"],
            t["description"],
            t["type"],
            t["amount"],
            t.get("category", "Other"),
        ])

    output.seek(0)
    safe_name = filename.rsplit(".", 1)[0]

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{safe_name}_normal_statement.csv"'
            )
        },
    )
