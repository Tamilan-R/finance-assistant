# ============================================================
# parser.py
# PART 1
# ============================================================

import io
import re
from datetime import datetime
from typing import List, Optional

import pandas as pd
import pdfplumber


# ============================================================
# TRANSACTION MODEL
# ============================================================

try:
    from app.models.transaction import Transaction
except Exception:

    from pydantic import BaseModel
    from datetime import date

    class Transaction(BaseModel):
        date: date
        description: str
        amount: float
        type: str
        category: Optional[str] = None
        raw_text: Optional[str] = None


# ============================================================
# SUPPORTED APPLICATIONS
# ============================================================

SUPPORTED_APPS = [
    "Google Pay",
    "GPay",
    "PhonePe",
]


# ============================================================
# NORMALIZE TEXT
# ============================================================

def _normalize_spaces(value) -> str:

    if value is None:
        return ""

    text = str(value)

    text = text.replace("\xa0", " ")

    # Different broken representations of ₹
    text = text.replace("â‚¹", "₹")
    text = text.replace("â¹", "₹")
    text = text.replace("Ã¢â€šÂ¹", "₹")
    text = text.replace("INR", "₹")

    text = re.sub(
        r"[ \t]+",
        " ",
        text
    )

    return text.strip()


# ============================================================
# MONEY PARSING
# ============================================================

def _money_from_text(text: str) -> Optional[float]:

    if not text:
        return None

    text = _normalize_spaces(text)

    patterns = [

        # ₹500
        r"₹\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)",

        # Rs 500
        r"Rs\.?\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)",

        # INR 500
        r"INR\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)",

        # 500.00
        r"(?<![A-Za-z0-9])([0-9][0-9,]*\.[0-9]{1,2})(?![A-Za-z0-9])",
    ]

    for pattern in patterns:

        match = re.search(
            pattern,
            text,
            flags=re.IGNORECASE
        )

        if match:

            try:

                return float(
                    match.group(1).replace(",", "")
                )

            except Exception:
                pass

    return None


def _plain_amounts(text: str) -> List[float]:

    if not text:
        return []

    text = _normalize_spaces(text)

    results = []

    matches = re.findall(
        r"(?<![A-Za-z0-9])"
        r"[0-9][0-9,]*(?:\.[0-9]{1,2})?"
        r"(?![A-Za-z0-9])",
        text
    )

    for value in matches:

        clean = value.replace(",", "")

        try:

            number = float(clean)

            # Ignore years
            if 1900 <= number <= 2100:
                continue

            # Ignore very small numeric fragments where useful
            results.append(number)

        except Exception:
            continue

    return results


# ============================================================
# DATE PARSING
# ============================================================

DATE_PATTERNS = [

    # 13 Aug 2026
    r"\b\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}\b",

    # Aug 13 2026
    r"\b[A-Za-z]{3,9}\s+\d{1,2}\s+\d{4}\b",

    # Aug 13, 2026
    r"\b[A-Za-z]{3,9}\s+\d{1,2},\s*\d{4}\b",

    # 13 Aug, 2026
    r"\b\d{1,2}\s+[A-Za-z]{3,9},\s*\d{4}\b",

    # 13/08/2026
    r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b",

    # 13-08-2026
    r"\b\d{1,2}-\d{1,2}-\d{2,4}\b",

    # 2026-08-13
    r"\b\d{4}-\d{1,2}-\d{1,2}\b",
]


DATE_FORMATS = [

    "%d %b %Y",
    "%d %B %Y",

    "%b %d %Y",
    "%B %d %Y",

    "%b %d, %Y",
    "%B %d, %Y",

    "%d %b, %Y",
    "%d %B, %Y",

    "%d/%m/%Y",
    "%d/%m/%y",

    "%d-%m-%Y",
    "%d-%m-%y",

    "%Y-%m-%d",
]


def _parse_date(raw: str):

    if not raw:
        return None

    raw = _normalize_spaces(raw)

    raw = raw.replace(
        " ,",
        ","
    )

    for fmt in DATE_FORMATS:

        try:

            return datetime.strptime(
                raw,
                fmt
            ).date()

        except ValueError:
            pass

    # Pandas fallback
    try:

        parsed = pd.to_datetime(
            raw,
            dayfirst=True,
            errors="coerce"
        )

        if not pd.isna(parsed):

            return parsed.date()

    except Exception:
        pass

    return None


def _find_date(text: str):

    if not text:
        return None

    for pattern in DATE_PATTERNS:

        match = re.search(
            pattern,
            text,
            flags=re.IGNORECASE
        )

        if not match:
            continue

        date = _parse_date(
            match.group(0)
        )

        if date:
            return date

    return None


# ============================================================
# DATE POSITIONS
# ============================================================

def _date_positions(text: str):

    positions = []

    if not text:
        return positions

    for pattern in DATE_PATTERNS:

        for match in re.finditer(
            pattern,
            text,
            flags=re.IGNORECASE
        ):

            date = _parse_date(
                match.group(0)
            )

            if date:

                positions.append(
                    (
                        match.start(),
                        match.end(),
                        date,
                        match.group(0)
                    )
                )

    # Sort by position
    positions.sort(
        key=lambda x: x[0]
    )

    # Remove overlapping duplicate matches
    result = []

    last_end = -1

    for item in positions:

        start = item[0]
        end = item[1]

        if start < last_end:
            continue

        result.append(item)

        last_end = end

    return result


# ============================================================
# DIRECTION DETECTION
# ============================================================

def _detect_direction(text: str) -> Optional[str]:

    if not text:
        return None

    text = _normalize_spaces(text)

    upper = text.upper()

    # --------------------------------------------------------
    # CREDIT / RECEIVED
    # --------------------------------------------------------

    credit_patterns = [

        r"\bCREDIT\b",
        r"\bCREDITED\b",
        r"\bCR\b",
        r"\bRECEIVED\s+FROM\b",
        r"\bRECEIVED\b",
        r"\bMONEY\s+RECEIVED\b",
        r"\bPAYMENT\s+RECEIVED\b",
        r"\bDEPOSIT\b",
        r"\bDEPOSITED\b",
        r"\bREFUND\b",
        r"\bCASHBACK\b",
    ]

    for pattern in credit_patterns:

        if re.search(
            pattern,
            upper
        ):

            return "credit"

    # --------------------------------------------------------
    # DEBIT / PAID
    # --------------------------------------------------------

    debit_patterns = [

        r"\bDEBIT\b",
        r"\bDEBITED\b",
        r"\bDR\b",
        r"\bPAID\s+TO\b",
        r"\bPAID\b",
        r"\bSENT\s+TO\b",
        r"\bTRANSFERRED\s+TO\b",
        r"\bPAYMENT\s+TO\b",
        r"\bWITHDRAWAL\b",
        r"\bWITHDRAWN\b",
    ]

    for pattern in debit_patterns:

        if re.search(
            pattern,
            upper
        ):

            return "debit"

    return None


# ============================================================
# REMOVE DATE
# ============================================================

def _remove_date(text: str) -> str:

    if not text:
        return ""

    result = text

    for pattern in DATE_PATTERNS:

        result = re.sub(
            pattern,
            " ",
            result,
            flags=re.IGNORECASE
        )

    return _normalize_spaces(result)


# ============================================================
# REMOVE MONEY
# ============================================================

def _remove_money(text: str) -> str:

    if not text:
        return ""

    result = _normalize_spaces(text)

    result = re.sub(
        r"₹\s*[0-9][0-9,]*(?:\.[0-9]{1,2})?",
        " ",
        result,
        flags=re.IGNORECASE
    )

    result = re.sub(
        r"Rs\.?\s*[0-9][0-9,]*(?:\.[0-9]{1,2})?",
        " ",
        result,
        flags=re.IGNORECASE
    )

    result = re.sub(
        r"INR\s*[0-9][0-9,]*(?:\.[0-9]{1,2})?",
        " ",
        result,
        flags=re.IGNORECASE
    )

    return _normalize_spaces(result)


# ============================================================
# REMOVE UPI IDs / TRANSACTION IDs
# ============================================================

def _remove_transaction_ids(text: str) -> str:

    if not text:
        return ""

    result = text

    patterns = [

        r"\bUPI\s*(?:Transaction\s*)?ID\s*[:#-]?\s*[A-Za-z0-9_-]+",

        r"\bTransaction\s*ID\s*[:#-]?\s*[A-Za-z0-9_-]+",

        r"\bTxn\s*ID\s*[:#-]?\s*[A-Za-z0-9_-]+",

        r"\bUTR\s*[:#-]?\s*[A-Za-z0-9_-]+",

        r"\bRRN\s*[:#-]?\s*[A-Za-z0-9_-]+",

        r"\bReference\s*(?:No|Number)?\s*[:#-]?\s*[A-Za-z0-9_-]+",
    ]

    for pattern in patterns:

        result = re.sub(
            pattern,
            " ",
            result,
            flags=re.IGNORECASE
        )

    return _normalize_spaces(result)


# ============================================================
# CLEAN DESCRIPTION
# ============================================================

def _clean_description(text: str) -> str:

    if not text:
        return "UPI Transaction"

    text = _normalize_spaces(text)

    text = _remove_date(text)

    text = _remove_money(text)

    text = _remove_transaction_ids(text)

    # Remove common metadata
    metadata_patterns = [

        r"\bNote\s*:\s*.*$",

        r"\bPaid\s+via\s+Navi\s+UPI\b",

        r"\bvia\s+Navi\s+UPI\b",

        r"\bUPI\s+transaction\b",

        r"\bUPI\s+txn\b",

        r"\bUPI\s+ID\b",

        r"\bAccount\s*[:#-]?\s*[A-Za-z0-9-]+",

        r"\bPage\s+\d+\s*(?:of\s+\d+)?",

    ]

    for pattern in metadata_patterns:

        text = re.sub(
            pattern,
            " ",
            text,
            flags=re.IGNORECASE
        )

    # Remove common app names only when they are metadata
    text = re.sub(
        r"\b(?:Google\s*Pay|GooglePay|GPay)\s+statement\b",
        " ",
        text,
        flags=re.IGNORECASE
    )

    text = re.sub(
        r"\bPhonePe\s+statement\b",
        " ",
        text,
        flags=re.IGNORECASE
    )

    # Clean punctuation
    text = re.sub(
        r"\s+",
        " ",
        text
    ).strip()

    if not text:
        return "UPI Transaction"

    return text


# ============================================================
# DESCRIPTION EXTRACTION
# ============================================================

def _upi_description(block: str) -> str:

    if not block:
        return "UPI Transaction"

    block = _normalize_spaces(block)

    # --------------------------------------------------------
    # Received from NAME
    # --------------------------------------------------------

    match = re.search(
        r"Received\s+from\s+(.+?)"
        r"(?=\s+(?:₹|Rs\.?|INR|UPI|Transaction|Txn|"
        r"Note|Account|DEBIT|CREDIT)\b|$)",
        block,
        flags=re.IGNORECASE
    )

    if match:

        name = _clean_description(
            match.group(1)
        )

        if name:
            return f"Received from {name}"

    # --------------------------------------------------------
    # Paid to NAME
    # --------------------------------------------------------

    match = re.search(
        r"Paid\s+to\s+(.+?)"
        r"(?=\s+(?:₹|Rs\.?|INR|UPI|Transaction|Txn|"
        r"Note|Account|DEBIT|CREDIT)\b|$)",
        block,
        flags=re.IGNORECASE
    )

    if match:

        name = _clean_description(
            match.group(1)
        )

        if name:
            return f"Paid to {name}"

    # --------------------------------------------------------
    # Sent to NAME
    # --------------------------------------------------------

    match = re.search(
        r"Sent\s+to\s+(.+?)"
        r"(?=\s+(?:₹|Rs\.?|INR|UPI|Transaction|Txn|"
        r"Note|Account|DEBIT|CREDIT)\b|$)",
        block,
        flags=re.IGNORECASE
    )

    if match:

        name = _clean_description(
            match.group(1)
        )

        if name:
            return f"Sent to {name}"

    # --------------------------------------------------------
    # Generic description
    # --------------------------------------------------------

    cleaned = _clean_description(
        block
    )

    if not cleaned:
        return "UPI Transaction"

    return cleaned[:300]


# ============================================================
# DEDUPLICATION
# ============================================================

def _deduplicate_transactions(
    transactions: List[Transaction]
) -> List[Transaction]:

    seen = set()

    result = []

    for transaction in transactions:

        key = (
            str(transaction.date),
            str(transaction.description).strip().lower(),
            round(
                abs(float(transaction.amount)),
                2
            ),
            str(transaction.type).lower()
        )

        if key in seen:
            continue

        seen.add(key)

        result.append(
            transaction
        )

    return result


# ============================================================
# PDF EXTRACTION
# ============================================================

def _extract_pdf_pages(
    file_bytes: bytes
):

    pages = []

    with pdfplumber.open(
        io.BytesIO(file_bytes)
    ) as pdf:

        for page in pdf.pages:

            text = page.extract_text(
                layout=False
            )

            if text:
                pages.append(
                    text
                )

    return pages


# ============================================================
# CREATE TRANSACTION
# ============================================================

def _make_transaction(
    txn_date,
    description,
    amount,
    txn_type,
    raw_text=""
):

    if txn_date is None:
        return None

    if amount is None:
        return None

    try:

        amount = abs(
            float(amount)
        )

    except Exception:
        return None

    if amount <= 0:
        return None

    if txn_type == "credit":

        signed_amount = amount

    else:

        signed_amount = -amount

        txn_type = "debit"

    return Transaction(
        date=txn_date,
        description=_clean_description(
            description
        ),
        amount=signed_amount,
        type=txn_type,
        raw_text=raw_text
    )


# ============================================================
# PART 2
# UPI PDF PARSERS
#
# Supports:
#   Google Pay / GPay
#   PhonePe
#   Navi
#   Paytm
#   Amazon Pay
#   BHIM
#   Generic UPI
# ============================================================


# ============================================================
# COMMON UPI TRANSACTION BLOCK PARSER
# ============================================================

def _parse_upi_blocks(
    text: str
) -> List[Transaction]:

    transactions = []

    if not text:
        return transactions

    text = _normalize_spaces(text)

    positions = _date_positions(text)

    if not positions:
        return transactions

    for index, item in enumerate(positions):

        start = item[0]
        end = item[1]
        txn_date = item[2]

        if index + 1 < len(positions):

            next_start = positions[index + 1][0]

            block = text[
                end:next_start
            ]

        else:

            block = text[
                end:
            ]

        block = _normalize_spaces(
            block
        )

        if not block:
            continue

        # ----------------------------------------------------
        # Ignore obvious statement headers
        # ----------------------------------------------------

        upper = block.upper()

        if (
            "TRANSACTION DETAILS ACCOUNT AMOUNT" in upper
            and not re.search(
                r"₹|RS\.?|INR",
                block,
                re.IGNORECASE
            )
        ):
            continue

        # ----------------------------------------------------
        # Amount
        # ----------------------------------------------------

        amount = _money_from_text(
            block
        )

        if amount is None:

            amounts = _plain_amounts(
                block
            )

            if amounts:
                amount = amounts[0]

        if amount is None:
            continue

        # ----------------------------------------------------
        # Direction
        # ----------------------------------------------------

        direction = _detect_direction(
            block
        )

        if direction is None:
            continue

        # ----------------------------------------------------
        # Description
        # ----------------------------------------------------

        description = _upi_description(
            block
        )

        # ----------------------------------------------------
        # Raw text
        # ----------------------------------------------------

        raw_text = (
            text[start:
                 (
                     positions[index + 1][0]
                     if index + 1 < len(positions)
                     else len(text)
                 )]
        )

        transaction = _make_transaction(
            txn_date=txn_date,
            description=description,
            amount=amount,
            txn_type=direction,
            raw_text=raw_text
        )

        if transaction:

            transactions.append(
                transaction
            )

    return _deduplicate_transactions(
        transactions
    )


# ============================================================
# NAVI PARSER
# ============================================================

def _parse_navi_pdf(
    pages
) -> List[Transaction]:

    transactions = []

    for page in pages:

        if not page:
            continue

        # Keep line breaks because Navi transaction blocks
        # are naturally line-oriented.
        lines = [
            _normalize_spaces(line)
            for line in page.splitlines()
        ]

        lines = [
            line
            for line in lines
            if line
        ]

        i = 0

        while i < len(lines):

            line = lines[i]

            # ------------------------------------------------
            # Navi transaction starts with:
            #
            # 13 Aug 2026 Paid to TAMILAN R ₹500
            #
            # OR:
            #
            # 4 Aug 2026 Received from NAME ₹50
            # ------------------------------------------------

            date_match = re.match(
                r"^("
                r"\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}"
                r"|"
                r"[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}"
                r")\s+(.+)$",
                line,
                flags=re.IGNORECASE
            )

            if not date_match:

                i += 1
                continue

            raw_date = date_match.group(
                1
            )

            rest = date_match.group(
                2
            )

            txn_date = _parse_date(
                raw_date
            )

            if txn_date is None:

                i += 1
                continue

            # ------------------------------------------------
            # Check Navi transaction wording
            # ------------------------------------------------

            is_paid = re.search(
                r"\bPaid\s+to\b",
                rest,
                flags=re.IGNORECASE
            )

            is_received = re.search(
                r"\bReceived\s+from\b",
                rest,
                flags=re.IGNORECASE
            )

            if not is_paid and not is_received:

                i += 1
                continue

            # ------------------------------------------------
            # Amount can be on same line
            # ------------------------------------------------

            amount = _money_from_text(
                rest
            )

            # ------------------------------------------------
            # If amount isn't on first line,
            # inspect next few lines.
            # ------------------------------------------------

            extra_lines = []

            j = i + 1

            while (
                j < len(lines)
                and j < i + 8
            ):

                next_line = lines[j]

                # Stop if another transaction begins.
                if re.match(
                    r"^\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}\b",
                    next_line,
                    flags=re.IGNORECASE
                ):
                    break

                if re.search(
                    r"^[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}\b",
                    next_line,
                    flags=re.IGNORECASE
                ):
                    break

                extra_lines.append(
                    next_line
                )

                if amount is None:

                    amount = _money_from_text(
                        next_line
                    )

                j += 1

                # Once amount found, metadata after it
                # isn't required for transaction extraction.
                if amount is not None:
                    break

            if amount is None:

                i += 1
                continue

            # ------------------------------------------------
            # Description
            # ------------------------------------------------

            if is_received:

                match = re.search(
                    r"Received\s+from\s+(.+?)"
                    r"(?=\s*₹|\s*Rs\.?|\s*INR|$)",
                    rest,
                    flags=re.IGNORECASE
                )

                if match:

                    person = _clean_description(
                        match.group(1)
                    )

                    description = (
                        f"Received from {person}"
                    )

                else:

                    description = "Received from Unknown"

                direction = "credit"

            else:

                match = re.search(
                    r"Paid\s+to\s+(.+?)"
                    r"(?=\s*₹|\s*Rs\.?|\s*INR|$)",
                    rest,
                    flags=re.IGNORECASE
                )

                if match:

                    person = _clean_description(
                        match.group(1)
                    )

                    description = (
                        f"Paid to {person}"
                    )

                else:

                    description = "Paid to Unknown"

                direction = "debit"

            # ------------------------------------------------
            # Raw text
            # ------------------------------------------------

            raw_lines = [
                line
            ]

            raw_lines.extend(
                extra_lines
            )

            raw_text = "\n".join(
                raw_lines
            )

            transaction = _make_transaction(
                txn_date=txn_date,
                description=description,
                amount=amount,
                txn_type=direction,
                raw_text=raw_text
            )

            if transaction:

                transactions.append(
                    transaction
                )

            i += 1

    return _deduplicate_transactions(
        transactions
    )


# ============================================================
# PHONEPE LINE PARSER
# ============================================================

def _parse_phonepe_pdf(
    pages
) -> List[Transaction]:

    transactions = []

    for page in pages:

        if not page:
            continue

        lines = [
            _normalize_spaces(line)
            for line in page.splitlines()
        ]

        lines = [
            line
            for line in lines
            if line
        ]

        i = 0

        while i < len(lines):

            line = lines[i]

            # ------------------------------------------------
            # Date at beginning
            # ------------------------------------------------

            match = re.match(
                r"^("
                r"\d{1,2}\s+[A-Za-z]{3,9},?\s+\d{4}"
                r"|"
                r"[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}"
                r")\s+(.*)$",
                line,
                flags=re.IGNORECASE
            )

            if not match:

                i += 1
                continue

            txn_date = _parse_date(
                match.group(1)
            )

            rest = match.group(2)

            if txn_date is None:

                i += 1
                continue

            # ------------------------------------------------
            # PhonePe wording
            # ------------------------------------------------

            paid_match = re.search(
                r"Paid\s+to\s+(.+?)"
                r"(?=\s*₹|\s*Rs\.?|\s*INR|$)",
                rest,
                flags=re.IGNORECASE
            )

            received_match = re.search(
                r"Received\s+from\s+(.+?)"
                r"(?=\s*₹|\s*Rs\.?|\s*INR|$)",
                rest,
                flags=re.IGNORECASE
            )

            amount = _money_from_text(
                rest
            )

            # ------------------------------------------------
            # Collect continuation lines
            # ------------------------------------------------

            continuation = []

            j = i + 1

            while (
                j < len(lines)
                and j < i + 8
            ):

                next_line = lines[j]

                if re.match(
                    r"^\d{1,2}\s+[A-Za-z]{3,9},?\s+\d{4}\b",
                    next_line,
                    flags=re.IGNORECASE
                ):
                    break

                continuation.append(
                    next_line
                )

                if amount is None:

                    amount = _money_from_text(
                        next_line
                    )

                j += 1

                if amount is not None:
                    break

            if amount is None:

                i += 1
                continue

            # ------------------------------------------------
            # Direction
            # ------------------------------------------------

            combined = " ".join(
                [rest] + continuation
            )

            direction = _detect_direction(
                combined
            )

            if direction is None:

                i += 1
                continue

            # ------------------------------------------------
            # Description
            # ------------------------------------------------

            if received_match:

                person = _clean_description(
                    received_match.group(1)
                )

                description = (
                    f"Received from {person}"
                )

            elif paid_match:

                person = _clean_description(
                    paid_match.group(1)
                )

                description = (
                    f"Paid to {person}"
                )

            else:

                description = _upi_description(
                    combined
                )

            raw_text = "\n".join(
                [line] + continuation
            )

            transaction = _make_transaction(
                txn_date=txn_date,
                description=description,
                amount=amount,
                txn_type=direction,
                raw_text=raw_text
            )

            if transaction:

                transactions.append(
                    transaction
                )

            i += 1

    return _deduplicate_transactions(
        transactions
    )


# ============================================================
# GOOGLE PAY / GPAY PARSER
# ============================================================

def _parse_gpay_pdf(
    pages
) -> List[Transaction]:

    transactions = []

    for page in pages:

        if not page:
            continue

        text = _normalize_spaces(
            page
        )

        if not text:
            continue

        # ----------------------------------------------------
        # GPay commonly contains:
        #
        # Paid to NAME ₹100
        # Received from NAME ₹500
        #
        # Sometimes words are stuck together:
        #
        # PaidtoNAME
        # ReceivedfromNAME
        # ----------------------------------------------------

        text = re.sub(
            r"Paidto",
            "Paid to ",
            text,
            flags=re.IGNORECASE
        )

        text = re.sub(
            r"Receivedfrom",
            "Received from ",
            text,
            flags=re.IGNORECASE
        )

        page_transactions = _parse_upi_blocks(
            text
        )

        transactions.extend(
            page_transactions
        )

    return _deduplicate_transactions(
        transactions
    )


# ============================================================
# PAYTM PARSER
# ============================================================

def _parse_paytm_pdf(
    pages
) -> List[Transaction]:

    transactions = []

    for page in pages:

        if not page:
            continue

        text = _normalize_spaces(
            page
        )

        if not text:
            continue

        # Normalize common Paytm labels.
        text = re.sub(
            r"Paid\s*to",
            "Paid to ",
            text,
            flags=re.IGNORECASE
        )

        text = re.sub(
            r"Received\s*from",
            "Received from ",
            text,
            flags=re.IGNORECASE
        )

        text = re.sub(
            r"Sent\s*to",
            "Sent to ",
            text,
            flags=re.IGNORECASE
        )

        transactions.extend(
            _parse_upi_blocks(
                text
            )
        )

    return _deduplicate_transactions(
        transactions
    )


# ============================================================
# AMAZON PAY PARSER
# ============================================================

def _parse_amazon_pay_pdf(
    pages
) -> List[Transaction]:

    transactions = []

    for page in pages:

        if not page:
            continue

        text = _normalize_spaces(
            page
        )

        if not text:
            continue

        # Normalize Amazon Pay terminology.
        text = re.sub(
            r"Paid\s+to",
            "Paid to ",
            text,
            flags=re.IGNORECASE
        )

        text = re.sub(
            r"Received\s+from",
            "Received from ",
            text,
            flags=re.IGNORECASE
        )

        text = re.sub(
            r"Payment\s+sent",
            "Paid to ",
            text,
            flags=re.IGNORECASE
        )

        text = re.sub(
            r"Payment\s+received",
            "Received from ",
            text,
            flags=re.IGNORECASE
        )

        transactions.extend(
            _parse_upi_blocks(
                text
            )
        )

    return _deduplicate_transactions(
        transactions
    )


# ============================================================
# BHIM PARSER
# ============================================================

def _parse_bhim_pdf(
    pages
) -> List[Transaction]:

    transactions = []

    for page in pages:

        if not page:
            continue

        text = _normalize_spaces(
            page
        )

        if not text:
            continue

        # BHIM / generic UPI may use:
        #
        # Debit
        # Credit
        # Paid
        # Received
        # UPI
        # UTR
        #
        # So the generic block parser handles it.

        transactions.extend(
            _parse_upi_blocks(
                text
            )
        )

    return _deduplicate_transactions(
        transactions
    )


# ============================================================
# GENERIC UPI PARSER
# ============================================================

def _parse_generic_upi_pdf(
    pages
) -> List[Transaction]:

    transactions = []

    # --------------------------------------------------------
    # First attempt:
    # complete text transaction blocks
    # --------------------------------------------------------

    full_text = "\n".join(
        pages
    )

    full_text = _normalize_spaces(
        full_text
    )

    transactions = _parse_upi_blocks(
        full_text
    )

    if transactions:

        return transactions

    # --------------------------------------------------------
    # Second attempt:
    # line-based parser
    # --------------------------------------------------------

    current_date = None

    for page in pages:

        if not page:
            continue

        lines = [
            _normalize_spaces(line)
            for line in page.splitlines()
        ]

        lines = [
            line
            for line in lines
            if line
        ]

        for line in lines:

            date = _find_date(
                line
            )

            if date:

                current_date = date

            amount = _money_from_text(
                line
            )

            if amount is None:
                continue

            direction = _detect_direction(
                line
            )

            if direction is None:
                continue

            txn_date = (
                date
                if date
                else current_date
            )

            if txn_date is None:
                continue

            description = _upi_description(
                line
            )

            transaction = _make_transaction(
                txn_date=txn_date,
                description=description,
                amount=amount,
                txn_type=direction,
                raw_text=line
            )

            if transaction:

                transactions.append(
                    transaction
                )

    return _deduplicate_transactions(
        transactions
    )


# ============================================================
# MASTER UPI PARSER
# ============================================================

def _parse_upi_pdf(
    pages
) -> List[Transaction]:

    all_transactions = []

    # --------------------------------------------------------
    # 1. Navi
    # --------------------------------------------------------

    transactions = _parse_navi_pdf(
        pages
    )

    if transactions:

        all_transactions.extend(
            transactions
        )

    # --------------------------------------------------------
    # 2. PhonePe
    # --------------------------------------------------------

    transactions = _parse_phonepe_pdf(
        pages
    )

    if transactions:

        all_transactions.extend(
            transactions
        )

    # --------------------------------------------------------
    # 3. GPay
    # --------------------------------------------------------

    transactions = _parse_gpay_pdf(
        pages
    )

    if transactions:

        all_transactions.extend(
            transactions
        )

    # --------------------------------------------------------
    # 4. Paytm
    # --------------------------------------------------------

    transactions = _parse_paytm_pdf(
        pages
    )

    if transactions:

        all_transactions.extend(
            transactions
        )

    # --------------------------------------------------------
    # 5. Amazon Pay
    # --------------------------------------------------------

    transactions = _parse_amazon_pay_pdf(
        pages
    )

    if transactions:

        all_transactions.extend(
            transactions
        )

    # --------------------------------------------------------
    # 6. BHIM
    # --------------------------------------------------------

    transactions = _parse_bhim_pdf(
        pages
    )

    if transactions:

        all_transactions.extend(
            transactions
        )

    # --------------------------------------------------------
    # IMPORTANT:
    # If multiple parsers detected the same transaction,
    # remove duplicates.
    # --------------------------------------------------------

    all_transactions = _deduplicate_transactions(
        all_transactions
    )

    if all_transactions:

        return all_transactions

    # --------------------------------------------------------
    # 7. Generic UPI fallback
    # --------------------------------------------------------

    return _parse_generic_upi_pdf(
        pages
    )

# ============================================================
# parser.py
# PART 3
# GENERIC BANK PDF + CSV
# ============================================================


# ============================================================
# GENERIC BANK STATEMENT PATTERNS
# ============================================================

BANK_DATE_AMOUNT_PATTERNS = [

    # 13/08/2026 Description 500 DR
    re.compile(
        r"^(?P<date>\d{1,2}[/-]\d{1,2}[/-]\d{2,4})"
        r"\s+"
        r"(?P<description>.*?)"
        r"\s+"
        r"(?P<amount>₹?\s*[0-9][0-9,]*(?:\.[0-9]{1,2})?)"
        r"\s*"
        r"(?P<direction>DR|CR|DEBIT|CREDIT)?"
        r"$",
        flags=re.IGNORECASE
    ),

    # 13-08-2026 Description ₹500 DR
    re.compile(
        r"^(?P<date>\d{1,2}[/-]\d{1,2}[/-]\d{2,4})"
        r"\s+"
        r"(?P<description>.*?)"
        r"\s+"
        r"(?P<amount>₹?\s*[0-9][0-9,]*(?:\.[0-9]{1,2})?)"
        r"\s*"
        r"(?P<direction>DR|CR|DEBIT|CREDIT)?"
        r"$",
        flags=re.IGNORECASE
    ),
]


# ============================================================
# BANK DIRECTION FROM EXPLICIT COLUMN / TEXT
# ============================================================

def _direction_from_value(
    value
) -> Optional[str]:

    if value is None:
        return None

    text = _normalize_spaces(
        value
    ).upper()

    if not text:
        return None

    # Credit
    if re.search(
        r"\b(CR|CREDIT|CREDITED|RECEIVED|DEPOSIT)\b",
        text
    ):
        return "credit"

    # Debit
    if re.search(
        r"\b(DR|DEBIT|DEBITED|PAID|WITHDRAWAL|WITHDRAWN)\b",
        text
    ):
        return "debit"

    return None


# ============================================================
# GENERIC BANK TRANSACTION LINE
# ============================================================

def _parse_bank_line(
    line: str
):

    if not line:
        return None

    line = _normalize_spaces(
        line
    )

    # --------------------------------------------------------
    # Find date
    # --------------------------------------------------------

    date_match = re.search(
        r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b",
        line
    )

    if not date_match:
        return None

    txn_date = _parse_date(
        date_match.group(0)
    )

    if txn_date is None:
        return None

    # --------------------------------------------------------
    # Direction
    # --------------------------------------------------------

    direction = _direction_from_value(
        line
    )

    # --------------------------------------------------------
    # Amount
    # --------------------------------------------------------

    amount = _money_from_text(
        line
    )

    if amount is None:

        numbers = _plain_amounts(
            line
        )

        # Remove likely date numbers.
        useful = []

        for number in numbers:

            if 1 <= number <= 31:
                continue

            if 1900 <= number <= 2100:
                continue

            useful.append(
                number
            )

        if useful:
            amount = useful[-1]

    if amount is None:
        return None

    # --------------------------------------------------------
    # If direction isn't explicit, don't guess aggressively.
    # --------------------------------------------------------

    if direction is None:

        direction = _detect_direction(
            line
        )

    if direction is None:
        return None

    # --------------------------------------------------------
    # Description
    # --------------------------------------------------------

    description = line

    description = re.sub(
        r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b",
        " ",
        description
    )

    description = _remove_money(
        description
    )

    description = re.sub(
        r"\b(?:DR|CR|DEBIT|CREDIT)\b",
        " ",
        description,
        flags=re.IGNORECASE
    )

    description = _remove_transaction_ids(
        description
    )

    description = _clean_description(
        description
    )

    transaction = _make_transaction(
        txn_date=txn_date,
        description=description,
        amount=amount,
        txn_type=direction,
        raw_text=line
    )

    return transaction


# ============================================================
# GENERIC BANK PDF PARSER
# ============================================================

def _parse_generic_bank_pdf(
    pages
) -> List[Transaction]:

    transactions = []

    # --------------------------------------------------------
    # Method 1:
    # line-by-line parsing
    # --------------------------------------------------------

    for page in pages:

        if not page:
            continue

        lines = page.splitlines()

        for line in lines:

            line = _normalize_spaces(
                line
            )

            if not line:
                continue

            transaction = _parse_bank_line(
                line
            )

            if transaction:

                transactions.append(
                    transaction
                )

    transactions = _deduplicate_transactions(
        transactions
    )

    if transactions:

        return transactions

    # --------------------------------------------------------
    # Method 2:
    # Date-block parser
    # --------------------------------------------------------

    full_text = "\n".join(
        pages
    )

    full_text = _normalize_spaces(
        full_text
    )

    positions = _date_positions(
        full_text
    )

    if not positions:
        return []

    for index, item in enumerate(
        positions
    ):

        start = item[0]
        end = item[1]
        txn_date = item[2]

        if index + 1 < len(
            positions
        ):

            next_start = positions[
                index + 1
            ][0]

            block = full_text[
                end:next_start
            ]

        else:

            block = full_text[
                end:
            ]

        block = _normalize_spaces(
            block
        )

        if not block:
            continue

        amount = _money_from_text(
            block
        )

        if amount is None:

            numbers = _plain_amounts(
                block
            )

            if numbers:
                amount = numbers[-1]

        if amount is None:
            continue

        direction = _detect_direction(
            block
        )

        if direction is None:
            continue

        description = _clean_description(
            block
        )

        transaction = _make_transaction(
            txn_date=txn_date,
            description=description,
            amount=amount,
            txn_type=direction,
            raw_text=block
        )

        if transaction:

            transactions.append(
                transaction
            )

    return _deduplicate_transactions(
        transactions
    )


# ============================================================
# CSV COLUMN NAMES
# ============================================================

DATE_COLUMN_NAMES = [

    "date",
    "transaction date",
    "txn date",
    "transaction_date",
    "txn_date",
    "value date",
    "posting date",
    "posted date",
    "date/time",
    "transaction date/time",
    "datetime",
]


DESCRIPTION_COLUMN_NAMES = [

    "description",
    "transaction details",
    "transaction detail",
    "details",
    "narration",
    "remarks",
    "remark",
    "particulars",
    "transaction",
    "merchant",
    "merchant name",
    "payee",
    "beneficiary",
]


DEBIT_COLUMN_NAMES = [

    "debit",
    "debit amount",
    "withdrawal",
    "withdrawal amount",
    "dr",
]


CREDIT_COLUMN_NAMES = [

    "credit",
    "credit amount",
    "deposit",
    "deposit amount",
    "cr",
]


AMOUNT_COLUMN_NAMES = [

    "amount",
    "transaction amount",
    "amount (inr)",
    "amount(inr)",
    "value",
    "transaction value",
]


TYPE_COLUMN_NAMES = [

    "type",
    "transaction type",
    "txn type",
    "direction",
    "debit credit",
    "dr cr",
]


# ============================================================
# FIND COLUMN
# ============================================================

def _find_column(
    columns,
    candidates
) -> Optional[str]:

    normalized = {}

    for column in columns:

        key = _normalize_column_name(
            column
        )

        normalized[
            key
        ] = column

    for candidate in candidates:

        key = _normalize_column_name(
            candidate
        )

        if key in normalized:

            return normalized[
                key
            ]

    # Partial matching fallback
    for column in columns:

        normalized_column = (
            _normalize_column_name(
                column
            )
        )

        for candidate in candidates:

            normalized_candidate = (
                _normalize_column_name(
                    candidate
                )
            )

            if (
                normalized_candidate
                in normalized_column
            ):

                return column

    return None


# ============================================================
# NORMALIZE COLUMN NAME
# ============================================================

def _normalize_column_name(
    column
) -> str:

    text = str(
        column
    ).lower().strip()

    text = re.sub(
        r"[^a-z0-9]+",
        " ",
        text
    )

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


# ============================================================
# NUMBER CONVERSION
# ============================================================

def _to_number(
    value
) -> Optional[float]:

    if value is None:
        return None

    try:

        if pd.isna(value):
            return None

    except Exception:
        pass

    text = _normalize_spaces(
        value
    )

    if not text:
        return None

    # Fix encoding
    text = text.replace(
        "â‚¹",
        "₹"
    )

    text = text.replace(
        "â¹",
        "₹"
    )

    text = text.replace(
        "Ã¢â€šÂ¹",
        "₹"
    )

    # Remove currency
    text = re.sub(
        r"(₹|Rs\.?|INR)",
        "",
        text,
        flags=re.IGNORECASE
    )

    text = text.replace(
        ",",
        ""
    ).strip()

    # Parentheses = negative
    negative = (
        text.startswith("(")
        and text.endswith(")")
    )

    text = text.strip(
        "() "
    )

    # Remove DR / CR
    text = re.sub(
        r"\b(?:DR|CR|DEBIT|CREDIT)\b",
        "",
        text,
        flags=re.IGNORECASE
    ).strip()

    try:

        number = float(
            text
        )

        if negative:
            number = -abs(
                number
            )

        return number

    except Exception:

        # Last fallback
        amount = _money_from_text(
            text
        )

        return amount


# ============================================================
# CSV PARSER
# ============================================================

def _parse_csv(
    file_bytes: bytes
) -> List[Transaction]:

    transactions = []

    # --------------------------------------------------------
    # Try UTF-8
    # --------------------------------------------------------

    encodings = [
        "utf-8-sig",
        "utf-8",
        "cp1252",
        "latin1",
    ]

    dataframe = None

    last_error = None

    for encoding in encodings:

        try:

            dataframe = pd.read_csv(
                io.BytesIO(file_bytes),
                encoding=encoding
            )

            break

        except Exception as error:

            last_error = error

    if dataframe is None:

        raise ValueError(
            f"Could not read CSV file: {last_error}"
        )

    if dataframe.empty:
        return []

    # --------------------------------------------------------
    # Detect columns
    # --------------------------------------------------------

    date_col = _find_column(
        dataframe.columns,
        DATE_COLUMN_NAMES
    )

    description_col = _find_column(
        dataframe.columns,
        DESCRIPTION_COLUMN_NAMES
    )

    amount_col = _find_column(
        dataframe.columns,
        AMOUNT_COLUMN_NAMES
    )

    debit_col = _find_column(
        dataframe.columns,
        DEBIT_COLUMN_NAMES
    )

    credit_col = _find_column(
        dataframe.columns,
        CREDIT_COLUMN_NAMES
    )

    type_col = _find_column(
        dataframe.columns,
        TYPE_COLUMN_NAMES
    )

    # --------------------------------------------------------
    # Date is mandatory
    # --------------------------------------------------------

    if date_col is None:

        raise ValueError(
            "Could not detect a date column in CSV. "
            "Expected columns like Date, Transaction Date "
            "or Txn Date."
        )

    # --------------------------------------------------------
    # Process rows
    # --------------------------------------------------------

    for _, row in dataframe.iterrows():

        # ----------------------------------------------------
        # Date
        # ----------------------------------------------------

        raw_date = row.get(
            date_col
        )

        try:

            parsed_date = pd.to_datetime(
                raw_date,
                dayfirst=True,
                errors="coerce"
            )

        except Exception:

            parsed_date = pd.NaT

        if pd.isna(
            parsed_date
        ):

            parsed_date = _parse_date(
                str(raw_date)
            )

        else:

            parsed_date = parsed_date.date()

        if parsed_date is None:
            continue

        txn_date = parsed_date

        # ----------------------------------------------------
        # Description
        # ----------------------------------------------------

        if description_col is not None:

            description = _normalize_spaces(
                row.get(
                    description_col
                )
            )

        else:

            description = "Bank Transaction"

        # ----------------------------------------------------
        # Amount
        # ----------------------------------------------------

        amount = None
        direction = None

        # ----------------------------------------------------
        # Separate debit / credit columns
        # ----------------------------------------------------

        if (
            debit_col is not None
            or credit_col is not None
        ):

            debit_value = None
            credit_value = None

            if debit_col is not None:

                debit_value = _to_number(
                    row.get(
                        debit_col
                    )
                )

            if credit_col is not None:

                credit_value = _to_number(
                    row.get(
                        credit_col
                    )
                )

            if (
                credit_value is not None
                and abs(credit_value) > 0
            ):

                amount = abs(
                    credit_value
                )

                direction = "credit"

            elif (
                debit_value is not None
                and abs(debit_value) > 0
            ):

                amount = abs(
                    debit_value
                )

                direction = "debit"

        # ----------------------------------------------------
        # Single amount column
        # ----------------------------------------------------

        if amount is None and amount_col is not None:

            raw_amount = _to_number(
                row.get(
                    amount_col
                )
            )

            if raw_amount is not None:

                amount = abs(
                    raw_amount
                )

                if raw_amount < 0:

                    direction = "debit"

                else:

                    direction = "credit"

        # ----------------------------------------------------
        # Type column
        # ----------------------------------------------------

        if type_col is not None:

            detected_type = _direction_from_value(
                row.get(
                    type_col
                )
            )

            if detected_type:

                direction = detected_type

        # ----------------------------------------------------
        # Description can also indicate direction
        # ----------------------------------------------------

        if direction is None:

            direction = _detect_direction(
                description
            )

        if amount is None:
            continue

        if direction is None:
            continue

        # ----------------------------------------------------
        # Create transaction
        # ----------------------------------------------------

        transaction = _make_transaction(
            txn_date=txn_date,
            description=description,
            amount=amount,
            txn_type=direction,
            raw_text=str(
                row.to_dict()
            )
        )

        if transaction:

            transactions.append(
                transaction
            )

    return _deduplicate_transactions(
        transactions
    )

# ============================================================
# PART 4
# GENERIC BANK PDF PARSER
# CSV PARSER
# EXCEL PARSER
# ============================================================


# ============================================================
# GENERIC BANK PDF PARSER
# ============================================================

def _parse_generic_bank_pdf(
    pages
) -> List[Transaction]:

    transactions = []

    if not pages:
        return transactions

    # --------------------------------------------------------
    # Strategy 1:
    # Try table extraction using pdfplumber.
    #
    # This is useful for normal bank statements such as:
    #
    # Date | Description | Debit | Credit | Balance
    #
    # Date | Particulars | Withdrawal | Deposit | Balance
    # --------------------------------------------------------

    try:

        for page_text in pages:

            if not page_text:
                continue

            lines = [
                _normalize_spaces(line)
                for line in page_text.splitlines()
            ]

            lines = [
                line
                for line in lines
                if line
            ]

            # ------------------------------------------------
            # Process line-based bank transactions.
            # ------------------------------------------------

            for line in lines:

                txn_date = _find_date(
                    line
                )

                if txn_date is None:
                    continue

                amount = None

                # ------------------------------------------------
                # Detect explicit debit / credit values.
                # ------------------------------------------------

                direction = _detect_direction(
                    line
                )

                # ------------------------------------------------
                # If direction is explicitly present,
                # extract the amount.
                # ------------------------------------------------

                if direction:

                    amount = _money_from_text(
                        line
                    )

                    if amount is None:

                        numbers = _plain_amounts(
                            line
                        )

                        if numbers:

                            # Remove date-related numbers.
                            candidates = []

                            for number in numbers:

                                if (
                                    number < 1
                                    or number > 2100
                                ):
                                    candidates.append(
                                        number
                                    )

                            if candidates:

                                amount = candidates[-1]

                # ------------------------------------------------
                # Generic bank statement may not contain
                # CREDIT / DEBIT words.
                #
                # Look for CR / DR or amount columns.
                # ------------------------------------------------

                if direction is None:

                    upper = line.upper()

                    if re.search(
                        r"\bCR\b",
                        upper
                    ):

                        direction = "credit"

                    elif re.search(
                        r"\bDR\b",
                        upper
                    ):

                        direction = "debit"

                # ------------------------------------------------
                # If still no direction, inspect signs.
                # ------------------------------------------------

                if direction is None:

                    if re.search(
                        r"[-]\s*₹?\s*[0-9]",
                        line
                    ):

                        direction = "debit"

                    elif re.search(
                        r"[+]\s*₹?\s*[0-9]",
                        line
                    ):

                        direction = "credit"

                # ------------------------------------------------
                # Amount fallback.
                # ------------------------------------------------

                if amount is None:

                    amounts = _plain_amounts(
                        line
                    )

                    if amounts:

                        candidates = []

                        for value in amounts:

                            # Ignore date components.
                            if (
                                value >= 1900
                                and value <= 2100
                            ):
                                continue

                            # Ignore obvious account fragments.
                            if value > 100000000:
                                continue

                            candidates.append(
                                value
                            )

                        if candidates:

                            amount = candidates[-1]

                if amount is None:
                    continue

                # ------------------------------------------------
                # Default direction.
                #
                # If no explicit direction is available,
                # don't guess aggressively.
                # ------------------------------------------------

                if direction is None:

                    continue

                # ------------------------------------------------
                # Description.
                # ------------------------------------------------

                description = _clean_description(
                    line
                )

                # Remove obvious date text.
                description = _remove_date(
                    description
                )

                if not description:

                    description = "Bank Transaction"

                transaction = _make_transaction(
                    txn_date=txn_date,
                    description=description,
                    amount=amount,
                    txn_type=direction,
                    raw_text=line
                )

                if transaction:

                    transactions.append(
                        transaction
                    )

    except Exception as error:

        print(
            "Generic bank PDF parser error:",
            repr(error)
        )

    return _deduplicate_transactions(
        transactions
    )


# ============================================================
# CSV HELPERS
# ============================================================


# ------------------------------------------------------------
# CSV COLUMN NAMES
# ------------------------------------------------------------

DATE_COLUMN_NAMES = [

    "date",
    "transaction date",
    "txn date",
    "transaction_date",
    "txn_date",

    "value date",
    "posting date",
    "posted date",

    "date/time",
    "transaction date/time",
    "datetime",
    "transaction datetime",
]


DESCRIPTION_COLUMN_NAMES = [

    "description",
    "transaction details",
    "transaction detail",

    "details",
    "particulars",
    "narration",

    "remarks",
    "remark",
    "merchant",

    "payee",
    "beneficiary",
    "recipient",

    "transaction",
    "transaction description",

    "name",
]


DEBIT_COLUMN_NAMES = [

    "debit",
    "debit amount",

    "withdrawal",
    "withdrawal amount",

    "debit amount (inr)",
    "debit (inr)",

    "withdrawal (inr)",
    "withdrawal amount (inr)",

    "dr",
]


CREDIT_COLUMN_NAMES = [

    "credit",
    "credit amount",

    "deposit",
    "deposit amount",

    "credit amount (inr)",
    "credit (inr)",

    "deposit (inr)",
    "deposit amount (inr)",

    "cr",
]


AMOUNT_COLUMN_NAMES = [

    "amount",
    "transaction amount",

    "amount (inr)",
    "amount(inr)",

    "txn amount",
    "transaction value",

    "value",
]


TYPE_COLUMN_NAMES = [

    "type",
    "transaction type",

    "txn type",
    "direction",

    "debit credit",
    "credit debit",

    "dr cr",
    "cr dr",
]


# ============================================================
# COLUMN FINDER
# ============================================================

def _find_column(
    columns,
    candidates
) -> Optional[str]:

    normalized = {}

    for column in columns:

        key = _normalize_column_name(
            column
        )

        normalized[key] = column

    # Exact match first.
    for candidate in candidates:

        key = _normalize_column_name(
            candidate
        )

        if key in normalized:

            return normalized[key]

    # Partial match second.
    for column in columns:

        normalized_column = (
            _normalize_column_name(
                column
            )
        )

        for candidate in candidates:

            normalized_candidate = (
                _normalize_column_name(
                    candidate
                )
            )

            if (
                normalized_candidate
                and normalized_candidate
                in normalized_column
            ):

                return column

    return None


# ============================================================
# COLUMN NORMALIZATION
# ============================================================

def _normalize_column_name(
    column
) -> str:

    if column is None:

        return ""

    text = str(
        column
    ).lower().strip()

    text = text.replace(
        "\xa0",
        " "
    )

    text = re.sub(
        r"[^a-z0-9]+",
        " ",
        text
    )

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


# ============================================================
# NUMBER CONVERSION
# ============================================================

def _to_number(
    value
) -> Optional[float]:

    if value is None:

        return None

    try:

        if pd.isna(value):

            return None

    except Exception:

        pass

    # Numeric values.
    if isinstance(
        value,
        (int, float)
    ):

        try:

            if isinstance(
                value,
                float
            ) and pd.isna(value):

                return None

            return float(
                value
            )

        except Exception:

            return None

    text = _normalize_spaces(
        value
    )

    if not text:

        return None

    # --------------------------------------------------------
    # Currency encoding cleanup.
    # --------------------------------------------------------

    text = text.replace(
        "â‚¹",
        ""
    )

    text = text.replace(
        "â¹",
        ""
    )

    text = text.replace(
        "Ã¢â€šÂ¹",
        ""
    )

    text = re.sub(
        r"\bINR\b",
        "",
        text,
        flags=re.IGNORECASE
    )

    text = re.sub(
        r"\bRs\.?\b",
        "",
        text,
        flags=re.IGNORECASE
    )

    text = text.strip()

    # --------------------------------------------------------
    # Parentheses usually mean negative.
    # Example:
    #
    # (500)
    # --------------------------------------------------------

    negative = (

        text.startswith("(")

        and

        text.endswith(")")
    )

    text = text.strip(
        "() "
    )

    # --------------------------------------------------------
    # Remove commas.
    # --------------------------------------------------------

    text = text.replace(
        ",",
        ""
    )

    # --------------------------------------------------------
    # Remove spaces inside amount.
    # --------------------------------------------------------

    text = re.sub(
        r"\s+",
        "",
        text
    )

    try:

        number = float(
            text
        )

        if negative:

            number = -abs(
                number
            )

        return number

    except Exception:

        # Last-resort extraction.
        match = re.search(
            r"-?\d+(?:\.\d+)?",
            text
        )

        if not match:

            return None

        try:

            number = float(
                match.group(0)
            )

            return number

        except Exception:

            return None


# ============================================================
# CSV DIRECTION
# ============================================================

def _direction_from_value(
    value
) -> Optional[str]:

    if value is None:

        return None

    text = _normalize_spaces(
        value
    ).upper()

    if not text:

        return None

    # Credit.
    if re.search(
        r"\b(?:CREDIT|CREDITED|CR|RECEIVED|RECEIVE|DEPOSIT|DEPOSITED|REFUND|CASHBACK)\b",
        text
    ):

        return "credit"

    # Debit.
    if re.search(
        r"\b(?:DEBIT|DEBITED|DR|PAID|PAYMENT|SENT|WITHDRAWAL|WITHDRAWN)\b",
        text
    ):

        return "debit"

    return None


# ============================================================
# CSV PARSER
# ============================================================

def _parse_csv(
    file_bytes: bytes
) -> List[Transaction]:

    transactions = []

    # --------------------------------------------------------
    # Read CSV.
    # --------------------------------------------------------

    dataframe = None

    encodings = [
        "utf-8",
        "utf-8-sig",
        "cp1252",
        "latin1",
    ]

    for encoding in encodings:

        try:

            dataframe = pd.read_csv(
                io.BytesIO(
                    file_bytes
                ),
                encoding=encoding
            )

            break

        except Exception:

            continue

    if dataframe is None:

        raise ValueError(
            "Could not read CSV file."
        )

    if dataframe.empty:

        return []

    # --------------------------------------------------------
    # Normalize column names.
    # --------------------------------------------------------

    dataframe.columns = [

        str(column).strip()

        for column in dataframe.columns
    ]

    columns = list(
        dataframe.columns
    )

    date_col = _find_column(
        columns,
        DATE_COLUMN_NAMES
    )

    description_col = _find_column(
        columns,
        DESCRIPTION_COLUMN_NAMES
    )

    debit_col = _find_column(
        columns,
        DEBIT_COLUMN_NAMES
    )

    credit_col = _find_column(
        columns,
        CREDIT_COLUMN_NAMES
    )

    amount_col = _find_column(
        columns,
        AMOUNT_COLUMN_NAMES
    )

    type_col = _find_column(
        columns,
        TYPE_COLUMN_NAMES
    )

    # --------------------------------------------------------
    # Date is mandatory.
    # --------------------------------------------------------

    if date_col is None:

        raise ValueError(
            "Could not detect a date column in CSV file."
        )

    # --------------------------------------------------------
    # Process rows.
    # --------------------------------------------------------

    for _, row in dataframe.iterrows():

        try:

            raw_date = row.get(
                date_col
            )

            if raw_date is None:

                continue

            parsed_date = pd.to_datetime(
                raw_date,
                dayfirst=True,
                errors="coerce"
            )

            if pd.isna(
                parsed_date
            ):

                continue

            txn_date = (
                parsed_date.date()
            )

        except Exception:

            continue

        # ----------------------------------------------------
        # Description.
        # ----------------------------------------------------

        description = ""

        if description_col is not None:

            value = row.get(
                description_col
            )

            if value is not None:

                try:

                    if not pd.isna(value):

                        description = str(
                            value
                        )

                except Exception:

                    description = str(
                        value
                    )

        description = _clean_description(
            description
        )

        # ----------------------------------------------------
        # Direction.
        # ----------------------------------------------------

        direction = None

        if type_col is not None:

            direction = _direction_from_value(
                row.get(type_col)
            )

        # ----------------------------------------------------
        # Debit / Credit columns.
        # ----------------------------------------------------

        debit_value = None
        credit_value = None

        if debit_col is not None:

            debit_value = _to_number(
                row.get(debit_col)
            )

        if credit_col is not None:

            credit_value = _to_number(
                row.get(credit_col)
            )

        amount = None

        # ----------------------------------------------------
        # Credit takes positive amount.
        # ----------------------------------------------------

        if (
            credit_value is not None
            and abs(credit_value) > 0
        ):

            amount = abs(
                credit_value
            )

            direction = "credit"

        # ----------------------------------------------------
        # Debit takes negative amount.
        # ----------------------------------------------------

        elif (
            debit_value is not None
            and abs(debit_value) > 0
        ):

            amount = abs(
                debit_value
            )

            direction = "debit"

        # ----------------------------------------------------
        # Single amount column.
        # ----------------------------------------------------

        elif amount_col is not None:

            raw_amount = _to_number(
                row.get(
                    amount_col
                )
            )

            if raw_amount is not None:

                if raw_amount < 0:

                    amount = abs(
                        raw_amount
                    )

                    direction = "debit"

                else:

                    amount = abs(
                        raw_amount
                    )

                    if direction is None:

                        direction = "credit"

        # ----------------------------------------------------
        # If direction is still missing,
        # inspect description.
        # ----------------------------------------------------

        if direction is None:

            direction = _detect_direction(
                description
            )

        # ----------------------------------------------------
        # If amount missing, skip row.
        # ----------------------------------------------------

        if amount is None:

            continue

        if direction is None:

            # Do not blindly classify unknown transactions.
            continue

        transaction = _make_transaction(
            txn_date=txn_date,
            description=description,
            amount=amount,
            txn_type=direction,
            raw_text=" | ".join(
                str(value)
                for value in row.tolist()
            )
        )

        if transaction:

            transactions.append(
                transaction
            )

    return _deduplicate_transactions(
        transactions
    )


# ============================================================
# EXCEL PARSER
# ============================================================

def _parse_excel(
    file_bytes: bytes
) -> List[Transaction]:

    transactions = []

    # --------------------------------------------------------
    # Read workbook.
    # --------------------------------------------------------

    try:

        workbook = pd.ExcelFile(
            io.BytesIO(
                file_bytes
            )
        )

    except Exception as error:

        raise ValueError(
            f"Could not read Excel file: {error}"
        )

    # --------------------------------------------------------
    # Process every worksheet.
    # --------------------------------------------------------

    for sheet_name in workbook.sheet_names:

        try:

            dataframe = pd.read_excel(
                io.BytesIO(
                    file_bytes
                ),
                sheet_name=sheet_name
            )

        except Exception:

            continue

        if dataframe.empty:

            continue

        # ----------------------------------------------------
        # Clean column names.
        # ----------------------------------------------------

        dataframe.columns = [

            str(column).strip()

            for column in dataframe.columns
        ]

        columns = list(
            dataframe.columns
        )

        date_col = _find_column(
            columns,
            DATE_COLUMN_NAMES
        )

        description_col = _find_column(
            columns,
            DESCRIPTION_COLUMN_NAMES
        )

        debit_col = _find_column(
            columns,
            DEBIT_COLUMN_NAMES
        )

        credit_col = _find_column(
            columns,
            CREDIT_COLUMN_NAMES
        )

        amount_col = _find_column(
            columns,
            AMOUNT_COLUMN_NAMES
        )

        type_col = _find_column(
            columns,
            TYPE_COLUMN_NAMES
        )

        # ----------------------------------------------------
        # Some Excel files have no recognizable date column.
        # Skip that worksheet rather than crashing the
        # complete upload.
        # ----------------------------------------------------

        if date_col is None:

            continue

        # ----------------------------------------------------
        # Process each row.
        # ----------------------------------------------------

        for _, row in dataframe.iterrows():

            try:

                raw_date = row.get(
                    date_col
                )

                if raw_date is None:

                    continue

                parsed_date = pd.to_datetime(
                    raw_date,
                    dayfirst=True,
                    errors="coerce"
                )

                if pd.isna(
                    parsed_date
                ):

                    continue

                txn_date = (
                    parsed_date.date()
                )

            except Exception:

                continue

            # ------------------------------------------------
            # Description.
            # ------------------------------------------------

            description = ""

            if description_col is not None:

                value = row.get(
                    description_col
                )

                try:

                    if not pd.isna(value):

                        description = str(
                            value
                        )

                except Exception:

                    description = str(
                        value
                    )

            description = _clean_description(
                description
            )

            # ------------------------------------------------
            # Direction.
            # ------------------------------------------------

            direction = None

            if type_col is not None:

                direction = _direction_from_value(
                    row.get(
                        type_col
                    )
                )

            # ------------------------------------------------
            # Debit / Credit.
            # ------------------------------------------------

            debit_value = None
            credit_value = None

            if debit_col is not None:

                debit_value = _to_number(
                    row.get(
                        debit_col
                    )
                )

            if credit_col is not None:

                credit_value = _to_number(
                    row.get(
                        credit_col
                    )
                )

            amount = None

            # Credit.
            if (
                credit_value is not None
                and abs(credit_value) > 0
            ):

                amount = abs(
                    credit_value
                )

                direction = "credit"

            # Debit.
            elif (
                debit_value is not None
                and abs(debit_value) > 0
            ):

                amount = abs(
                    debit_value
                )

                direction = "debit"

            # Single amount.
            elif amount_col is not None:

                raw_amount = _to_number(
                    row.get(
                        amount_col
                    )
                )

                if raw_amount is not None:

                    if raw_amount < 0:

                        amount = abs(
                            raw_amount
                        )

                        direction = "debit"

                    else:

                        amount = abs(
                            raw_amount
                        )

                        if direction is None:

                            direction = "credit"

            # ------------------------------------------------
            # Direction fallback.
            # ------------------------------------------------

            if direction is None:

                direction = _detect_direction(
                    description
                )

            if amount is None:

                continue

            if direction is None:

                continue

            # ------------------------------------------------
            # Raw row.
            # ------------------------------------------------

            raw_text = " | ".join(
                str(value)
                for value in row.tolist()
            )

            transaction = _make_transaction(
                txn_date=txn_date,
                description=description,
                amount=amount,
                txn_type=direction,
                raw_text=raw_text
            )

            if transaction:

                transactions.append(
                    transaction
                )

    return _deduplicate_transactions(
        transactions
    )


# ============================================================
# FILE TYPE HELPERS
# ============================================================

def _is_pdf(
    filename: str
) -> bool:

    return (
        str(filename or "")
        .lower()
        .endswith(".pdf")
    )


def _is_csv(
    filename: str
) -> bool:

    return (
        str(filename or "")
        .lower()
        .endswith(".csv")
    )


def _is_excel(
    filename: str
) -> bool:

    filename = (
        str(filename or "")
        .lower()
    )

    return (
        filename.endswith(".xlsx")
        or filename.endswith(".xls")
    )


# ============================================================
# PDF APP DETECTION
# ============================================================

def _detect_pdf_app(
    pages
) -> str:

    if not pages:

        return "Generic UPI"

    text = "\n".join(
        pages[:3]
    )

    text = _normalize_spaces(
        text
    )

    upper = text.upper()

    # Navi
    if (
        "VIA NAVI UPI" in upper
        or "NAVI" in upper
    ):

        return "Navi"

    # PhonePe
    if (
        "PHONEPE" in upper
        or "PHONE PE" in upper
    ):

        return "PhonePe"

    # Google Pay
    if (
        "GOOGLE PAY" in upper
        or "GOOGLEPAY" in upper
        or "GPAY" in upper
    ):

        return "Google Pay"

    # Paytm
    if "PAYTM" in upper:

        return "Paytm"

    # Amazon Pay
    if (
        "AMAZON PAY" in upper
        or "AMAZONPAY" in upper
    ):

        return "Amazon Pay"

    # BHIM
    if "BHIM" in upper:

        return "BHIM"

    # Generic UPI.
    if (
        "UPI" in upper
        or "UPI TRANSACTION" in upper
        or "UPI TXN" in upper
    ):

        return "Generic UPI"

    return "Generic UPI"


# ============================================================
# MASTER PDF PARSER
# ============================================================

def parse_pdf(
    file_bytes: bytes
) -> List[Transaction]:

    # --------------------------------------------------------
    # Extract pages.
    # --------------------------------------------------------

    pages = _extract_pdf_pages(
        file_bytes
    )

    if not pages:

        return []

    # --------------------------------------------------------
    # Detect application.
    # --------------------------------------------------------

    app_name = _detect_pdf_app(
        pages
    )

    print(
        "Detected PDF application:",
        app_name
    )

    transactions = []

    # --------------------------------------------------------
    # APP-SPECIFIC PARSER
    # --------------------------------------------------------

    if app_name == "Navi":

        transactions = _parse_navi_pdf(
            pages
        )

    elif app_name == "PhonePe":

        transactions = _parse_phonepe_pdf(
            pages
        )

    elif app_name == "Google Pay":

        transactions = _parse_gpay_pdf(
            pages
        )

    elif app_name == "Paytm":

        transactions = _parse_paytm_pdf(
            pages
        )

    elif app_name == "Amazon Pay":

        transactions = _parse_amazon_pay_pdf(
            pages
        )

    elif app_name == "BHIM":

        transactions = _parse_bhim_pdf(
            pages
        )

    else:

        transactions = _parse_generic_upi_pdf(
            pages
        )

    # --------------------------------------------------------
    # If app-specific parser worked, return results.
    # --------------------------------------------------------

    if transactions:

        transactions = _deduplicate_transactions(
            transactions
        )

        print(
            f"{app_name} parser found:",
            len(transactions),
            "transactions"
        )

        return transactions

    # --------------------------------------------------------
    # FALLBACK 1:
    # Generic UPI parser.
    # --------------------------------------------------------

    print(
        "App-specific parser returned 0 transactions."
    )

    print(
        "Trying generic UPI parser..."
    )

    transactions = _parse_generic_upi_pdf(
        pages
    )

    if transactions:

        transactions = _deduplicate_transactions(
            transactions
        )

        print(
            "Generic UPI parser found:",
            len(transactions),
            "transactions"
        )

        return transactions

    # --------------------------------------------------------
    # FALLBACK 2:
    # Generic bank parser.
    # --------------------------------------------------------

    print(
        "Trying generic bank parser..."
    )

    transactions = _parse_generic_bank_pdf(
        pages
    )

    transactions = _deduplicate_transactions(
        transactions
    )

    print(
        "Generic bank parser found:",
        len(transactions),
        "transactions"
    )

    return transactions


# ============================================================
# MAIN PARSER FUNCTION
# ============================================================

def parse_statement(
    filename: str,
    file_bytes: bytes
) -> List[Transaction]:

    filename = (
        str(filename or "")
        .lower()
        .strip()
    )

    # --------------------------------------------------------
    # PDF
    # --------------------------------------------------------

    if filename.endswith(
        ".pdf"
    ):

        try:

            transactions = parse_pdf(
                file_bytes
            )

            print(
                "PDF parser found:",
                len(transactions),
                "transactions"
            )

            if transactions:

                print(
                    "FIRST TRANSACTION:"
                )

                print(
                    transactions[0]
                )

            print(
                "=" * 50
            )

            return transactions

        except Exception as error:

            print(
                "PDF parser error:",
                repr(error)
            )

            return []

    # --------------------------------------------------------
    # CSV
    # --------------------------------------------------------

    if filename.endswith(
        ".csv"
    ):

        transactions = _parse_csv(
            file_bytes
        )

        print(
            "CSV parser found:",
            len(transactions),
            "transactions"
        )

        return transactions

    # --------------------------------------------------------
    # Excel XLSX / XLS
    # --------------------------------------------------------

    if (
        filename.endswith(".xlsx")
        or filename.endswith(".xls")
    ):

        transactions = _parse_excel(
            file_bytes
        )

        print(
            "Excel parser found:",
            len(transactions),
            "transactions"
        )

        return transactions

    # --------------------------------------------------------
    # Unsupported file.
    # --------------------------------------------------------

    raise ValueError(
        "Unsupported file type. "
        "Please upload PDF, CSV, XLSX or XLS."
    )