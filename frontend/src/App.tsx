import { useEffect, useState } from "react";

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

const apiUrl = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

async function fetchOrders(params: {
  cursor: string | null;
  companyCode: string;
  status: string;
  customerId: string;
  dateFrom: string;
  dateTo: string;
  currency: string;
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

  const response = await fetch(`${apiUrl}/api/v1/sales-orders?${search}`);
  if (!response.ok) throw new Error(`API returned ${response.status}`);
  return (await response.json()) as Page;
}

function useOrdersQuery(params: {
  cursor: string | null;
  companyCode: string;
  status: string;
  customerId: string;
  dateFrom: string;
  dateTo: string;
  currency: string;
}) {
  const [data, setData] = useState<Page>();
  const [error, setError] = useState<Error>();
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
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
    params.cursor,
    params.companyCode,
    params.status,
    params.customerId,
    params.dateFrom,
    params.dateTo,
    params.currency,
  ]);

  return { data, error, isLoading, isError: Boolean(error) };
}

export default function App() {
  const [companyCode, setCompanyCode] = useState("");
  const [status, setStatus] = useState("");
  const [customerId, setCustomerId] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [currency, setCurrency] = useState("");
  const [cursor, setCursor] = useState<string | null>(null);
  const [history, setHistory] = useState<(string | null)[]>([null]);

  const query = useOrdersQuery({ cursor, companyCode, status, customerId, dateFrom, dateTo, currency });

  const resetPagination = () => {
    setCursor(null);
    setHistory([null]);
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
    setCursor(null);
    setHistory([null]);
  };

  return (
    <main>
      <header>
        <div>
          <p className="eyebrow">Enterprise intelligence POC</p>
          <h1>Sales orders</h1>
        </div>
        <span className="source">Source: Mock SAP</span>
      </header>

      <section className="filters" aria-label="Sales order filters">
        <label>
          Company code
          <select value={companyCode} onChange={(event) => { setCompanyCode(event.target.value); resetPagination(); }}>
            <option value="">All companies</option>
            <option value="1000">1000</option>
            <option value="2000">2000</option>
            <option value="3000">3000</option>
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
                  <th>Order</th>
                  <th>Company</th>
                  <th>Customer</th>
                  <th>Status</th>
                  <th>Promised</th>
                  <th className="amount">Amount</th>
                </tr>
              </thead>
              <tbody>
                {query.data.items.map((order) => (
                  <tr key={order.id}>
                    <td><strong>{order.sap_order_id}</strong><small>{order.source_system}</small></td>
                    <td>{order.company_code}</td>
                    <td>{order.customer_id}</td>
                    <td><span className={`badge ${order.status.toLowerCase()}`}>{order.status}</span></td>
                    <td>{order.promised_date}</td>
                    <td className="amount">{order.amount} {order.currency}</td>
                  </tr>
                ))}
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
