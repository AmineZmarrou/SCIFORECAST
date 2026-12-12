import {
  Area, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { api, type KeywordTrend } from "../api";
import { Badge, ErrorBox, Loading, pct } from "../components";
import { useApi } from "../useApi";

function KeywordTable({ title, items, ratio }: { title: string; items: KeywordTrend[]; ratio: "growth" | "decline" }) {
  if (!items.length) return null;
  const periods = Object.keys(items[0].shares);
  return (
    <>
      <h4>{title}</h4>
      <table>
        <thead><tr><th>Mot-clé</th>{periods.map((p) => <th key={p}>{p}</th>)}<th>Rapport</th></tr></thead>
        <tbody>
          {items.slice(0, 10).map((k) => (
            <tr key={k.label}>
              <td>{k.label}</td>
              {periods.map((p) => <td key={p}>{pct(k.shares[p], 1)}</td>)}
              <td>{k[ratio] ? `×${k[ratio]!.toFixed(1)}` : "nouveau"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

export default function ForecastsPage({ sessionId }: { sessionId: string }) {
  const { data, error, loading } = useApi(() => api.forecasts(sessionId), [sessionId]);
  if (loading) return <Loading what="Chargement des tendances" />;
  if (error) return <ErrorBox error={error} />;
  const d = data!;
  const rows: Record<number, any> = {};
  for (const p of d.series) {
    if (p.year < 2017 || p.share === null) continue;
    rows[p.year] = { year: p.year, observed: p.complete ? p.share * 100 : null,
      partial: !p.complete ? p.share * 100 : null, brk: p.coverage_break };
  }
  const last = d.series.filter((p) => p.complete && p.share !== null).at(-1);
  if (last) rows[last.year] = { ...rows[last.year], forecast: last.share! * 100, band: [last.share! * 100, last.share! * 100] };
  for (const f of d.forecast) {
    rows[f.year] = { ...(rows[f.year] ?? { year: f.year }), forecast: f.value * 100,
      band: f.low !== null && f.high !== null ? [f.low * 100, f.high * 100] : undefined };
  }
  for (const f of d.baseline_forecast) rows[f.year] = { ...rows[f.year], baseline: f.value * 100 };
  const chart = Object.values(rows).sort((a, b) => a.year - b.year);
  const breaks = d.series.filter((p) => p.coverage_break).map((p) => p.year);

  return (
    <section>
      {!d.same_query && (
        <div className="box warn">
          Les tendances ont été calculées pour une autre requête (<code>{d.trend_query}</code>) que celle de cette
          session (<code>{d.session_query}</code>).
        </div>
      )}
      <h2>Part de la XAI dans les publications en IA</h2>
      <p className="muted small">
        Indicateur normalisé : il neutralise l'essentiel des changements de couverture d'OpenAlex.
        Ruptures de couverture : {breaks.join(", ") || "aucune"}. Il mesure l'activité de publication, ni l'adoption ni une causalité.
      </p>
      <div className="chart">
        <ResponsiveContainer width="100%" height={320}>
          <ComposedChart data={chart} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="year" />
            <YAxis unit=" %" />
            <Tooltip formatter={(v: any) => (Array.isArray(v) ? `${v[0].toFixed(2)} – ${v[1].toFixed(2)} %` : `${Number(v).toFixed(2)} %`)} />
            <Legend />
            <Area isAnimationActive={false} connectNulls dataKey="band" name="Intervalle empirique 80 %" fill="#c7d7f5" stroke="none" />
            <Line isAnimationActive={false} connectNulls dataKey="observed" name="Observé" stroke="#1f4e9c" strokeWidth={2} dot />
            <Line isAnimationActive={false} connectNulls dataKey="partial" name="Année incomplète" stroke="#999" strokeDasharray="4 4" dot />
            <Line isAnimationActive={false} connectNulls dataKey="forecast" name={`Prévision (${d.chosen_model})`} stroke="#d9822b" strokeDasharray="6 3" dot />
            <Line isAnimationActive={false} connectNulls dataKey="baseline" name="Baseline (dernière valeur)" stroke="#777" strokeDasharray="2 2" dot={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <p><strong>Modèle retenu :</strong> {d.chosen_reason}.</p>
      <table>
        <thead><tr><th>Modèle</th><th>Erreur relative moyenne</th><th>Prévisions testées</th><th>Bat la baseline</th></tr></thead>
        <tbody>
          {d.scores.map((s) => (
            <tr key={s.model}>
              <td>{s.model}</td><td>{(s.mape * 100).toFixed(1)} %</td><td>{s.n}</td>
              <td>{s.model === "naive" ? "baseline" : s.beats_baseline ? <Badge tone="good">oui</Badge> : <Badge tone="bad">non</Badge>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <table>
        <thead><tr><th>Année</th><th>Part prévue</th><th>Intervalle 80 %</th></tr></thead>
        <tbody>
          {d.forecast.map((f) => (
            <tr key={f.year}><td>{f.year}</td><td>{pct(f.value)}</td>
              <td>{f.low !== null ? `${pct(f.low)} – ${pct(f.high)}` : "non estimable"}</td></tr>
          ))}
        </tbody>
      </table>
      <p className="muted small">L'intervalle repose sur très peu d'erreurs passées : il est indicatif, pas calibré. Aucune probabilité n'est annoncée.</p>
      <ul className="small muted">{d.notes.map((n) => <li key={n}>{n}</li>)}</ul>
      {d.keywords?.keywords && (
        <>
          <h2>Mots-clés</h2>
          <KeywordTable title="En forte hausse" items={d.keywords.keywords.emerging} ratio="growth" />
          <KeywordTable title="En recul" items={d.keywords.keywords.declining} ratio="decline" />
          <p className="muted small">Mots-clés attribués automatiquement par OpenAlex : un mot « en recul » peut avoir été remplacé par un synonyme.</p>
        </>
      )}
    </section>
  );
}
