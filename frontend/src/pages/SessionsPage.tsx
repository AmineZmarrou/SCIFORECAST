import { Link } from "react-router-dom";
import { api } from "../api";
import { Badge, ErrorBox, Loading } from "../components";
import { useApi } from "../useApi";

export default function SessionsPage() {
  const { data, error, loading } = useApi(() => api.sessions(), []);
  if (loading) return <Loading what="Chargement des sessions" />;
  if (error) return <ErrorBox error={error} />;
  return (
    <section>
      <h1>Sessions de recherche</h1>
      {!data?.length ? (
        <p>Aucune session. <Link to="/search">Lancer une recherche</Link>.</p>
      ) : (
        <table>
          <thead>
            <tr><th>Session</th><th>Requête</th><th>Statut</th><th>Articles</th><th>Date</th></tr>
          </thead>
          <tbody>
            {data.map((s) => (
              <tr key={s.id}>
                <td><Link to={`/sessions/${s.id}/papers`}><code>{s.id}</code></Link></td>
                <td>{s.query}</td>
                <td><Badge tone={s.status === "completed" ? "good" : "warn"}>{s.status}</Badge></td>
                <td>{s.retained}</td>
                <td>{new Date(s.started_at).toLocaleString("fr-FR")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
