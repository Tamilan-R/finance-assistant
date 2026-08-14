import React, { useEffect, useMemo, useState } from "react";
import {
  BarChart3, ChevronRight, FileUp, LayoutDashboard, Menu, ReceiptText,
  Sparkles, WalletCards, X, ShieldCheck, Smartphone, Search, Bell,
  CheckCircle2, AlertCircle
} from "lucide-react";
import { NavLink, Route, Routes, useLocation } from "react-router-dom";

const API_BASE = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");

const API_ENDPOINT = `${API_BASE}/api/statements/convert`;
const STORAGE_KEY = "finance_assistant_transactions_v3";
const LEGACY_STORAGE_KEYS = [
  "finance_assistant_transactions_v2",
  "finance_transactions",
  "finance_assistant_transactions",
  "transactions",
];

function formatINR(value) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(value) || 0);
}

function normalizeTransactions(items) {
  if (!Array.isArray(items)) return [];

  return items
    .filter(Boolean)
    .map((t) => ({
      date: t.date || "",
      description: t.description || "UPI Transaction",
      amount: Number(t.amount) || 0,
      type:
        t.type === "credit" || Number(t.amount) > 0
          ? "credit"
          : "debit",
      category: t.category || "Other",
    }));
}

function Layout({ children }) {
  const [open, setOpen] = useState(false);
  const location = useLocation();

  const nav = [
    { to: "/", label: "Overview", icon: LayoutDashboard },
    { to: "/upload", label: "Upload Statement", icon: FileUp },
    { to: "/transactions", label: "Transactions", icon: ReceiptText },
    { to: "/analytics", label: "Analytics", icon: BarChart3 },
  ];

  return (
    <div className="app-shell">
      <aside className={`sidebar ${open ? "sidebar-open" : ""}`}>
        <div className="brand">
          <div className="brand-mark"><WalletCards size={21} /></div>
          <div>
            <strong>Finance Assistant</strong>
            <span>Smart money insights</span>
          </div>
          <button
            className="icon-btn mobile-close"
            onClick={() => setOpen(false)}
            aria-label="Close menu"
          >
            <X size={20} />
          </button>
        </div>

        <div className="side-section">
          <span className="side-label">WORKSPACE</span>
          {nav.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `nav-item ${isActive ? "active" : ""}`
              }
            >
              <Icon size={19} />
              <span>{label}</span>
              {location.pathname === to && (
                <ChevronRight className="nav-arrow" size={16} />
              )}
            </NavLink>
          ))}
        </div>

        <div className="support-card">
          <div className="support-icon"><ShieldCheck size={19} /></div>
          <div>
            <strong>Privacy first</strong>
            <p>Statements are processed through your local application backend.</p>
          </div>
        </div>

        <div className="side-footer">
          <span>Supported statements</span>
          <div className="app-pills">
            <span>Google Pay</span>
            <span>PhonePe</span>
          </div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <button
            className="icon-btn mobile-menu"
            onClick={() => setOpen(true)}
            aria-label="Open menu"
          >
            <Menu size={22} />
          </button>
          <div className="top-title">
            <span>Finance Assistant</span>
            <small>Personal finance workspace</small>
          </div>
          <div className="top-actions">
            <button className="icon-btn" aria-label="Notifications">
              <Bell size={19} />
            </button>
            <div className="avatar">FA</div>
          </div>
        </header>
        <main className="content">{children}</main>
      </div>
    </div>
  );
}

function PageHeading({ eyebrow, title, subtitle, action }) {
  return (
    <div className="page-heading">
      <div>
        <span className="eyebrow">{eyebrow}</span>
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </div>
      {action}
    </div>
  );
}

function StatCard({ label, value, note, icon }) {
  return (
    <div className="stat-card">
      <div className="stat-top">
        <span>{label}</span>
        <div className="stat-icon">{icon}</div>
      </div>
      <strong>{value}</strong>
      <small>{note}</small>
    </div>
  );
}

function EmptyDashboard() {
  return (
    <section className="panel empty-dashboard">
      <div className="empty-icon"><ReceiptText size={27} /></div>
      <h3>No statement imported yet</h3>
      <p>
        Upload a Google Pay or PhonePe PDF to populate your dashboard.
        Nothing is preloaded.
      </p>
      <NavLink className="primary-btn" to="/upload">
        Upload statement <ChevronRight size={17} />
      </NavLink>
    </section>
  );
}

function Overview({ transactions }) {
  const income = transactions
    .filter((t) => t.amount > 0)
    .reduce((sum, t) => sum + t.amount, 0);

  const expense = Math.abs(
    transactions
      .filter((t) => t.amount < 0)
      .reduce((sum, t) => sum + t.amount, 0)
  );

  const balance = income - expense;

  return (
    <>
      <PageHeading
        eyebrow="OVERVIEW"
        title="Good to see you."
        subtitle="Import a statement to understand your spending and income."
        action={
          <NavLink className="primary-btn" to="/upload">
            <FileUp size={18} /> Upload statement
          </NavLink>
        }
      />

      <div className="stat-grid">
        <StatCard
          label="Net balance"
          value={formatINR(balance)}
          note="From imported transactions"
          icon={<WalletCards />}
        />
        <StatCard
          label="Total income"
          value={formatINR(income)}
          note="Credits detected"
          icon={<BarChart3 />}
        />
        <StatCard
          label="Total spending"
          value={formatINR(expense)}
          note="Debits detected"
          icon={<ReceiptText />}
        />
      </div>

      <section className="panel hero-panel">
        <div className="hero-copy">
          <div className="mini-badge">
            <Sparkles size={15} /> GPay & PhonePe analysis
          </div>
          <h2>Turn your payment statement into useful insights.</h2>
          <p>
            Upload an original Google Pay or PhonePe PDF and Finance Assistant
            extracts the transactions into one clean workspace.
          </p>
          <div className="hero-actions">
            <NavLink className="primary-btn" to="/upload">
              Analyze statement <ChevronRight size={17} />
            </NavLink>
            <NavLink className="secondary-btn" to="/analytics">
              View analytics
            </NavLink>
          </div>
        </div>

        <div className="hero-visual">
          <div className="phone-card">
            <div className="phone-head">
              <Smartphone size={17} /> Statement preview
            </div>
            <div className="phone-row">
              <span>Imported data</span>
              <b>{transactions.length}</b>
            </div>
            <div className="phone-row">
              <span>Supported apps</span>
              <b>2</b>
            </div>
            <div className="phone-total">
              <span>Status</span>
              <strong>{transactions.length ? "Ready" : "Waiting"}</strong>
            </div>
          </div>
        </div>
      </section>

      {transactions.length === 0 ? (
        <EmptyDashboard />
      ) : (
        <section className="section-row">
          <div className="panel table-panel">
            <div className="panel-heading">
              <div>
                <h3>Recent transactions</h3>
                <p>Latest imported activity</p>
              </div>
              <NavLink to="/transactions" className="text-link">
                View all <ChevronRight size={15} />
              </NavLink>
            </div>
            <TransactionTable transactions={transactions.slice(0, 5)} />
          </div>

          <div className="panel insight-panel">
            <div className="panel-heading">
              <div>
                <h3>Quick insight</h3>
                <p>Based on imported data</p>
              </div>
            </div>
            <div className="insight-number">{formatINR(expense)}</div>
            <p className="muted">
              Total spending detected from the imported statement.
            </p>
            <div className="progress">
              <span
                style={{
                  width: `${Math.min(
                    100,
                    expense ? Math.max(10, (expense / (income + expense)) * 100) : 0
                  )}%`,
                }}
              />
            </div>
            <div className="insight-meta">
              <span>Spending activity</span>
              <b>{transactions.length} txns</b>
            </div>
          </div>
        </section>
      )}
    </>
  );
}

function Upload({ onTransactions }) {
  const [file, setFile] = useState(null);
  const [status, setStatus] = useState(null);
  const [loading, setLoading] = useState(false);

  async function processFile() {
    if (!file) {
      setStatus({
        type: "warning",
        message: "Choose a Google Pay or PhonePe PDF first.",
      });
      return;
    }

    setLoading(true);
    setStatus(null);

    try {
      const form = new FormData();
      form.append("file", file);

      const response = await fetch(API_ENDPOINT, {
        method: "POST",
        body: form,
      });

      const contentType = response.headers.get("content-type") || "";
      const data = contentType.includes("application/json")
        ? await response.json()
        : null;

      if (!response.ok) {
        const detail =
          data?.detail ||
          `Server returned ${response.status}. Check the backend endpoint.`;
        throw new Error(detail);
      }

      const parsed = normalizeTransactions(data?.transactions);

      if (!parsed.length) {
        throw new Error("The backend returned 0 transactions.");
      }

      onTransactions(parsed);
      setStatus({
        type: "success",
        message: `Successfully imported ${parsed.length} transaction(s).`,
      });
    } catch (error) {
      const message =
        error instanceof TypeError
          ? `Cannot reach FastAPI at ${API_BASE}. Start Uvicorn and keep it running.`
          : error.message;

      setStatus({ type: "warning", message });
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <PageHeading
        eyebrow="STATEMENT IMPORT"
        title="Upload your statement"
        subtitle="Import an original Google Pay or PhonePe PDF and let the parser organize your transactions."
      />

      <div className="upload-layout">
        <section className="panel upload-panel">
          <div className={`drop-zone ${file ? "has-file" : ""}`}>
            <div className="upload-icon"><FileUp size={28} /></div>

            <h2>{file ? file.name : "Drop your statement here"}</h2>

            <p>
              {file
                ? `${(file.size / 1024 / 1024).toFixed(2)} MB selected`
                : "or choose a PDF from your computer"}
            </p>

            <label className="secondary-btn file-btn">
              Choose PDF
              <input
                type="file"
                accept=".pdf,application/pdf"
                onChange={(event) => {
                  setFile(event.target.files?.[0] || null);
                  setStatus(null);
                }}
              />
            </label>

            <small>Supported: Google Pay and PhonePe PDF statements</small>
          </div>

          <button
            className="primary-btn process-btn"
            onClick={processFile}
            disabled={loading || !file}
          >
            {loading ? "Processing statement..." : "Process statement"}
            {!loading && <ChevronRight size={17} />}
          </button>

          {status && (
            <div className={`status ${status.type}`}>
              {status.type === "success" ? (
                <CheckCircle2 size={15} />
              ) : (
                <AlertCircle size={15} />
              )}
              <span>{status.message}</span>
            </div>
          )}
        </section>

        <section className="panel checklist">
          <h3>Before you upload</h3>

          {[
            "Use the original PDF downloaded from Google Pay or PhonePe.",
            "Make sure the statement contains transaction history.",
            "Keep the FastAPI backend running on port 8000.",
          ].map((text, index) => (
            <div className="check-row" key={text}>
              <span>{index + 1}</span>
              <p>{text}</p>
            </div>
          ))}

          <div className="api-note">
            <b>Backend endpoint</b>
            <code>POST {API_ENDPOINT}</code>
          </div>
        </section>
      </div>
    </>
  );
}

function Transactions({ transactions }) {
  const [query, setQuery] = useState("");

  const filtered = transactions.filter((t) =>
    `${t.description} ${t.date} ${t.type} ${t.category}`
      .toLowerCase()
      .includes(query.toLowerCase())
  );

  return (
    <>
      <PageHeading
        eyebrow="TRANSACTIONS"
        title="Transaction history"
        subtitle={`${filtered.length} transaction(s) currently visible.`}
      />

      <section className="panel table-panel">
        <div className="toolbar">
          <div className="search-box">
            <Search size={17} />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search transactions..."
            />
          </div>
        </div>

        <TransactionTable
          transactions={filtered}
          emptyText="No transactions yet. Upload a statement first."
        />
      </section>
    </>
  );
}

function TransactionTable({
  transactions,
  emptyText = "No transactions yet.",
}) {
  if (!transactions.length) {
    return <div className="empty-state">{emptyText}</div>;
  }

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Date</th>
            <th>Description</th>
            <th>Category</th>
            <th>Type</th>
            <th className="amount-col">Amount</th>
          </tr>
        </thead>

        <tbody>
          {transactions.map((transaction, index) => {
            const credit =
              transaction.type === "credit" || transaction.amount > 0;

            return (
              <tr
                key={`${transaction.date}-${transaction.description}-${index}`}
              >
                <td>{transaction.date}</td>
                <td><b>{transaction.description}</b></td>
                <td>{transaction.category || "Other"}</td>
                <td>
                  <span className={`type-pill ${credit ? "credit" : "debit"}`}>
                    {credit ? "Credit" : "Debit"}
                  </span>
                </td>
                <td
                  className={`amount-col ${
                    credit ? "positive" : "negative"
                  }`}
                >
                  {credit ? "+" : "−"}{" "}
                  {formatINR(Math.abs(transaction.amount))}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function Analytics({ transactions }) {
  const income = transactions
    .filter((t) => t.amount > 0)
    .reduce((sum, t) => sum + t.amount, 0);

  const expense = Math.abs(
    transactions
      .filter((t) => t.amount < 0)
      .reduce((sum, t) => sum + t.amount, 0)
  );

  const max = Math.max(income, expense, 1);

  return (
    <>
      <PageHeading
        eyebrow="ANALYTICS"
        title="Financial insights"
        subtitle="Income and spending calculated only from your imported statement."
      />

      <div className="analytics-grid">
        <section className="panel chart-panel">
          <div className="panel-heading">
            <div>
              <h3>Income vs spending</h3>
              <p>Current imported data</p>
            </div>
          </div>

          {transactions.length ? (
            <div className="bars">
              <div className="bar-item">
                <div className="bar-track">
                  <div
                    className="bar-fill income"
                    style={{ height: `${Math.max(8, (income / max) * 100)}%` }}
                  />
                </div>
                <b>Income</b>
                <span>{formatINR(income)}</span>
              </div>

              <div className="bar-item">
                <div className="bar-track">
                  <div
                    className="bar-fill expense"
                    style={{ height: `${Math.max(8, (expense / max) * 100)}%` }}
                  />
                </div>
                <b>Spending</b>
                <span>{formatINR(expense)}</span>
              </div>
            </div>
          ) : (
            <div className="empty-state">
              Upload a statement to see analytics.
            </div>
          )}
        </section>

        <section className="panel breakdown">
          <h3>Statement summary</h3>
          <div className="break-row">
            <span>Transactions</span>
            <b>{transactions.length}</b>
          </div>
          <div className="break-row">
            <span>Credits</span>
            <b className="positive">{formatINR(income)}</b>
          </div>
          <div className="break-row">
            <span>Debits</span>
            <b className="negative">{formatINR(expense)}</b>
          </div>
          <div className="break-row total">
            <span>Net</span>
            <b>{formatINR(income - expense)}</b>
          </div>
        </section>
      </div>
    </>
  );
}

export default function App() {
  // IMPORTANT:
  // The application must always start empty on a fresh build.
  // Do NOT hydrate the dashboard from old/demo localStorage data.
  // Transactions are added only after a real PDF is successfully processed.
  const [transactions, setTransactions] = useState([]);

  useEffect(() => {
    // Remove data created by older/demo builds so old sample values
    // such as fake balances or transactions can never reappear.
    LEGACY_STORAGE_KEYS.forEach((key) => localStorage.removeItem(key));

    // Also clear the current key once when this clean build is opened
    // for the first time. After that, only real imported transactions
    // written by this application are persisted.
    const CLEAN_START_KEY = "finance_assistant_clean_start_v2";
    if (!localStorage.getItem(CLEAN_START_KEY)) {
      localStorage.removeItem(STORAGE_KEY);
      localStorage.setItem(CLEAN_START_KEY, "1");
    }

    // Keep real imported transactions during normal page refreshes.
    // This value is written only by onTransactions after a successful
    // backend response.
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved) {
      try {
        const parsed = normalizeTransactions(JSON.parse(saved));
        if (parsed.length) setTransactions(parsed);
      } catch {
        localStorage.removeItem(STORAGE_KEY);
      }
    }
  }, []);

  useEffect(() => {
    if (transactions.length) {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(transactions));
    }
  }, [transactions]);

  const value = useMemo(() => ({ transactions }), [transactions]);

  return (
    <Layout>
      <Routes>
        <Route
          path="/"
          element={<Overview transactions={value.transactions} />}
        />
        <Route
          path="/upload"
          element={<Upload onTransactions={setTransactions} />}
        />
        <Route
          path="/transactions"
          element={<Transactions transactions={value.transactions} />}
        />
        <Route
          path="/analytics"
          element={<Analytics transactions={value.transactions} />}
        />
        <Route path="*" element={<Overview transactions={value.transactions} />} />
      </Routes>
    </Layout>
  );
}
