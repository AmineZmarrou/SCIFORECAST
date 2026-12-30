import { Fragment, useState } from "react";
import { api, type Client } from "../api";
import { Badge, ErrorBox, Loading } from "../components";
import { SearchIcon } from "../icons";
import { displayName, initials } from "./AccountPage";
import { useApi } from "../useApi";

const PAGE_SIZE = 10;
const filters = ["Tous", "Actifs", "Suspendus"] as const;

export default function ClientsPage() {
  const [refresh, setRefresh] = useState(0);
  const { data, error, loading } = useApi(api.clients, [refresh]);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<typeof filters[number]>("Tous");
  const [page, setPage] = useState(1);
  const [confirmId, setConfirmId] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [failure, setFailure] = useState("");

  const clients = data ?? [];
  const active = clients.filter(c => c.active).length;
  const counts = { Tous: clients.length, Actifs: active, Suspendus: clients.length - active };
  const term = query.trim().toLowerCase();
  const matches = clients.filter(c => [c.email, c.first_name, c.last_name].join(" ").toLowerCase().includes(term) &&
    (filter === "Tous" || c.active === (filter === "Actifs")));
  const pages = Math.max(1, Math.ceil(matches.length / PAGE_SIZE));
  const current = Math.min(page, pages);
  const visible = matches.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE);

  function clearFeedback() {
    setConfirmId("");
    setMessage("");
    setFailure("");
  }

  async function changeAccess(client: Client) {
    setBusy(true);
    clearFeedback();
    try {
      await api.setAccess(client.id, !client.active);
      setMessage(client.active ? "Accès suspendu pour " + client.email + "." : "Accès réactivé pour " + client.email + ".");
      setRefresh(v => v + 1);
    } catch {
      setFailure("Impossible de modifier l’accès de " + client.email + ". Réessayez.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="mt-8 space-y-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1>Gestion des clients</h1>
        <p className="muted mt-1 text-sm">Gérez l’accès des clients aux études et aux rapports PDF.</p>
      </div>
      <button className="ghost" disabled={loading || busy} onClick={() => { clearFeedback(); setRefresh(v => v + 1); }}>
        Actualiser
      </button>
    </div>

    <div className="card p-0">
      <div className="flex flex-wrap items-center justify-between gap-4 p-4 sm:p-5">
        <div className="flex flex-wrap gap-1" role="group" aria-label="Statut du compte">
          {filters.map(value => <button key={value} aria-pressed={filter === value}
            className={`gap-2 px-2.5 text-xs sm:px-4 sm:text-sm ${filter === value ? "" : "ghost"}`}
            onClick={() => { clearFeedback(); setFilter(value); setPage(1); }}>
            {value}
            {data && <span className="tabular-nums opacity-80">{counts[value]}</span>}
          </button>)}
        </div>
        <label className="relative w-full sm:w-80">
          <SearchIcon className="muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input className="w-full pl-10" type="search" value={query}
            aria-label="Rechercher par nom ou e-mail" placeholder="Rechercher par nom ou e-mail"
            onChange={e => { clearFeedback(); setQuery(e.target.value); setPage(1); }} />
        </label>
      </div>
      {message && <p role="status" className="mx-5 mb-4 break-all text-sm text-brand-700 dark:text-brand-300">{message}</p>}
      {failure && <p role="alert" className="mx-5 mb-4 break-all text-sm text-rose-700 dark:text-rose-300">{failure}</p>}
      {loading ? <div className="px-5"><Loading what="Chargement des comptes" /></div> : error ? <ErrorBox error={error} /> :
        !visible.length ? <p role="status" className="muted px-5 py-12 text-center text-sm">
          {!clients.length ? "Aucun client inscrit pour le moment." : "Aucun compte ne correspond à ces critères."}
        </p> :
        <table className="block sm:table sm:table-fixed" aria-label="Comptes clients">
          <thead className="hidden sm:table-header-group"><tr>
            <th className="pl-5">Client</th><th className="w-32">Statut</th><th className="w-40 pr-5 text-right">Action</th>
          </tr></thead>
          <tbody className="block sm:table-row-group">
            {visible.map(client => <Fragment key={client.id}>
            <tr className="grid grid-cols-2 items-center border-t border-slate-200 dark:border-[#21332c] sm:table-row">
              <td className="col-span-2 border-0 pl-5 align-middle">
                <div className="flex items-center gap-3">
                  <span aria-hidden="true" className="grid size-9 shrink-0 place-items-center rounded-full bg-brand-50 font-semibold text-brand-700 dark:bg-brand-500/20 dark:text-brand-300">
                    {initials(client)}
                  </span>
                  <div className="min-w-0 break-all">
                    {(client.first_name || client.last_name) && <p className="font-medium">{displayName(client)}</p>}
                    <span>{client.email}</span>
                  </div>
                </div>
              </td>
              <td className="border-0 align-middle"><Badge tone={client.active ? "good" : "warn"}>{client.active ? "Actif" : "Suspendu"}</Badge></td>
              <td className="border-0 pr-5 text-right align-middle">
                <button disabled={busy} className={client.active ? "ghost" : ""}
                  onClick={() => {
                    if (!client.active) return changeAccess(client);
                    clearFeedback();
                    setConfirmId(client.id);
                  }}>
                  {client.active ? "Suspendre" : "Réactiver"}
                </button>
              </td>
            </tr>
            {confirmId === client.id && <tr className="block sm:table-row">
              <td colSpan={3} className="block border-0 bg-amber-50 px-5 dark:bg-amber-950/30 sm:table-cell">
                <div className="flex flex-wrap items-center gap-3" role="group" aria-label="Confirmer la suspension">
                  <p className="min-w-0 flex-1 basis-64">Suspendre <strong className="break-all">{client.email}</strong> fermera toutes ses connexions.</p>
                  <button className="ghost" onClick={() => setConfirmId("")}>Annuler</button>
                  <button className="bg-rose-700 hover:bg-rose-800 dark:bg-rose-700 dark:hover:bg-rose-800"
                    onClick={() => changeAccess(client)}>Confirmer la suspension</button>
                </div>
              </td>
            </tr>}
            </Fragment>)}
          </tbody>
        </table>}
      {pages > 1 && <div className="flex items-center justify-center gap-4 p-4 text-sm">
        <button className="ghost" disabled={current === 1} onClick={() => { clearFeedback(); setPage(current - 1); }}>Précédent</button>
        {current} / {pages}
        <button className="ghost" disabled={current === pages} onClick={() => { clearFeedback(); setPage(current + 1); }}>Suivant</button>
      </div>}
    </div>
  </section>;
}
