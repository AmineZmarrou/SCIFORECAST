import { Link } from "react-router-dom";
import { api } from "../api";
import { Badge, ErrorBox, Loading, StatCard } from "../components";
import { ArrowRightIcon, LayersIcon, PlusIcon } from "../icons";
import { useApi } from "../useApi";

export default function SessionsPage() {
  const { data, error, loading } = useApi(() => api.sessions(), []);
  if (loading) return <Loading what="Chargement des sessions" />;
  if (error) return <ErrorBox error={error} />;
  const totalPapers = data?.reduce((sum, s) => sum + (s.retained ?? 0), 0) ?? 0;
  const completedCount = data?.filter((s) => s.status === "completed").length ?? 0;
  return (
    <section className="page-enter mt-6 space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="inline-flex items-center gap-1.5 text-[0.7rem] font-semibold uppercase tracking-wider text-brand-700 dark:text-brand-300">
            <LayersIcon size={13} /> Espace de veille
          </p>
          <h1 className="mt-1">Études</h1>
          <p className="muted mt-1 text-sm">Les clients peuvent consulter toutes ces études. Ouvrez une étude pour préparer ses fiches, sa synthèse ou ses tendances.</p>
        </div>
        <Link to="/search" className="btn-accent">
          <PlusIcon size={16} />
          Nouvelle recherche
        </Link>
      </div>

      {data && data.length > 0 && (
        <div className="grid gap-3 sm:grid-cols-3">
          <StatCard label="Études" value={data.length} hint="collectes enregistrées" />
          <StatCard label="Articles collectés" value={totalPapers.toLocaleString("fr-FR")} hint="cumul sur les sessions" accent="amber" />
          <StatCard label="Terminées" value={`${completedCount}/${data.length}`} hint="collectes terminées" accent="neutral" />
        </div>
      )}

      {!data?.length ? (
        <div className="card flex flex-col items-center gap-3 py-12 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-300">
            <LayersIcon size={22} />
          </div>
          <h3 className="text-base font-semibold">Aucune session</h3>
          <p className="muted max-w-md text-sm">Lancez une première collecte OpenAlex pour explorer des articles, générer des fiches vérifiées et suivre les tendances.</p>
          <Link to="/search" className="btn-accent mt-1">
            <PlusIcon size={15} /> Lancer une recherche
          </Link>
        </div>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Requête</th>
                <th className="w-32">Statut</th>
                <th className="w-28 text-right">Articles</th>
                <th className="w-48">Date</th>
                <th className="w-10" aria-hidden="true" />
              </tr>
            </thead>
            <tbody>
              {data.map((s) => (
                <tr key={s.id} className="group transition hover:bg-brand-50/45 dark:hover:bg-[#172520]">
                  <td>
                    <Link
                      to={`/sessions/${s.id}/papers`}
                      className="font-medium text-ink transition group-hover:text-brand-700 dark:text-ink-dark dark:group-hover:text-brand-300"
                    >
                      {s.query}
                    </Link>
                    <div className="mt-1 font-mono text-[0.72rem] text-slate-400 dark:text-[#6f8980]">{s.id}</div>
                  </td>
                  <td>
                    <Badge tone={s.status === "completed" ? "good" : "warn"}>
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${
                          s.status === "completed"
                            ? "bg-emerald-500 dark:bg-emerald-400"
                            : "bg-amber-500 dark:bg-amber-400"
                        }`}
                      />
                      {({ completed: "Terminée", partial: "Partielle", failed: "Échec", running: "En cours", cancelled: "Annulée" } as Record<string, string>)[s.status] ?? s.status}
                    </Badge>
                  </td>
                  <td className="text-right font-medium tabular-nums">{s.retained}</td>
                  <td className="muted text-xs tabular-nums">{new Date(s.started_at).toLocaleString("fr-FR")}</td>
                  <td className="text-right">
                    <Link
                      to={`/sessions/${s.id}/papers`}
                      aria-label={`Ouvrir ${s.query}`}
                      className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-slate-400 transition group-hover:bg-brand-100/70 group-hover:text-brand-700 dark:text-[#6f8980] dark:group-hover:bg-brand-500/20 dark:group-hover:text-brand-300"
                    >
                      <ArrowRightIcon size={15} />
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
