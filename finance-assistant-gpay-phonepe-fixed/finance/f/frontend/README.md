# Finance Assistant — GPay & PhonePe

Professional React + Vite frontend with FastAPI backend.

## Supported
- Google Pay / GPay PDF statements
- PhonePe PDF statements
- CSV conversion endpoint retained for backend use

## Backend

```powershell
cd E:\finance-assistant-gpay-phonepe-fixed\finance\f\backend
.\venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload
```

Backend:
- http://127.0.0.1:8000
- http://127.0.0.1:8000/docs
- POST http://127.0.0.1:8000/api/statements/convert
- GET http://127.0.0.1:8000/health

## Frontend

```powershell
cd E:\finance-assistant-gpay-phonepe-fixed\finance\f\frontend
npm install
npm run dev
```

Frontend:
- http://localhost:5173

## Important
The frontend starts with **zero transactions**. There are no hard-coded demo transactions.
Old `finance_transactions` localStorage data is ignored and removed. Imported transactions use the versioned `finance_assistant_transactions_v2` key.

The frontend calls:
`POST http://127.0.0.1:8000/api/statements/convert`

A compatibility `/api/statements/parse` route is also provided for older frontend builds.
