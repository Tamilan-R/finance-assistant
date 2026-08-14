"""
Statement converter for:
- Google Pay / GPay PDF statements
- PhonePe PDF statements
- CSV statements

The React frontend sends PDFs to:
POST /api/statements/convert
"""

import io
import re
from datetime import datetime
from typing import Optional

import pandas as pd
import pdfplumber


DATE_RE = re.compile(
    r"(?P<date>"
    r"\d{1,2}\s*[A-Za-z]{3},?\s*\d{4}"
    r"|"
    r"[A-Za-z]{3,9}\s+\d{1,2},?\s*\d{4}"
    r"|"
    r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
    r"|"
    r"\d{4}-\d{1,2}-\d{1,2}"
    r")",
    re.IGNORECASE,
)

MONEY_RE = re.compile(
    r"(?:₹|Rs\.?|INR)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)",
    re.IGNORECASE,
)

RECEIVED_RE = re.compile(
    r"Received\s*from\s*(.+?)"
    r"(?=UPI\s*(?:Transaction\s*)?ID|Transaction\s*ID|"
    r"Paid\s*to|Paid\s*by|DEBIT|CREDIT|₹|Rs\.?|INR|$)",
    re.IGNORECASE | re.DOTALL,
)

PAID_RE = re.compile(
    r"Paid\s*to\s*(.+?)"
    r"(?=UPI\s*(?:Transaction\s*)?ID|Transaction\s*ID|"
    r"Paid\s*by|DEBIT|CREDIT|₹|Rs\.?|INR|$)",
    re.IGNORECASE | re.DOTALL,
)

SENT_RE = re.compile(
    r"Sent\s*to\s*(.+?)"
    r"(?=UPI\s*(?:Transaction\s*)?ID|Transaction\s*ID|"
    r"DEBIT|CREDIT|₹|Rs\.?|INR|$)",
    re.IGNORECASE | re.DOTALL,
)

DIRECTION_RE = re.compile(r"\b(DEBIT|CREDIT)\b", re.IGNORECASE)


def _clean(text: str) -> str:
    text = str(text or "")
    text = text.replace("\xa0", " ")
    text = text.replace("â‚¹", "₹")
    text = text.replace("â¹", "₹")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _date_to_iso(raw: str) -> Optional[str]:
    raw = _clean(raw).replace(" ,", ",")

    formats = (
        "%d%b,%Y",
        "%d%b, %Y",
        "%d %b,%Y",
        "%d %b, %Y",
        "%d %B %Y",
        "%b %d,%Y",
        "%b %d, %Y",
        "%B %d, %Y",
        "%d/%m/%Y",
        "%d/%m/%y",
        "%d-%m-%Y",
        "%d-%m-%y",
        "%Y-%m-%d",
    )

    for fmt in formats:
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            pass

    try:
        parsed = pd.to_datetime(raw, dayfirst=True, errors="coerce")
        if not pd.isna(parsed):
            return parsed.date().isoformat()
    except Exception:
        pass

    return None


def _extract_pdf_text(file_bytes: bytes) -> str:
    pages = []

    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text(layout=False) or "")

    # Preserve newlines because transaction boundaries depend on dates.
    return "\n".join(pages).replace("\xa0", " ")


def _normalize_pdf_text(text: str) -> str:
    text = text.replace("â‚¹", "₹").replace("â¹", "₹")
    # Repair common pdfplumber text with missing spaces.
    text = re.sub(r"Paidto", "Paid to ", text, flags=re.IGNORECASE)
    text = re.sub(r"Receivedfrom", "Received from ", text, flags=re.IGNORECASE)
    text = re.sub(r"Sentto", "Sent to ", text, flags=re.IGNORECASE)
    return text


def _extract_amount(block: str) -> Optional[float]:
    match = MONEY_RE.search(block)
    if not match:
        # A few exports may put the currency symbol on a separate line.
        match = re.search(
            r"(?<![A-Za-z0-9])([0-9][0-9,]*(?:\.[0-9]{1,2})?)"
            r"(?=\s*(?:INR|₹|Rs\.?))",
            block,
            re.IGNORECASE,
        )
    if not match:
        return None

    try:
        return float(match.group(1).replace(",", ""))
    except (ValueError, TypeError):
        return None


def _clean_person(value: str) -> str:
    value = _clean(value)

    # Remove statement metadata that can be attached to the name.
    value = re.sub(
        r"\b(?:UPI|Transaction|Txn|UTR|RRN|Note|Account|Page)\b.*",
        "",
        value,
        flags=re.IGNORECASE,
    )
    value = re.sub(r"\s+", " ", value).strip(" -:|")
    return value[:180]


def _deduplicate(transactions):
    seen = set()
    result = []

    for t in transactions:
        key = (
            t["date"],
            t["description"].lower(),
            round(abs(float(t["amount"])), 2),
            t["type"],
        )
        if key in seen:
            continue
        seen.add(key)
        result.append(t)

    return result


def _parse_pdf_transactions(text: str):
    text = _normalize_pdf_text(text)
    matches = list(DATE_RE.finditer(text))
    transactions = []

    for index, match in enumerate(matches):
        raw_date = match.group("date")
        iso_date = _date_to_iso(raw_date)

        if not iso_date:
            continue

        block_start = match.end()
        block_end = (
            matches[index + 1].start()
            if index + 1 < len(matches)
            else len(text)
        )
        block = text[block_start:block_end]

        # Ignore dates in headers unless the block has a transaction amount.
        amount = _extract_amount(block)
        if amount is None or amount <= 0:
            continue

        received = RECEIVED_RE.search(block)
        paid = PAID_RE.search(block)
        sent = SENT_RE.search(block)

        if received:
            person = _clean_person(received.group(1))
            if not person:
                person = "Unknown"
            description = f"Received from {person}"
            transaction_type = "credit"

        elif paid:
            person = _clean_person(paid.group(1))
            if not person:
                person = "Unknown"
            description = f"Paid to {person}"
            transaction_type = "debit"

        elif sent:
            person = _clean_person(sent.group(1))
            if not person:
                person = "Unknown"
            description = f"Sent to {person}"
            transaction_type = "debit"

        else:
            # PhonePe exports can provide explicit direction without
            # the "Paid to"/"Received from" wording.
            direction = DIRECTION_RE.search(block)
            if not direction:
                continue

            transaction_type = (
                "credit" if direction.group(1).upper() == "CREDIT"
                else "debit"
            )
            description = "UPI Transaction"

        explicit_direction = DIRECTION_RE.search(block)
        if explicit_direction:
            label = explicit_direction.group(1).upper()
            transaction_type = "credit" if label == "CREDIT" else "debit"

        signed_amount = (
            amount if transaction_type == "credit"
            else -amount
        )

        transactions.append({
            "date": iso_date,
            "description": description,
            "amount": signed_amount,
            "type": transaction_type,
        })

    return _deduplicate(transactions)


def _parse_csv(file_bytes: bytes):
    df = pd.read_csv(io.BytesIO(file_bytes))
    df.columns = [str(c).strip().lower() for c in df.columns]

    def find(*names):
        for name in names:
            if name in df.columns:
                return name
        return None

    date_col = find("date", "transaction date", "txn date", "value date")
    desc_col = find(
        "description", "narration", "particulars",
        "details", "transaction details", "remarks",
    )
    debit_col = find(
        "debit", "withdrawal amt", "withdrawal amt.",
        "debit amount",
    )
    credit_col = find(
        "credit", "deposit amt", "deposit amt.",
        "credit amount",
    )
    amount_col = find("amount", "transaction amount", "amount (inr)")

    if not date_col:
        raise ValueError(
            f"Date column not found. Columns: {list(df.columns)}"
        )

    result = []

    for _, row in df.iterrows():
        try:
            date = pd.to_datetime(
                row[date_col], dayfirst=True, errors="raise"
            ).date().isoformat()
        except Exception:
            continue

        description = (
            str(row[desc_col]).strip()
            if desc_col and pd.notna(row[desc_col])
            else "Transaction"
        )

        if debit_col or credit_col:
            debit = _number(row[debit_col]) if debit_col else None
            credit = _number(row[credit_col]) if credit_col else None

            if credit not in (None, 0):
                result.append({
                    "date": date,
                    "description": description,
                    "amount": abs(credit),
                    "type": "credit",
                })
            elif debit not in (None, 0):
                result.append({
                    "date": date,
                    "description": description,
                    "amount": -abs(debit),
                    "type": "debit",
                })

        elif amount_col:
            amount = _number(row[amount_col])
            if amount is not None and amount != 0:
                result.append({
                    "date": date,
                    "description": description,
                    "amount": amount,
                    "type": "credit" if amount >= 0 else "debit",
                })

    return result


def _number(value):
    if value is None:
        return None

    try:
        if pd.isna(value):
            return None
    except Exception:
        pass

    try:
        text = (
            str(value)
            .replace(",", "")
            .replace("₹", "")
            .replace("Rs.", "")
            .replace("Rs", "")
            .replace("INR", "")
            .strip()
        )
        return float(text)
    except (ValueError, TypeError):
        return None


def convert_statement(filename: str, file_bytes: bytes):
    name = (filename or "").lower()

    if name.endswith(".pdf"):
        text = _extract_pdf_text(file_bytes)
        return _parse_pdf_transactions(text)

    if name.endswith(".csv"):
        return _parse_csv(file_bytes)

    raise ValueError(
        "Unsupported file type. Upload a Google Pay or PhonePe PDF."
    )
