import { Link } from "react-router-dom";
import { api } from "../api";
import { Badge, ErrorBox, Loading } from "../components";
import { useApi } from "../useApi";

export default function SessionsPage() {
  const { data, error, loading } = useApi(() => api.sessions(), []);
  if (loading) return <Loading what="Chargement des sessions" />;
  if (error) return <ErrorBox error={error} />;
  return (
    <section className="mt-6 space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1>Sessions de recherche</h1>
          <p className="mt-1 text-sm text-slate-500">Chaque session est une collecte OpenAlex et ses traitements.</p>
        </div>
        <Link to="/search" className="inline-flex items-center rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium
          text-white shadow-sm hover:bg-brand-700 hover:text-white">+ Nouvelle recherche</Link>
      </div>
      {!data?.length ? (
        <div className="box">Aucune session. <Link to="/search">Lancer une recherche</Link>.</div>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Requête</th><th className="w-28">Statut</th><th className="w-24 text-right">Articles</th><th className="w-44">Date</th></tr>
            </thead>
            <tbody>
              {data.map((s) => (
                <tr key={s.id} className="transition hover:bg-slate-50">
                  <td>
                    <Link to={`/sessions/${s.id}/papers`} className="font-medium text-slate-900 hover:text-brand-700">{s.query}</Link>
                    <div className="mt-0.5 font-mono text-xs text-slate-400">{s.id}</div>
                  </td>
                  <td><Badge tone={s.status === "completed" ? "good" : "warn"}>{s.status}</Badge></td>
                  <td className="text-right tabular-nums">{s.retained}</td>
                  <td className="text-sm text-slate-500">{new Date(s.started_at).toLocaleString("fr-FR")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
