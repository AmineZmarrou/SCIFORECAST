import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { ACCESS_LABELS, AccessBadge, Badge, ErrorBox, Loading } from "../components";
import { useApi } from "../useApi";

const PAGE = 25;

export default function PapersPage({ sessionId }: { sessionId: string }) {
  const [access, setAccess] = useState("");
  const [offset, setOffset] = useState(0);
  const { data, error, loading } = useApi(
    () => api.papers(sessionId, { access, limit: PAGE, offset }),
    [sessionId, access, offset],
  );

  return (
    <section>
      <div className="toolbar">
        <label>
          Accès
          <select value={access} onChange={(e) => { setAccess(e.target.value); setOffset(0); }}>
            <option value="">Tous</option>
            {Object.entries(ACCESS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        {data && <span className="muted">{data.total} articles</span>}
      </div>
      {loading && <Loading what="Chargement des articles" />}
      {error && <ErrorBox error={error} />}
      {data && (
        <>
          <table>
            <thead>
              <tr><th>#</th><th>Titre</th><th>Année</th><th>Accès</th><th>Citations</th><th>Licence</th></tr>
            </thead>
            <tbody>
              {data.items.map((p) => (
                <tr key={p.openalex_id}>
                  <td>{p.rank}</td>
                  <td>
                    <Link to={p.openalex_id}>{p.title}</Link>
                    {p.is_retracted && <> <Badge tone="bad">rétracté</Badge></>}
                    <div className="muted small">{p.venue ?? ""} {p.doi && `· ${p.doi}`}</div>
                  </td>
                  <td>{p.publication_year}</td>
                  <td><AccessBadge status={p.access_status} /></td>
                  <td>{p.cited_by_count}</td>
                  <td className="small">{p.license ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="pager">
            <button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Précédents</button>
            <span className="muted">{offset + 1}–{Math.min(offset + PAGE, data.total)} sur {data.total}</span>
            <button disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>Suivants</button>
          </div>
        </>
      )}
    </section>
  );
}
