import { useEffect, useState, type ReactNode } from "react";

import {
  authenticatedFetch,
  fetchCurrentUser,
  initializeAuth,
  signIn,
  signOut,
  type AuthUser,
} from "./auth";

type SalesOrder = {
  id: string;
  sap_order_id: string;
  company_code: string;
  customer_id: string;
  status: string;
  order_date: string;
  promised_date: string;
  amount: string;
  currency: string;
  source_system: string;
  synced_at: string;
};

type Page = {
  items: SalesOrder[];
  next_cursor: string | null;
  as_of: string | null;
};

type ColumnKey =
  | "order"
  | "company"
  | "customer"
  | "status"
  | "orderDate"
  | "promisedDate"
  | "amount"
  | "synced";

const columnLabels: Record<ColumnKey, string> = {
  order: "Order",
  company: "Company",
  customer: "Customer",
  status: "Status",
  orderDate: "Order date",
  promisedDate: "Promised",
  amount: "Amount",
  synced: "Last synced",
};

const defaultColumnOrder: ColumnKey[] = [
  "order",
  "company",
  "customer",
  "status",
  "orderDate",
  "promisedDate",
  "amount",
  "synced",
];

type AuthState = "checking" | "anonymous" | "authenticated" | "error";

async function fetchOrders(params: {
  cursor: string | null;
  companyCode: string;
  status: string;
  customerId: string;
  dateFrom: string;
  dateTo: string;
  currency: string;
  search: string;
  limit: number;
}) {
  const search = new URLSearchParams({ limit: String(params.limit) });
  if (params.cursor) search.set("cursor", params.cursor);
  if (params.companyCode) search.set("company_code", params.companyCode);
  if (params.status) search.set("status", params.status);
  if (params.customerId.trim()) search.set("customer_id", params.customerId.trim());
  if (params.dateFrom) search.set("order_date_from", params.dateFrom);
  if (params.dateTo) search.set("order_date_to", params.dateTo);
  if (params.currency) search.set("currency", params.currency);
  if (params.search) search.set("search", params.search);

  const response = await authenticatedFetch(`/api/v1/sales-orders?${search}`);
  if (!response.ok) throw new Error(`API returned ${response.status}`);
  return (await response.json()) as Page;
}

function useOrdersQuery(
  params: {
    cursor: string | null;
    companyCode: string;
    status: string;
    customerId: string;
    dateFrom: string;
    dateTo: string;
    currency: string;
    search: string;
  },
  enabled: boolean,
) {
  const [data, setData] = useState<Page>();
  const [error, setError] = useState<Error>();
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    if (!enabled) return;
    let active = true;
    setIsLoading(true);
    setData(undefined);
    setError(undefined);

    fetchOrders({ ...params, limit: 50 })
      .then((page) => {
        if (active) setData(page);
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause : new Error(String(cause)));
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
    };
  }, [
    enabled,
    params.cursor,
    params.companyCode,
    params.status,
    params.customerId,
    params.dateFrom,
    params.dateTo,
    params.currency,
    params.search,
  ]);

  return { data, error, isLoading, isError: Boolean(error) };
}

export default function App() {
  const [authState, setAuthState] = useState<AuthState>("checking");
  const [authError, setAuthError] = useState("");
  const [user, setUser] = useState<AuthUser>();
  const [companyCode, setCompanyCode] = useState("");
  const [status, setStatus] = useState("");
  const [customerId, setCustomerId] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [currency, setCurrency] = useState("");
  const [searchText, setSearchText] = useState("");
  const [search, setSearch] = useState("");
  const [cursor, setCursor] = useState<string | null>(null);
  const [history, setHistory] = useState<(string | null)[]>([null]);
  const [columnOrder, setColumnOrder] = useState(defaultColumnOrder);
  const [draggedColumn, setDraggedColumn] = useState<ColumnKey>();

  useEffect(() => {
    let active = true;
    initializeAuth()
      .then(async (authenticated) => {
        if (!active) return;
        if (!authenticated) {
          setAuthState("anonymous");
          return;
        }
        try {
          const currentUser = await fetchCurrentUser();
          if (active) {
            setUser(currentUser);
            setAuthState("authenticated");
          }
        } catch (cause) {
          if (active) {
            setAuthError(cause instanceof Error ? cause.message : String(cause));
            setAuthState("error");
          }
        }
      })
      .catch((cause: unknown) => {
        if (active) {
          setAuthError(cause instanceof Error ? cause.message : String(cause));
          setAuthState("error");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSearch(searchText.trim());
      setCursor(null);
      setHistory([null]);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [searchText]);

  const query = useOrdersQuery(
    { cursor, companyCode, status, customerId, dateFrom, dateTo, currency, search },
    authState === "authenticated",
  );

  const resetPagination = () => {
    setCursor(null);
    setHistory([null]);
  };

  const moveColumn = (source: ColumnKey, target: ColumnKey) => {
    setColumnOrder((columns) => {
      const next = [...columns];
      const sourceIndex = next.indexOf(source);
      const targetIndex = next.indexOf(target);
      if (sourceIndex < 0 || targetIndex < 0 || sourceIndex === targetIndex) return columns;
      next.splice(sourceIndex, 1);
      next.splice(targetIndex, 0, source);
      return next;
    });
  };

  const moveColumnBy = (column: ColumnKey, offset: number) => {
    const index = columnOrder.indexOf(column);
    const target = columnOrder[index + offset];
    if (target) moveColumn(column, target);
  };

  const nextPage = () => {
    if (!query.data?.next_cursor) return;
    setHistory((items) => [...items, cursor]);
    setCursor(query.data.next_cursor);
  };

  const previousPage = () => {
    setHistory((items) => {
      const next = items.slice(0, -1);
      setCursor(next[next.length - 1] ?? null);
      return next;
    });
  };

  const resetFilters = () => {
    setCompanyCode("");
    setStatus("");
    setCustomerId("");
    setDateFrom("");
    setDateTo("");
    setCurrency("");
    setSearchText("");
    setSearch("");
    resetPagination();
  };

  const handleSignIn = () => {
    signIn().catch((cause: unknown) => {
      setAuthError(cause instanceof Error ? cause.message : String(cause));
      setAuthState("error");
    });
  };

  const handleSignOut = () => {
    signOut().catch((cause: unknown) => {
      setAuthError(cause instanceof Error ? cause.message : String(cause));
    });
  };

  if (authState === "checking") {
    return <main className="auth-page"><div className="auth-card">Checking sign-in…</div></main>;
  }

  if (authState === "anonymous" || authState === "error") {
    return (
      <main className="auth-page">
        <section className="auth-card">
          <p className="eyebrow">Enterprise intelligence POC</p>
          <h1>Sales orders</h1>
          <p>Sign in with the configured identity provider to view authorized sales data.</p>
          {authError && <p className="state error" role="alert">{authError}</p>}
          <button type="button" onClick={handleSignIn}>Sign in</button>
        </section>
      </main>
    );
  }

  return (
    <main>
      <header>
        <div>
          <p className="eyebrow">Enterprise intelligence POC</p>
          <h1>Sales orders</h1>
          <p className="signed-in">Signed in as {user?.username} · Company scope: {user?.company_codes.join(", ")}</p>
        </div>
        <div className="header-actions">
          <span className="source">Source: Mock SAP</span>
          <button type="button" className="secondary" onClick={handleSignOut}>Sign out</button>
        </div>
      </header>

      <section className="filters" aria-label="Sales order filters">
        <label>
          Search orders or customers
          <input
            type="search"
            value={searchText}
            maxLength={100}
            placeholder="SAP order ID or customer ID"
            onChange={(event) => setSearchText(event.target.value)}
          />
        </label>
        <label>
          Company code
          <select value={companyCode} onChange={(event) => { setCompanyCode(event.target.value); resetPagination(); }}>
            <option value="">All authorized companies</option>
            {user?.company_codes.map((code) => <option key={code} value={code}>{code}</option>)}
          </select>
        </label>
        <label>
          Status
          <select value={status} onChange={(event) => { setStatus(event.target.value); resetPagination(); }}>
            <option value="">All statuses</option>
            <option value="OPEN">Open</option>
            <option value="IN_PROCESS">In process</option>
            <option value="DELIVERED">Delivered</option>
            <option value="DELAYED">Delayed</option>
            <option value="CANCELLED">Cancelled</option>
          </select>
        </label>
        <label>
          Customer ID
          <input value={customerId} maxLength={36} onChange={(event) => { setCustomerId(event.target.value); resetPagination(); }} />
        </label>
        <label>
          Order date from
          <input type="date" value={dateFrom} onChange={(event) => { setDateFrom(event.target.value); resetPagination(); }} />
        </label>
        <label>
          Order date to
          <input type="date" value={dateTo} onChange={(event) => { setDateTo(event.target.value); resetPagination(); }} />
        </label>
        <label>
          Currency
          <select value={currency} onChange={(event) => { setCurrency(event.target.value); resetPagination(); }}>
            <option value="">All currencies</option>
            <option value="INR">INR</option>
            <option value="USD">USD</option>
            <option value="EUR">EUR</option>
          </select>
        </label>
        <button type="button" className="secondary" onClick={resetFilters}>Reset</button>
      </section>

      {query.isLoading && <div className="state">Loading orders…</div>}
      {query.isError && <div className="state error" role="alert">{query.error?.message}</div>}
      {query.data && (
        <>
          <p className="freshness">
            {query.data.as_of ? `Data current through ${new Date(query.data.as_of).toLocaleString()}` : "No sync timestamp available"}
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  {columnOrder.map((column, index) => (
                    <th
                      key={column}
                      draggable
                      onDragStart={(event) => {
                        event.dataTransfer.effectAllowed = "move";
                        setDraggedColumn(column);
                      }}
                      onDragOver={(event) => event.preventDefault()}
                      onDrop={(event) => {
                        event.preventDefault();
                        if (draggedColumn) moveColumn(draggedColumn, column);
                        setDraggedColumn(undefined);
                      }}
                      onDragEnd={() => setDraggedColumn(undefined)}
                      className={draggedColumn === column ? "dragging" : undefined}
                    >
                      <div className="column-heading">
                        <span>{columnLabels[column]}</span>
                        <span className="column-controls">
                          <button
                            type="button"
                            aria-label={`Move ${columnLabels[column]} left`}
                            disabled={index === 0}
                            onClick={() => moveColumnBy(column, -1)}
                          >
                            ‹
                          </button>
                          <button
                            type="button"
                            aria-label={`Move ${columnLabels[column]} right`}
                            disabled={index === columnOrder.length - 1}
                            onClick={() => moveColumnBy(column, 1)}
                          >
                            ›
                          </button>
                        </span>
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {query.data.items.map((order) => {
                  const cells: Record<ColumnKey, ReactNode> = {
                    order: <><strong>{order.sap_order_id}</strong><small>{order.source_system}</small></>,
                    company: order.company_code,
                    customer: order.customer_id,
                    status: <span className={`badge ${order.status.toLowerCase()}`}>{order.status}</span>,
                    orderDate: order.order_date,
                    promisedDate: order.promised_date,
                    amount: <span className="amount">{order.amount} {order.currency}</span>,
                    synced: new Date(order.synced_at).toLocaleString(),
                  };
                  return (
                    <tr key={order.id}>
                      {columnOrder.map((column) => <td key={column}>{cells[column]}</td>)}
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {query.data.items.length === 0 && <div className="state">No orders match these filters.</div>}
          </div>
          <nav className="pagination" aria-label="Pagination">
            <button type="button" onClick={previousPage} disabled={history.length <= 1}>Previous</button>
            <button type="button" onClick={nextPage} disabled={!query.data.next_cursor}>Next</button>
          </nav>
        </>
      )}
    </main>
  );
}
