import { useAdmin } from "../role";
import {
  Area, CartesianGrid, ComposedChart, Legend, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { api, type KeywordTrend } from "../api";
import { Badge, ErrorBox, Loading, StatCard, pct } from "../components";
import { AlertTriangleIcon, InfoIcon } from "../icons";
import { useTheme } from "../theme";
import { useApi } from "../useApi";

function KeywordTable({ title, items, ratio }: { title: string; items: KeywordTrend[]; ratio: "growth" | "decline" }) {
  if (!items.length) return null;
  const periods = Object.keys(items[0].shares).sort((a, b) => parseInt(a, 10) - parseInt(b, 10));
  return (
    <>
      <h4>{title}</h4>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Mot-clé</th>
              {periods.map((p) => <th key={p} className="text-right">{p}</th>)}
              <th className="w-28 text-right">Fin / début</th>
            </tr>
          </thead>
          <tbody>
            {items.slice(0, 10).map((k) => (
              <tr key={k.label} className="transition hover:bg-brand-50/40 dark:hover:bg-[#172520]">
                <td className="font-medium">{k.label}</td>
                {periods.map((p) => <td key={p} className="text-right tabular-nums">{pct(k.shares[p], 1)}</td>)}
                <td className="text-right tabular-nums">
                  {k[ratio] != null ? (
                    <Badge tone={ratio === "growth" ? "good" : "warn"}>×{k[ratio]!.toFixed(1)}</Badge>
                  ) : (
                    <Badge>Non calculable</Badge>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export default function ForecastsPage({ sessionId }: { sessionId: string }) {
  const admin = useAdmin();
  const { isDark } = useTheme();
  const { data, error, loading } = useApi(() => api.forecasts(sessionId), [sessionId]);
  if (loading) return <Loading what="Chargement des tendances" />;
  if (!admin && (error?.status === 404 || data?.same_query === false))
    return <p className="box" role="status">Les tendances de cette étude ne sont pas encore disponibles.</p>;
  if (error) return <ErrorBox error={error} />;
  const d = data!;
  // Historique trop court (moins de 5 années utilisables) : série publiée, aucune prévision (F14).
  const noForecast = d.forecast.length === 0;
  const rows: Record<number, any> = {};
  for (const p of d.series) {
    const value = p.share === null ? null : p.share * 100;
    rows[p.year] = { year: p.year, observed: p.complete ? value : null };
  }
  const last = d.series.filter((p) => p.complete && p.share !== null).at(-1);
  const partial = d.series.filter(p => !p.complete && p.share !== null).at(-1);
  const firstForecast = d.forecast[0];
  const anchor = last?.share != null ? { x: last.year, y: last.share * 100 } : null;
  const comparison = partial?.comparison;
  const formatDate = (iso: string) => iso.split("-").reverse().join("/");
  const change = (value: number, previous: number) => previous > 0
    ? (value / previous - 1).toLocaleString("fr-FR", { style: "percent", signDisplay: "always", maximumFractionDigits: 1 })
    : "—";
  const firstBaseline = d.baseline_forecast[0];
  const showBaseline = admin && d.forecast.some(f => f.model !== "naive");
  for (const f of d.forecast) {
    rows[f.year] = { ...(rows[f.year] ?? { year: f.year }), forecast: f.value * 100,
      band: f.low !== null && f.high !== null ? [f.low * 100, f.high * 100] : undefined };
  }
  for (const f of d.baseline_forecast) rows[f.year] = { year: f.year, ...rows[f.year], baseline: f.value * 100 };
  const chart = Object.values(rows).sort((a, b) => a.year - b.year);
  const breaks = d.series.filter((p) => p.coverage_break || p.denominator_break).map((p) => p.year);
  const denomBreaks = d.series.filter((p) => p.denominator_break);
  // Effectif de la première période des mots-clés : en dessous de 100 travaux, les parts sont fragiles.
  const startTotal = d.keywords?.keywords?.periods?.[0]?.total;
  const smallStart = startTotal !== undefined && startTotal < 100 ? startTotal : null;

  const lastForecast = d.forecast.at(-1);
  const distinctModels = new Set(d.forecast.map((f) => f.model)).size > 1;
  const singleInterval = d.forecast.find((f) => f.low !== null && f.high !== null);
  const bias = d.forecast.find((f) => f.bias)?.bias ?? null;

  // Palette du graphique adaptée dynamiquement au mode clair / sombre.
  const c = isDark
    ? {
        grid: "#23362f",
        axis: "#94ada4",
        legendText: "#d9e7e2",
        tooltipBg: "#121c19",
        tooltipBorder: "#2a4138",
        tooltipText: "#e6f0ec",
        observed: "#45b188",
        forecast: "#eebb5d",
        band: "#e5a042",
        bandOpacity: 0.22,
        baseline: "#7f978f",
      }
    : {
        grid: "#dde5e1",
        axis: "#52645f",
        legendText: "#12211d",
        tooltipBg: "#ffffff",
        tooltipBorder: "#d2ddd7",
        tooltipText: "#12211d",
        observed: "#114f3e",
        forecast: "#d38b2e",
        band: "#eebb5d",
        bandOpacity: 0.32,
        baseline: "#6f807a",
      };

  return (
    <section className="space-y-4">
      {!d.same_query && (
        <div className="box warn flex items-start gap-2.5">
          <AlertTriangleIcon size={17} className="mt-0.5 text-amber-600 dark:text-amber-400" />
          <span>
            Les tendances affichées sont celles du sujet pilote (<code className="ref">{d.trend_query}</code>), pas celles de cette
            session (<code className="ref">{d.session_query}</code>). Pour calculer celles de cette session, lancez l'étape
            « Tendances » dans l'onglet « Traitements » (environ une minute, sans LLM).
          </span>
        </div>
      )}
      {admin && d.same_query && d.inferred_profile && (
        <div className="box flex items-start gap-2.5">
          <InfoIcon size={17} className="mt-0.5 text-brand-600 dark:text-brand-400" />
          <span>
            Discipline de référence choisie automatiquement : <b>{d.reference_label}</b> (sous-discipline OpenAlex{" "}
            {d.reference_subfield}, la plus fréquente parmi les travaux de la requête). Mots-clés qui reprennent la
            requête exclus.
          </span>
        </div>
      )}

      {admin ? <div className="card space-y-2 text-sm">
        <p>La période sélectionnée limite les articles du corpus. Pour mesurer la tendance, le modèle utilise
          l’historique OpenAlex du sujet{last && ` jusqu’en ${last.year}, dernière année complète`}.</p>
        {last && lastForecast && d.chosen_model === "naive" && <p>
          Faute de meilleure estimation démontrée, le modèle de référence reconduit la part de {last.year} ({pct(last.share)}) pour {lastForecast.year}.
          Cette estimation ne tient pas compte des données partielles.
        </p>}
      </div> : <div>
        <h1>Tendances et prévisions</h1>
        <p className="muted mt-2 text-sm">La courbe montre la part des publications consacrées à ce sujet dans la discipline « {d.reference_label} ».
          Les projections sont indicatives et s’appuient sur les années complètes disponibles.</p>
        {breaks.length > 0 && <p className="box warn">Le nombre de publications recensées a fortement changé en {breaks.join(", ")}. Comparez ces années avec prudence.</p>}
      </div>}
      <div className={admin ? "grid gap-3 sm:grid-cols-2 lg:grid-cols-4" : "grid gap-3 sm:grid-cols-2"}>
        <StatCard
          label="Dernière part annuelle complète"
          value={last ? pct(last.share) : "—"}
          hint={last ? `année complète ${last.year}` : undefined}
        />
        <StatCard
          label={lastForecast ? `Prévision ${lastForecast.year}` : "Prévision"}
          value={lastForecast ? pct(lastForecast.value) : "—"}
          hint={!admin ? (noForecast ? "Données insuffisantes" : "Estimation") : noForecast ? (d.chosen_model ? "Horizon dépassé, actualisez les tendances" : "historique trop court") : d.chosen_model ?? undefined}
          accent="amber"
        />
        {admin && <>
        <StatCard
          label="Modèle retenu"
          value={d.chosen_model ?? "aucun"}
          hint={noForecast ? "pas de prévision" : d.tested ? "testé sur le passé" : "non testé"}
          accent="neutral"
        />
        <StatCard
          label="Ruptures de couverture"
          value={breaks.length || "Aucune"}
          hint={breaks.length ? breaks.join(", ") : "série homogène"}
          accent="neutral"
        />
        </>}
      </div>

      {admin && <>
      <h2 className="mt-6">
        Part de « {d.same_query ? d.topic_label : "IA explicable (XAI)"} » dans les publications en{" "}
        {d.same_query ? d.reference_label : "Artificial Intelligence"}
      </h2>
      <p className="muted small">
        Cette part rapporte le nombre de publications du sujet dans la discipline au total des publications de cette discipline.
        Elle mesure l’activité de publication. Une variation de la taille de la discipline peut modifier cette part.
      </p>
      {last && firstForecast && partial && <p className="muted small">
        Le pointillé orange relie {last.year} à la projection de {firstForecast.year}. Les données de {partial.year} figurent séparément sous le graphique.
      </p>}
      </>}
      <div className="chart">
        <ResponsiveContainer width="100%" height={340}>
          <ComposedChart data={chart} margin={{ top: 12, right: 20, left: 0, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke={c.grid} />
            <XAxis dataKey="year" interval="preserveStartEnd" minTickGap={10} tick={{ fill: c.axis, fontSize: 12 }} stroke={c.grid} />
            <YAxis unit=" %" tickFormatter={(v: number) => v.toLocaleString("fr-FR", { maximumSignificantDigits: 3 })} tick={{ fill: c.axis, fontSize: 12 }} stroke={c.grid} />
            {/* Les segments relient les points réels sans créer de valeur dans les infobulles. */}
            {anchor && firstForecast && (
              <ReferenceLine segment={[anchor, { x: firstForecast.year, y: firstForecast.value * 100 }]}
                stroke={c.forecast} strokeWidth={2.5} strokeDasharray="7 5" />
            )}
            {anchor && firstBaseline && showBaseline && (
              <ReferenceLine segment={[anchor, { x: firstBaseline.year, y: firstBaseline.value * 100 }]}
                stroke={c.baseline} strokeWidth={1.5} strokeDasharray="3 4" />
            )}
            <Tooltip
              contentStyle={{
                backgroundColor: c.tooltipBg,
                borderColor: c.tooltipBorder,
                borderRadius: "12px",
                color: c.tooltipText,
                fontSize: "13px",
                boxShadow: isDark ? "0 12px 28px rgba(0,0,0,0.45)" : "0 10px 24px rgba(18,33,29,0.12)",
              }}
              labelStyle={{ color: c.axis, fontWeight: 600, marginBottom: 4 }}
              formatter={(v: any) => (Array.isArray(v) ? `${v[0].toFixed(2)} – ${v[1].toFixed(2)} %` : `${Number(v).toFixed(2)} %`)}
            />
            <Legend wrapperStyle={{ paddingTop: 12 }} formatter={(v) => <span style={{ color: c.legendText, fontSize: 13 }}>{v}</span>} />
            {d.forecast.filter(f => f.low !== null).length > 1 && <Area isAnimationActive={false} connectNulls dataKey="band" name="Intervalle empirique 80 %" fill={c.band} fillOpacity={c.bandOpacity} stroke="none" />}
            {d.forecast.filter(f => f.low !== null).length === 1 && singleInterval && (
              <ReferenceLine segment={[{ x: singleInterval.year, y: singleInterval.low! * 100 }, { x: singleInterval.year, y: singleInterval.high! * 100 }]} stroke={c.band} strokeWidth={8} strokeOpacity={0.55} />
            )}
            <Line isAnimationActive={false} dataKey="observed" name="Observé" stroke={c.observed} strokeWidth={2.5} dot={{ r: 3.5, fill: c.observed }} activeDot={{ r: 5 }} />
            {!noForecast && <Line isAnimationActive={false} connectNulls dataKey="forecast" name="Projection" stroke={c.forecast} strokeWidth={2.5} strokeDasharray="7 5" dot={{ r: 5, fill: c.forecast, strokeDasharray: "none" }} activeDot={{ r: 5 }} />}
            {showBaseline && <Line dot={{ r: 3 }} isAnimationActive={false} connectNulls dataKey="baseline" name="Baseline (dernière valeur)" stroke={c.baseline} strokeWidth={1.75} strokeDasharray="2 3" />}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      {admin && partial && (
        <section className="card space-y-3" aria-label="Données provisoires">
          <h3>{partial.year} · données provisoires</h3>
          <p className="text-sm">Seules les années complètes alimentent la courbe et le modèle.
            {comparison && " Le tableau compare les publications depuis le 1er janvier à la même date de chaque année."}</p>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Période</th><th>Sujet dans la discipline</th><th>Total de la discipline</th><th>Part</th></tr></thead>
              <tbody>
                {comparison && <tr>
                  <td>Au {formatDate(comparison.previous_until)}</td>
                  <td>{comparison.previous_subject.toLocaleString("fr-FR")}</td>
                  <td>{comparison.previous_total.toLocaleString("fr-FR")}</td>
                  <td>{pct(comparison.previous_subject / comparison.previous_total)}</td>
                </tr>}
                <tr>
                  <td>{comparison ? "Au " + formatDate(comparison.until) : partial.year}</td>
                  <td>{partial.counts.xai_in_ai.toLocaleString("fr-FR")}</td>
                  <td>{partial.counts.ai.toLocaleString("fr-FR")}</td>
                  <td>{pct(partial.share)}</td>
                </tr>
                {comparison && <tr className="font-medium">
                  <td>Évolution</td>
                  <td>{change(partial.counts.xai_in_ai, comparison.previous_subject)}</td>
                  <td>{change(partial.counts.ai, comparison.previous_total)}</td>
                  <td>{((partial.share! - comparison.previous_subject / comparison.previous_total) * 100)
                    .toLocaleString("fr-FR", {signDisplay: "always", minimumFractionDigits: 2, maximumFractionDigits: 2})} pt</td>
                </tr>}
              </tbody>
            </table>
          </div>
          {comparison && partial.counts.xai_in_ai >= comparison.previous_subject &&
            partial.share! < comparison.previous_subject / comparison.previous_total && (
            <p className="text-sm">La part du sujet diminue parce que le total de la discipline augmente plus vite.
              Le nombre de publications du sujet, lui, ne baisse pas.</p>
          )}
          {!comparison && <p className="muted text-sm">Relancez les tendances pour obtenir la comparaison à dates égales.</p>}
        </section>
      )}
      {admin && denomBreaks.length > 0 && (
        <div className="box warn flex items-start gap-2.5">
          <AlertTriangleIcon size={17} className="mt-0.5 shrink-0 text-amber-600 dark:text-amber-400" />
          <span>
            <b>Variation forte du dénominateur de référence :</b>{" "}
            {denomBreaks.map((p) => `${p.year} (${((p.denominator_change ?? 0) * 100).toLocaleString("fr-FR", { signDisplay: "always", maximumFractionDigits: 0 })} %)`).join(", ")}.
            Une croissance brutale de la sous-discipline fait baisser mécaniquement la part relative même si le nombre d’articles du sujet progresse. Consultez aussi la colonne « Part (total OpenAlex) » ci-dessous.
          </span>
        </div>
      )}
      <details className="card">
        <summary className="cursor-pointer font-medium">Vérifier les données annuelles ({d.series.length} années)</summary>
        <div className="table-wrap mt-3">
          <table>
            <thead><tr><th>Année</th><th>Sujet dans la discipline</th><th>Total de la discipline</th><th>Part (discipline)</th><th>Part (total OpenAlex)</th></tr></thead>
            <tbody>{[...d.series].reverse().map(p => (
              <tr key={p.year}>
                <td>{p.year}{!p.complete && " (provisoire)"}{p.denominator_break && " ⚠"}</td>
                <td>{p.counts.xai_in_ai.toLocaleString("fr-FR")}</td>
                <td>{p.counts.ai.toLocaleString("fr-FR")}</td>
                <td>{pct(p.share, p.share && p.share < .001 ? 4 : 2)}</td>
                <td>{pct(p.share_all ?? null, p.share_all && p.share_all < .001 ? 4 : 3)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </details>
      {lastForecast && (lastForecast.low === null || last?.coverage_break) && (
        <div className="box warn">
          <strong>Projection indicative pour {lastForecast.year}.</strong>{" "}
          {last?.coverage_break && "La couverture OpenAlex a changé pendant la dernière année complète. "}
          {lastForecast.low === null && `Seulement ${lastForecast.error_count ?? 0} erreurs historiques à cette échéance. L’incertitude ne peut pas être chiffrée de façon fiable.`}
        </div>
      )}
      {admin && <>
      <p className="text-sm"><strong>Modèle retenu :</strong> {d.chosen_reason}.</p>
      {d.by_horizon && Object.keys(d.by_horizon).length > 1 && (
        <ul className="muted small list-disc pl-5">
          {Object.values(d.by_horizon)
            .sort((a, b) => a.horizon - b.horizon)
            .map((h) => (
              <li key={h.horizon}>
                <b>Horizon {h.horizon} an{h.horizon > 1 ? "s" : ""} :</b> {h.chosen_model} ({h.chosen_reason})
              </li>
            ))}
        </ul>
      )}
      </>}
      {!d.tested && !noForecast && (
        <div className="box warn flex items-start gap-2.5">
          <AlertTriangleIcon size={17} className="mt-0.5 text-amber-600 dark:text-amber-400" />
          <span>
            Aucun test sur le passé n'a été possible : la prévision prolonge la dernière valeur observée.
            L’évolution future peut être positive ou négative.
          </span>
        </div>
      )}
      {admin && !!d.evaluation?.length && (
        <section className="card space-y-2">
          <h3>Prévisions rejouées sur les années passées</h3>
          <p className="muted">À chaque date, le modèle est choisi avec les seules données disponibles alors.
            Les écarts sont en points de pourcentage. Un biais négatif indique une sous-estimation.
            Ces petits échantillons restent indicatifs.</p>
          <div className="table-wrap"><table>
            <thead><tr><th>Méthode</th><th>Horizon</th><th>Tests</th><th>Erreur absolue moyenne</th><th>Biais moyen</th><th>Cibles dans l’intervalle</th></tr></thead>
            <tbody>{d.evaluation.map(r => <tr key={r.method + r.horizon}>
              <td>{r.method === "procedure" ? "Sélection automatique" : "Dernière valeur"}</td>
              <td>{r.horizon} an{r.horizon > 1 ? "s" : ""}</td><td>{r.n}</td>
              <td>{(100*r.mae).toFixed(4)}</td><td>{(100*r.bias).toFixed(4)}</td>
              <td>{r.with_interval ? r.in_interval + " / " + r.with_interval : "Historique insuffisant"}</td>
            </tr>)}</tbody>
          </table></div>
        </section>
      )}
      {admin && d.scores.length > 0 && (
        <div className="table-wrap">
          <p className="muted p-3">Comparaison à {lastForecast?.horizon ?? 2} ans sur les mêmes dates.
            Une alternative doit réduire l’erreur moyenne d’au moins 10 % et battre la référence sur au moins trois des quatre dernières dates.</p>
          <table>
            <thead>
              <tr>
                <th>Modèle</th>
                <th className="text-right">Erreur absolue moyenne (points)</th>
                <th className="text-right">Prévisions testées</th>
                <th>Victoires sur la référence</th>
              </tr>
            </thead>
            <tbody>
              {d.scores.map((s) => (
                <tr key={s.model}>
                  <td className="font-medium">{s.model}</td>
                  <td className="text-right tabular-nums">{(s.mae * 100).toFixed(4)}</td>
                  <td className="text-right tabular-nums">{s.n}</td>
                  <td>{s.model === "naive" ? <Badge>baseline</Badge> : <Badge>{s.wins ?? "—"} / {s.n}</Badge>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!noForecast && <>
      {admin && distinctModels && (
        <p className="muted small">
          Les horizons ci-dessous utilisent des modèles distincts : chaque ligne précise le modèle retenu pour son échéance.
        </p>
      )}
      <div className="table-wrap">
        <table>
          <thead><tr><th>Année</th>{admin && <th>Modèle</th>}<th className="text-right">Part prévue</th><th className="text-right">Intervalle 80 %</th></tr></thead>
          <tbody>
            {d.forecast.map((f) => (
              <tr key={f.year}>
                <td className="font-medium tabular-nums">{f.year}</td>
                {admin && <td className="muted text-xs">{f.model}</td>}
                <td className="text-right font-medium tabular-nums">{pct(f.value)}</td>
                <td className="muted text-right tabular-nums">{f.low !== null ? `${pct(f.low)} – ${pct(f.high)}` : "non estimable"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {bias && (
        <div className="box warn flex items-start gap-2.5">
          <AlertTriangleIcon size={17} className="mt-0.5 text-amber-600 dark:text-amber-400" />
          <span>
            Sur les années testées, ce modèle a <b>toujours {bias === "under" ? "sous-estimé" : "surestimé"}</b> la
            part : la valeur réelle sera plutôt {bias === "under" ? "dans le haut" : "dans le bas"} de l'intervalle.
          </span>
        </div>
      )}
      {admin ? <p className="muted small">
        Intervalle tiré des erreurs de la procédure complète (au moins 8 au même horizon, sinon « non estimable ») :
        indicatif, pas calibré. Aucune probabilité n'est annoncée. Une part reste comprise entre 0 et 100 %.
      </p> : <p className="muted small">La fourchette reflète les écarts observés lors des prévisions passées. Les résultats réels peuvent en sortir.</p>}
      </>}
      {admin && <ul className="small muted">{d.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
      {d.keywords?.keywords && (
        <>
          <h2>Mots-clés{last ? ` · années complètes jusqu’en ${last.year}` : ""}</h2>
          {smallStart !== null && (
            <div className="box warn flex items-start gap-2.5">
              <AlertTriangleIcon size={17} className="mt-0.5 text-amber-600 dark:text-amber-400" />
              <span>
                La première période ne compte que {smallStart} {smallStart > 1 ? "travaux" : "travail"} : une part de 10 % y représente
                environ {Math.max(1, Math.round(smallStart / 10))} article(s). Un mot n'est classé « en recul » qu'avec au
                moins 10 travaux au départ ; les rapports restent à lire avec prudence.
              </span>
            </div>
          )}
          <KeywordTable title="En forte hausse (part relative)" items={d.keywords.keywords.emerging} ratio="growth" />
          <KeywordTable title="En recul (part relative)" items={d.keywords.keywords.declining} ratio="decline" />
          <p className="muted small">
            Les ratios comparent des <b>parts relatives</b> entre la première et la dernière période (dont les durées peuvent différer, ex. 3 ans contre 1 an) : un mot « en recul » peut continuer de croître en nombre annuel d’articles. Mots-clés attribués automatiquement par OpenAlex.
          </p>
        </>
      )}
    </section>
  );
}
