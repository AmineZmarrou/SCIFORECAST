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
      <div className="table-wrap"><table>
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
      </table></div>
    </>
  );
}

export default function ForecastsPage({ sessionId }: { sessionId: string }) {
  const { data, error, loading } = useApi(() => api.forecasts(sessionId), [sessionId]);
  if (loading) return <Loading what="Chargement des tendances" />;
  if (error) return <ErrorBox error={error} />;
  const d = data!;
  // Première année affichée : 2017 pour le pilote, sinon la première année où le sujet a des travaux.
  const firstYear = d.inferred_profile
    ? (d.series.find((p) => (p.counts.xai_in_ai ?? 0) > 0)?.year ?? 2017) : 2017;
  const rows: Record<number, any> = {};
  for (const p of d.series) {
    if (p.year < firstYear || p.share === null) continue;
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
  // Effectif de la première période des mots-clés : en dessous de 100 travaux, les parts sont fragiles.
  const startTotal = d.keywords?.keywords?.periods?.[0]?.total;
  const smallStart = startTotal !== undefined && startTotal < 100 ? startTotal : null;

  return (
    <section className="space-y-4">
      {!d.same_query && (
        <div className="box warn">
          Les tendances affichées sont celles du sujet pilote (<code>{d.trend_query}</code>), pas celles de cette
          session (<code>{d.session_query}</code>). Pour calculer celles de cette session, lancez l'étape
          « Tendances » dans l'onglet « Traitements » (environ une minute, sans LLM).
        </div>
      )}
      {d.same_query && d.inferred_profile && (
        <div className="box">
          Discipline de référence choisie automatiquement : <b>{d.reference_label}</b> (sous-discipline OpenAlex{" "}
          {d.reference_subfield}, la plus fréquente parmi les travaux de la requête). Mots-clés qui reprennent la
          requête exclus. Ces tendances ne sont pas auditées.
        </div>
      )}
      <h2>Part de « {d.same_query ? d.topic_label : "IA explicable (XAI)"} » dans les publications en{" "}
        {d.same_query ? d.reference_label : "Artificial Intelligence"}</h2>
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
            <Legend formatter={(v) => <span style={{ color: "#1c2e29" }}>{v}</span>} />
            <Area isAnimationActive={false} connectNulls dataKey="band" name="Intervalle empirique 80 %" fill="#eebb5d" fillOpacity={0.3} stroke="none" />
            <Line isAnimationActive={false} connectNulls dataKey="observed" name="Observé" stroke="#114f3e" strokeWidth={2} dot />
            <Line isAnimationActive={false} connectNulls dataKey="partial" name="Année incomplète" stroke="#999" strokeDasharray="4 4" dot />
            <Line isAnimationActive={false} connectNulls dataKey="forecast" name={`Prévision (${d.chosen_model})`} stroke="#d38b2e" strokeDasharray="6 3" dot />
            <Line isAnimationActive={false} connectNulls dataKey="baseline" name="Baseline (dernière valeur)" stroke="#777" strokeDasharray="2 2" dot={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <p><strong>Modèle retenu :</strong> {d.chosen_reason}.</p>
      {!d.tested && (
        <div className="box warn">
          Aucun test sur le passé n'a été possible : la prévision prolonge la dernière valeur observée.
          Si la croissance récente continue, elle sous-estime l'évolution ; à lire comme un plancher
          indicatif, pas comme une tendance.
        </div>
      )}
      {d.scores.length > 0 && <div className="table-wrap"><table>
        <thead><tr><th>Modèle</th><th>Erreur relative moyenne</th><th>Prévisions testées</th><th>Bat la baseline</th></tr></thead>
        <tbody>
          {d.scores.map((s) => (
            <tr key={s.model}>
              <td>{s.model}</td><td>{(s.mape * 100).toFixed(1)} %</td><td>{s.n}</td>
              <td>{s.model === "naive" ? "baseline" : s.beats_baseline ? <Badge tone="good">oui</Badge> : <Badge tone="bad">non</Badge>}</td>
            </tr>
          ))}
        </tbody>
      </table></div>}
      <div className="table-wrap"><table>
        <thead><tr><th>Année</th><th>Part prévue</th><th>Intervalle 80 %</th></tr></thead>
        <tbody>
          {d.forecast.map((f) => (
            <tr key={f.year}><td>{f.year}</td><td>{pct(f.value)}</td>
              <td>{f.low !== null ? `${pct(f.low)} – ${pct(f.high)}` : "non estimable"}</td></tr>
          ))}
        </tbody>
      </table></div>
      <p className="muted small">L'intervalle repose sur très peu d'erreurs passées : il est indicatif, pas calibré. Aucune probabilité n'est annoncée.</p>
      <ul className="small muted">{d.notes.map((n) => <li key={n}>{n}</li>)}</ul>
      {d.keywords?.keywords && (
        <>
          <h2>Mots-clés</h2>
          {smallStart !== null && (
            <div className="box warn">
              La première période ne compte que {smallStart} travaux : une part de 10 % y représente
              environ {Math.max(1, Math.round(smallStart / 10))} article(s). Un mot n'est classé « en recul » qu'avec au
              moins 10 travaux au départ ; les rapports restent à lire avec prudence.
            </div>
          )}
          <KeywordTable title="En forte hausse" items={d.keywords.keywords.emerging} ratio="growth" />
          <KeywordTable title="En recul" items={d.keywords.keywords.declining} ratio="decline" />
          <p className="muted small">Mots-clés attribués automatiquement par OpenAlex : un mot « en recul » peut avoir été remplacé par un synonyme.</p>
        </>
      )}
    </section>
  );
}
