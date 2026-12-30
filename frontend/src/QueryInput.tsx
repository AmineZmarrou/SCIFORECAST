import { useEffect, useId, useRef, useState } from "react";
import { api, type Suggestion } from "./api";
import { SearchIcon } from "./icons";

const MIN_CHARS = 3;
const DELAY_MS = 250;

/** Terme en cours de saisie : ce qui suit le dernier AND / OR / NOT, sans guillemets ni parenthèses. */
export function currentTerm(query: string, cursor: number): { start: number; end: number; term: string } {
  const before = query.slice(0, cursor);
  const op = /(?:^|\s)(?:AND|OR|NOT)\s+/g;
  let start = 0;
  for (let m = op.exec(before); m; m = op.exec(before)) start = m.index + m[0].length;
  const next = /\s(?:AND|OR|NOT)(?:\s|$)/.exec(query.slice(cursor));
  const end = next ? cursor + next.index : query.length;
  start += /^[\s("]*/.exec(query.slice(start, end))![0].length;
  const tail = /[\s)"]*$/.exec(query.slice(start, end))![0].length;
  const stop = end - tail;
  return { start, end: stop, term: query.slice(start, stop) };
}

/** Remplace le terme en cours par l'expression exacte choisie ; les guillemets déjà présents sont réutilisés. */
export function applySuggestion(query: string, cursor: number, label: string): { query: string; cursor: number } {
  const { start, end } = currentTerm(query, cursor);
  let left = query.slice(0, start).replace(/"$/, "");
  const right = query.slice(end).replace(/^\s*"/, "");
  if (left && !/[\s(]$/.test(left)) left += " ";
  const head = `${left}"${label}"`;
  return { query: head + right, cursor: head.length };
}

export default function QueryInput({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const [items, setItems] = useState<Suggestion[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  // Terme à compléter ; null tant que l'utilisateur n'a rien tapé (pas de liste au chargement de la page).
  const [term, setTerm] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const cursor = useRef(0);
  const listId = useId();

  useEffect(() => {
    const q = term?.trim() ?? "";
    setActive(-1);
    if (q.length < MIN_CHARS || q.length > 80) {
      setItems([]);
      return;
    }
    const ctrl = new AbortController();
    const timer = setTimeout(() => {
      api.suggestions(q, ctrl.signal)
        .then((r) => {
          if (ctrl.signal.aborted) return;
          setItems(r.suggestions);
          setOpen(document.activeElement === input.current);  // champ quitté entre-temps : liste fermée
        })
        .catch(() => { if (!ctrl.signal.aborted) setItems([]); });
    }, DELAY_MS);
    return () => { clearTimeout(timer); ctrl.abort(); };
  }, [term]);

  const shown = open && items.length > 0;

  function choose(s: Suggestion) {
    const next = applySuggestion(value, cursor.current, s.label);
    onChange(next.query);
    setOpen(false);
    setTerm(null);
    requestAnimationFrame(() => {
      input.current?.focus();
      input.current?.setSelectionRange(next.cursor, next.cursor);
    });
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Escape") {
      if (shown) e.preventDefault();
      setOpen(false);
      setTerm(null);  // annule aussi une recherche de suggestions en attente
      return;
    }
    if (!shown) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const step = e.key === "ArrowDown" ? 1 : -1;
      setActive((a) => (a + step + items.length + (a < 0 && step < 0 ? 1 : 0)) % items.length);
    } else if (e.key === "Enter" && active >= 0) {
      e.preventDefault();  // choisir la suggestion, sans lancer la collecte
      choose(items[active]);
    }
  }

  return (
    <div className="relative">
      <input
        id="query" ref={input} value={value} maxLength={500} autoComplete="off" spellCheck={false} className="w-full"
        role="combobox" aria-expanded={shown} aria-controls={listId} aria-autocomplete="list"
        aria-activedescendant={shown && active >= 0 ? `${listId}-${active}` : undefined}
        placeholder="Ex. : graph neural network"
        onChange={(e) => {
          cursor.current = e.target.selectionStart ?? e.target.value.length;
          onChange(e.target.value);
          setTerm(currentTerm(e.target.value, cursor.current).term);
        }}
        onSelect={(e) => { cursor.current = e.currentTarget.selectionStart ?? value.length; }}
        onKeyDown={onKeyDown}
        onBlur={() => setOpen(false)}
      />
      {shown && (
        <ul id={listId} role="listbox" aria-label="Suggestions de requête"
          className="absolute inset-x-0 top-full z-20 mt-1 max-h-72 list-none space-y-0 overflow-y-auto rounded-xl border
            border-slate-200 bg-white p-1 font-normal shadow-lg dark:border-[#2a3f37] dark:bg-[#121c19]">
          {items[0].corrected && (
            <li role="presentation" className="px-3 py-1.5 text-xs font-medium text-amber-700 dark:text-amber-400">
              Vouliez-vous dire…
            </li>
          )}
          {items.map((s, i) => (
            <li key={s.label} id={`${listId}-${i}`} role="option" aria-selected={i === active}
              // mousedown (avant blur) : le champ garde le focus pendant le clic
              onMouseDown={(e) => { e.preventDefault(); choose(s); }}
              onMouseEnter={() => setActive(i)}
              className={`flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 text-sm ${
                i === active ? "bg-brand-50 text-brand-800 dark:bg-brand-500/15 dark:text-brand-200" : ""}`}>
              <SearchIcon size={13} />
              <span className="min-w-0 flex-1 truncate">{s.label}</span>
              <span className="text-xs text-slate-500">{s.works_count.toLocaleString("fr-FR")} travaux</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
