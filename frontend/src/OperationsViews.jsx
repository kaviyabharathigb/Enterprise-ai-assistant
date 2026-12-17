import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { API_BASE_URL, apiFetch } from "./api";

const headings = {
  overview: ["OPERATIONS OVERVIEW", "Your operations, in one place."],
  incidents: ["INCIDENT INVESTIGATOR", "Turn service signals into a grounded report."],
  agent: ["CONTROLLED AGENT", "Investigate, gather evidence, request approval."],
  mcp: ["MODEL CONTEXT PROTOCOL", "Discover and call real MCP tools."],
  approvals: ["HUMAN APPROVALS", "Review proposed actions before execution."],
  analytics: ["AI ANALYTICS", "Monitor requests, incidents, and tool activity."],
  settings: ["ADMIN SETTINGS", "Manage workspace accounts and access roles."],
};

async function request(path, options) {
  const response = await apiFetch(`${API_BASE_URL}${path}`, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || `Request failed (${response.status}).`);
  return data;
}

function useResource(path) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  async function refresh() {
    setLoading(true);
    try { setData(await request(path)); setError(""); }
    catch (err) { setError(err.message); }
    finally { setLoading(false); }
  }
  useEffect(() => { refresh(); }, [path]);
  return { data, error, loading, refresh };
}

function Shell({ view, children, actions }) {
  const [eyebrow, title] = headings[view];
  return <div className="ops-page">
    <div className="ops-page-heading"><div><div className="knowledge-eyebrow">{eyebrow}</div><h1>{title}</h1></div>{actions}</div>
    {children}
  </div>;
}

function Notice({ error, children }) {
  if (error) return <div className="ops-notice error" role="alert">{error}</div>;
  if (children) return <div className="ops-notice" role="status">{children}</div>;
  return null;
}

function Metric({ label, value, detail }) {
  return <article className="ops-metric"><span>{label}</span><strong>{value ?? "—"}</strong>{detail && <small>{detail}</small>}</article>;
}

export function OverviewView({ onNavigate }) {
  const { data, error, loading, refresh } = useResource("/api/v1/analytics/overview");
  return <Shell view="overview" actions={<button className="primary-button" onClick={refresh}>Refresh</button>}>
    <Notice error={error} />
    <div className="ops-metrics">
      <Metric label="AI requests" value={loading ? "…" : data?.total_ai_requests} detail={`${data?.successful_ai_requests ?? 0} successful`} />
      <Metric label="Open incidents" value={loading ? "…" : data?.open_incidents} />
      <Metric label="Pending approvals" value={loading ? "…" : data?.pending_approvals} />
      <Metric label="Support tickets" value={loading ? "…" : data?.tickets_created} />
    </div>
    <section className="ops-card"><div className="ops-card-title"><div><h2>Operations workspace</h2><p>Start an investigation or review the evidence gathered by the assistant.</p></div></div>
      <div className="ops-shortcuts">
        <button onClick={() => onNavigate("incidents")}>Investigate an incident <span>→</span></button>
        <button onClick={() => onNavigate("agent")}>Run the incident workflow <span>→</span></button>
        <button onClick={() => onNavigate("approvals")}>Review pending actions <span>→</span></button>
        <button onClick={() => onNavigate("mcp")}>Explore MCP tools <span>→</span></button>
      </div>
      <p className="ops-footnote">The included health and incident records are synthetic demo data. No live infrastructure is probed.</p>
    </section>
  </Shell>;
}

export function IncidentView() {
  const [form, setForm] = useState({ title: "Payment API elevated 503 responses", service: "payments-api", severity: "high", endpoint: "POST /api/v1/payments", status_code: 503, error_message: "Upstream gateway timed out", logs: "Synthetic demo: 503 rate increased over a 10 minute window. Gateway timeout observed; upstream root cause is not confirmed.", description: "Payment submissions are intermittently failing. Investigate possible upstream dependency issues and recommend checks." });
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const incidents = useResource("/api/v1/incidents?limit=30");
  function set(field, value) { setForm((current) => ({ ...current, [field]: value })); }
  async function submit(event) {
    event.preventDefault(); setLoading(true); setError("");
    try { setResult(await request("/api/v1/incidents/investigate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...form, status_code: form.status_code ? Number(form.status_code) : null }) })); incidents.refresh(); }
    catch (err) { setError(err.message); }
    finally { setLoading(false); }
  }
  return <Shell view="incidents"><Notice error={error || incidents.error} />
    <div className="ops-columns">
      <section className="ops-card"><div className="ops-card-title"><div><h2>Incident details</h2><p>Logs and incident text are treated as untrusted input.</p></div></div>
        <form className="ops-form" onSubmit={submit}>
          <label>Title<input required maxLength="240" value={form.title} onChange={(e) => set("title", e.target.value)} /></label>
          <div className="ops-form-row"><label>Service<input required value={form.service} onChange={(e) => set("service", e.target.value)} /></label><label>Severity<select value={form.severity} onChange={(e) => set("severity", e.target.value)}><option>low</option><option>medium</option><option>high</option><option>critical</option></select></label></div>
          <div className="ops-form-row"><label>Endpoint<input value={form.endpoint} onChange={(e) => set("endpoint", e.target.value)} /></label><label>HTTP status<input type="number" min="100" max="599" value={form.status_code} onChange={(e) => set("status_code", e.target.value)} /></label></div>
          <label>Error message<input value={form.error_message} onChange={(e) => set("error_message", e.target.value)} /></label>
          <label>Incident description<textarea required rows="3" value={form.description} onChange={(e) => set("description", e.target.value)} /></label>
          <label>Application logs<textarea rows="4" value={form.logs} onChange={(e) => set("logs", e.target.value)} /></label>
          <button className="primary-button" disabled={loading}>{loading ? "Investigating…" : "Investigate incident"}</button>
        </form>
      </section>
      <div className="ops-stack">
        {result && <section className="ops-card"><div className="ops-card-title"><div><h2>Investigation report</h2><p>Incident {result.incident.id}</p></div><span className="ops-badge">{result.incident.severity}</span></div>
          <div className="ops-report">{result.incident.report}</div>
          <div className="ops-evidence-grid"><div><strong>Observed facts</strong><ul>{result.incident.confirmed_facts.map((x, i) => <li key={i}>{x}</li>)}</ul></div><div><strong>Unconfirmed hypotheses</strong><ul>{result.incident.hypotheses.map((x, i) => <li key={i}>{x}</li>)}</ul></div></div>
          <div className="ops-source-list">{result.sources.map((source, i) => <details key={i}><summary>[S{i + 1}] {source.filename}</summary><p>{source.excerpt}</p></details>)}</div>
        </section>}
        <section className="ops-card"><div className="ops-card-title"><div><h2>Recent incidents</h2><p>Records in the synthetic operations feed.</p></div><button className="subtle-button" onClick={incidents.refresh}>Refresh</button></div>
          {incidents.loading ? <p className="ops-footnote">Loading incidents…</p> : incidents.data?.map((item) => <article className="ops-list-row" key={item.id}><div><strong>{item.title}</strong><small>{item.service} · HTTP {item.status_code ?? "—"} · {item.status}</small></div><span className="ops-badge">{item.severity}</span></article>)}
        </section>
      </div>
    </div>
  </Shell>;
}

export function AgentView() {
  const [prompt, setPrompt] = useState("Investigate the recent payment API failures and prepare a support ticket.");
  const [run, setRun] = useState(null); const [error, setError] = useState(""); const [loading, setLoading] = useState(false);
  async function submit(event) { event.preventDefault(); setLoading(true); setError(""); try { setRun(await request("/api/v1/agents/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ request: prompt }) })); } catch (err) { setError(err.message); } finally { setLoading(false); } }
  return <Shell view="agent"><Notice error={error} />
    <div className="ops-columns"><section className="ops-card"><div className="ops-card-title"><div><h2>Run a bounded workflow</h2><p>Maximum four declared MCP steps. Ticket creation is held for approval.</p></div></div>
      <form className="ops-form" onSubmit={submit}><label>Request<textarea rows="5" minLength="8" maxLength="4000" value={prompt} onChange={(e) => setPrompt(e.target.value)} /></label><button className="primary-button" disabled={loading}>{loading ? "Running tools…" : "Investigate and prepare ticket"}</button></form>
      {run && <><div className="ops-run-state">Run status <span className="ops-badge">{run.status}</span></div><ol className="ops-plan">{run.plan.map((step) => <li key={step.step}><strong>{step.tool}</strong><small>{step.purpose}</small></li>)}</ol><div className="ops-footnote">Run ID: {run.id}</div></>}
    </section><section className="ops-card"><div className="ops-card-title"><div><h2>Agent findings</h2><p>Evidence is collected through the MCP client.</p></div></div>
      {run?.result ? <><div className="ops-report">{run.result.report}</div><div className="ops-notice">Support ticket approval is pending: {run.result.pending_approval_id}</div><details className="ops-json"><summary>Tool execution evidence</summary><pre>{JSON.stringify(run.tool_executions, null, 2)}</pre></details></> : <div className="ops-empty">Run the workflow to see its plan, tool calls, report, and approval request.</div>}
    </section></div>
  </Shell>;
}

export function MCPView() {
  const { data, error, loading, refresh } = useResource("/api/v1/mcp/tools");
  const [toolName, setToolName] = useState("check_api_health");
  const [args, setArgs] = useState('{"service":"payments-api"}');
  const [result, setResult] = useState(null); const [callError, setCallError] = useState(""); const [calling, setCalling] = useState(false);
  async function callTool(event) { event.preventDefault(); setCalling(true); setCallError(""); try { const response = await request("/api/v1/mcp/call", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: toolName, arguments: JSON.parse(args) }) }); setResult(response.result); } catch (err) { setCallError(err.message); } finally { setCalling(false); } }
  return <Shell view="mcp" actions={<button className="subtle-button" onClick={refresh}>Refresh registry</button>}><Notice error={error || callError} />
    <div className="ops-columns"><section className="ops-card"><div className="ops-card-title"><div><h2>Registered MCP tools</h2><p>Discovered through a FastMCP client session.</p></div></div>
      {loading ? <p>Connecting to MCP server…</p> : data?.tools.map((tool) => <article className="ops-list-row" key={tool.name}><div><strong>{tool.name}</strong><small>{tool.description}</small></div><span className="ops-badge">MCP</span></article>)}
    </section><section className="ops-card"><div className="ops-card-title"><div><h2>Call a tool</h2><p>Calls are sent through the MCP protocol; ticket creation only prepares an approval.</p></div></div>
      <form className="ops-form" onSubmit={callTool}><label>Tool<select value={toolName} onChange={(e) => setToolName(e.target.value)}>{(data?.tools || []).map((tool) => <option key={tool.name} value={tool.name}>{tool.name}</option>)}</select></label><label>Arguments (JSON)<textarea rows="6" value={args} onChange={(e) => setArgs(e.target.value)} /></label><button className="primary-button" disabled={calling}>{calling ? "Calling…" : "Call MCP tool"}</button></form>
      {result && <pre className="ops-output">{JSON.stringify(result, null, 2)}</pre>}
    </section></div>
  </Shell>;
}

export function ApprovalsView() {
  const [notice, setNotice] = useState(""); const [error, setError] = useState("");
  const approvals = useResource("/api/v1/approvals?limit=100"); const tickets = useResource("/api/v1/tickets?limit=50"); const audit = useResource("/api/v1/audit?limit=100");
  async function decide(id, decision) { setNotice(""); setError(""); try { await request(`/api/v1/approvals/${id}/${decision}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }); setNotice(`Approval ${decision}d.`); approvals.refresh(); tickets.refresh(); audit.refresh(); } catch (err) { setError(err.message); } }
  return <Shell view="approvals"><Notice error={error} >{notice}</Notice>
    <section className="ops-card"><div className="ops-card-title"><div><h2>Approval queue</h2><p>Only administrators can execute recognized actions. Reviewer identity comes from the signed-in account.</p></div></div>
      {approvals.loading ? <p>Loading approvals…</p> : approvals.data?.filter((item) => item.status === "pending").length ? approvals.data.filter((item) => item.status === "pending").map((item) => <article className="ops-approval" key={item.id}><div className="ops-card-title"><div><h3>{item.action.replaceAll("_", " ")}</h3><p>{item.reason}</p></div><span className="ops-badge">pending</span></div><p><strong>Potential impact:</strong> {item.impact}</p><pre className="ops-output">{JSON.stringify(item.payload, null, 2)}</pre><div className="ops-actions"><button className="primary-button" onClick={() => decide(item.id, "approve")}>Approve and execute</button><button className="subtle-button danger-button" onClick={() => decide(item.id, "reject")}>Reject</button></div></article>) : <div className="ops-empty">No pending actions.</div>}
    </section>
    <div className="ops-columns"><section className="ops-card"><div className="ops-card-title"><div><h2>Support tickets</h2><p>Approved ticket requests appear here.</p></div></div>{tickets.data?.map((ticket) => <article className="ops-list-row" key={ticket.id}><div><strong>{ticket.title}</strong><small>{ticket.priority} · {ticket.status} · {ticket.id}</small></div></article>)}{!tickets.data?.length && <div className="ops-empty">No tickets have been created.</div>}</section>
      <section className="ops-card"><div className="ops-card-title"><div><h2>Audit history</h2><p>Recent approval and ticket actions.</p></div></div>{audit.data?.slice(0, 12).map((event) => <article className="ops-list-row" key={event.id}><div><strong>{event.action}</strong><small>{event.actor} · {new Date(event.created_at).toLocaleString()}</small></div></article>)}{!audit.data?.length && <div className="ops-empty">No audit events yet.</div>}</section></div>
  </Shell>;
}

export function AnalyticsView() {
  const stats = useResource("/api/v1/analytics/overview"); const audit = useResource("/api/v1/audit?limit=100"); const series = useResource("/api/v1/analytics/timeseries?days=14");
  const [evaluation, setEvaluation] = useState(null); const [evaluationError, setEvaluationError] = useState(""); const [evaluating, setEvaluating] = useState(false);
  const metrics = stats.data;
  async function evaluate() { setEvaluating(true); setEvaluationError(""); try { setEvaluation(await request("/api/v1/analytics/evaluate", { method: "POST" })); } catch (err) { setEvaluationError(err.message); } finally { setEvaluating(false); } }
  return <Shell view="analytics" actions={<div className="ops-actions"><button className="subtle-button" onClick={() => { stats.refresh(); audit.refresh(); series.refresh(); }}>Refresh</button><button className="primary-button" onClick={evaluate} disabled={evaluating}>{evaluating ? "Evaluating…" : "Run retrieval evaluation"}</button></div>}><Notice error={stats.error || audit.error || series.error || evaluationError} />
    <div className="ops-metrics"><Metric label="AI requests" value={metrics?.total_ai_requests ?? (stats.loading ? "…" : 0)} /><Metric label="Successful requests" value={metrics?.successful_ai_requests ?? (stats.loading ? "…" : 0)} /><Metric label="Failed requests" value={metrics?.failed_ai_requests ?? (stats.loading ? "…" : 0)} /><Metric label="Average tool duration" value={metrics ? `${metrics.average_tool_duration_ms.toFixed(0)} ms` : "—"} /></div>
    <div className="ops-metrics"><Metric label="Tool success rate" value={metrics ? `${(metrics.tool_success_rate * 100).toFixed(0)}%` : "—"} /><Metric label="Open incidents" value={metrics?.open_incidents ?? "—"} /><Metric label="Pending approvals" value={metrics?.pending_approvals ?? "—"} /><Metric label="Tickets created" value={metrics?.tickets_created ?? "—"} /></div>
    <div className="ops-columns"><section className="ops-card"><div className="ops-card-title"><div><h2>AI request outcomes</h2><p>Successful and failed API requests per day.</p></div></div><div className="ops-chart"><ResponsiveContainer width="100%" height={240}><LineChart data={series.data?.requests || []} margin={{ top: 8, right: 10, left: -20, bottom: 0 }}><CartesianGrid strokeDasharray="3 3" stroke="#d9e6e3" /><XAxis dataKey="date" tick={{ fontSize: 9 }} tickFormatter={(value) => value.slice(5)} /><YAxis allowDecimals={false} tick={{ fontSize: 9 }} /><Tooltip /><Legend wrapperStyle={{ fontSize: 10 }} /><Line type="monotone" dataKey="success" name="Successful" stroke="#0f766e" strokeWidth={2} dot={false} /><Line type="monotone" dataKey="failure" name="Failed" stroke="#dc756a" strokeWidth={2} dot={false} /></LineChart></ResponsiveContainer></div></section>
      <section className="ops-card"><div className="ops-card-title"><div><h2>MCP tool activity</h2><p>Successful and failed tool executions per day.</p></div></div><div className="ops-chart"><ResponsiveContainer width="100%" height={240}><BarChart data={series.data?.tool_calls || []} margin={{ top: 8, right: 10, left: -20, bottom: 0 }}><CartesianGrid strokeDasharray="3 3" stroke="#d9e6e3" /><XAxis dataKey="date" tick={{ fontSize: 9 }} tickFormatter={(value) => value.slice(5)} /><YAxis allowDecimals={false} tick={{ fontSize: 9 }} /><Tooltip /><Legend wrapperStyle={{ fontSize: 10 }} /><Bar dataKey="succeeded" name="Succeeded" fill="#0f766e" radius={[3, 3, 0, 0]} /><Bar dataKey="failed" name="Failed" fill="#dc756a" radius={[3, 3, 0, 0]} /></BarChart></ResponsiveContainer></div></section></div>
    {evaluation && <section className="ops-card"><div className="ops-card-title"><div><h2>Retrieval evaluation</h2><p>Precision@{evaluation.k}: {(evaluation.precision_at_k * 100).toFixed(0)}% · Recall@{evaluation.k}: {(evaluation.recall_at_k * 100).toFixed(0)}% across {evaluation.case_count} synthetic cases.</p></div></div>{evaluation.results.map((item) => <article className="ops-list-row" key={item.id}><div><strong>{item.id}</strong><small>Expected: {item.expected_document} · Retrieved: {item.retrieved_documents.join(", ") || "none"} · Precision {item.precision.toFixed(2)}</small></div></article>)}<p className="ops-footnote">{evaluation.limitations}</p></section>}
    <section className="ops-card"><div className="ops-card-title"><div><h2>Recent audit events</h2><p>Metrics are derived from persisted request and tool records. Token usage and cost are not provided by the current Gemini response adapter.</p></div></div>{audit.data?.map((event) => <article className="ops-list-row" key={event.id}><div><strong>{event.action}</strong><small>{event.entity_type} · {event.actor} · {new Date(event.created_at).toLocaleString()}</small></div></article>)}{!audit.loading && !audit.data?.length && <div className="ops-empty">No events recorded yet.</div>}</section>
  </Shell>;
}

export function SettingsView() {
  const users = useResource("/api/v1/auth/users");
  const [form, setForm] = useState({ email: "", password: "", role: "user" });
  const [notice, setNotice] = useState(""); const [error, setError] = useState(""); const [saving, setSaving] = useState(false);
  async function create(event) {
    event.preventDefault(); setSaving(true); setError(""); setNotice("");
    try {
      await request("/api/v1/auth/users", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(form) });
      setNotice("Account created. Share the credentials with the account owner through a secure channel.");
      setForm({ email: "", password: "", role: "user" }); users.refresh();
    } catch (err) { setError(err.message); }
    finally { setSaving(false); }
  }
  async function update(user, changes) {
    setError(""); setNotice("");
    try { await request(`/api/v1/auth/users/${user.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(changes) }); setNotice(`Updated ${user.email}.`); users.refresh(); }
    catch (err) { setError(err.message); }
  }
  return <Shell view="settings"><Notice error={error || users.error}>{notice}</Notice>
    <div className="ops-columns"><section className="ops-card"><div className="ops-card-title"><div><h2>Create workspace account</h2><p>New accounts require a password of at least 12 characters.</p></div></div>
      <form className="ops-form" onSubmit={create}><label>Email<input type="email" required value={form.email} onChange={(e) => setForm((v) => ({ ...v, email: e.target.value }))} /></label><label>Temporary password<input type="password" minLength="12" maxLength="256" required value={form.password} onChange={(e) => setForm((v) => ({ ...v, password: e.target.value }))} /></label><label>Role<select value={form.role} onChange={(e) => setForm((v) => ({ ...v, role: e.target.value }))}><option value="user">Standard user</option><option value="admin">Administrator</option></select></label><button className="primary-button" disabled={saving}>{saving ? "Creating…" : "Create account"}</button></form>
    </section><section className="ops-card"><div className="ops-card-title"><div><h2>Accounts and roles</h2><p>Administrators can deactivate accounts and change roles.</p></div><button className="subtle-button" onClick={users.refresh}>Refresh</button></div>
      {users.loading ? <p>Loading accounts…</p> : users.data?.map((user) => <article className="ops-list-row" key={user.id}><div><strong>{user.email}</strong><small>{user.role} · {user.is_active ? "active" : "inactive"}</small></div><div className="ops-actions"><button className="subtle-button" onClick={() => update(user, { role: user.role === "admin" ? "user" : "admin" })}>{user.role === "admin" ? "Make standard" : "Make admin"}</button><button className="subtle-button danger-button" onClick={() => update(user, { is_active: !user.is_active })}>{user.is_active ? "Deactivate" : "Reactivate"}</button></div></article>)}
      {!users.loading && !users.error && !users.data?.length && <div className="ops-empty">No accounts found. Run the administrator bootstrap command first.</div>}
    </section></div>
    <section className="ops-card"><div className="ops-card-title"><div><h2>Security settings</h2><p>Production authentication is enabled with AUTH_REQUIRED=true. Access tokens expire after the configured interval. Password hashes use scrypt, account roles are rechecked against PostgreSQL, and sensitive endpoints require administrator access.</p></div></div></section>
  </Shell>;
}
