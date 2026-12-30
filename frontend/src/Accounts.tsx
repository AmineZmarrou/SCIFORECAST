import { ResetForm } from "./pages/AccountPage";
import { useState, type FormEvent } from "react";
import { api, type Credentials, type User } from "./api";
import { ErrorBox, Loading } from "./components";
import { ArrowRightIcon } from "./icons";
import { useApi } from "./useApi";

export function Brand() {
  return <span className="inline-flex items-center gap-2 font-bold tracking-tight text-lg">
    <img src="/logo-mark.png" width="40" height="40" alt="" />
    <span>Sci<span className="text-ink dark:text-ink-dark">Forecast</span> <span className="text-accent-600 dark:text-accent-400">AI</span></span>
  </span>;
}

function CredentialsForm({ mode, submit, switchMode, forgot }: {
  mode: "setup" | "login" | "register";
  switchMode?: () => void;
  forgot?: () => void;
  submit: (data: Credentials, key: string) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const handle = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    if (mode === "register" && fields.get("password") !== fields.get("confirm")) {
      setError("Les deux mots de passe ne correspondent pas.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await submit({ email: String(fields.get("email")).trim(), password: String(fields.get("password")) },
        String(fields.get("key") ?? "").trim());
      form.reset();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Veuillez réessayer.");
    } finally { setBusy(false); }
  };
  return <form onSubmit={handle} className="grid gap-5 text-sm font-medium">
    {mode === "setup" && <label className="grid gap-2">Clé d’installation
      <input className="min-w-0" required type="password" autoComplete="off" name="key" />
      <span className="muted text-xs">Utilisez la valeur de SCIFORECAST_API_TOKEN dans le fichier .env.</span>
    </label>}
    <label className="grid gap-2">Adresse e-mail
      <input className="h-11 min-w-0" required name="email" type="email" maxLength={254} placeholder="vous@exemple.fr" autoComplete="username" />
    </label>
    <label className="grid gap-2">Mot de passe
      <input className="h-11 min-w-0" required type="password" name="password" minLength={12} maxLength={256}
        autoComplete={mode === "login" ? "current-password" : "new-password"} />
      {mode !== "login" && <span className="muted text-xs">12 caractères minimum</span>}
    </label>
    {mode === "register" && <label className="grid gap-2">Confirmer le mot de passe
      <input className="h-11 min-w-0" required type="password" name="confirm" autoComplete="new-password" maxLength={256} />
    </label>}
    {error && <p className="text-rose-700 dark:text-rose-300" role="alert">{error}</p>}
    <button disabled={busy} className="h-11">{busy ? "Veuillez patienter…" : mode === "setup" ? "Créer le compte administrateur" :
      mode === "register" ? "Créer mon compte" : "Se connecter"} <ArrowRightIcon size={16} /></button>
    {mode === "login" && <button type="button" className="link justify-self-center" disabled={busy} onClick={forgot}>Mot de passe oublié ?</button>}
    {switchMode && <div className="grid gap-3 border-t border-slate-200 pt-5 text-center dark:border-[#283e36]">
      <span className="muted font-normal">{mode === "login" ? "Pas encore de compte ?" : "Déjà un compte ?"}</span>
      <button type="button" disabled={busy} className="ghost h-11" onClick={switchMode}>
        {mode === "login" ? "Créer mon compte" : "Retour à la connexion"}
      </button>
    </div>}
  </form>;
}

export function Login({ connected, notice }: { connected: (user: User) => void; notice: string }) {
  const [recover, setRecover] = useState(false);
  const [message, setMessage] = useState(notice);
  const { data, error, loading } = useApi(api.status, []);
  const [register, setRegister] = useState(false);
  const setup = data?.setup_required;
  const mode = setup ? "setup" : register ? "register" : "login";
  return <main className="mx-auto grid min-h-screen max-w-5xl place-items-center p-4 sm:p-8">
    <div className="card grid w-full overflow-hidden p-0 md:grid-cols-2">
      <div className="relative hidden overflow-hidden bg-brand-800 p-12 text-white md:block">
        <p className="mt-6 text-xs font-semibold uppercase tracking-[.2em] text-brand-200">Veille scientifique</p>
        <p className="mt-5 text-4xl font-semibold tracking-tight leading-tight">Suivez les avancées de votre domaine.</p>
        <p className="mt-5 max-w-xs leading-relaxed text-brand-100">Explorez les articles, comparez leurs conclusions et suivez l’évolution des publications.</p>
        <svg className="absolute bottom-0 left-0 w-full" viewBox="0 0 480 210" fill="none" aria-hidden="true">
          {Array.from({length: 22}, (_, i) => <path key={i} d={"M-20 " + (105+i*6) + " Q95 " + (220-i*7) +
            " 220 " + (115+i*3) + " T510 " + (15+i*8)} stroke="#72ba99" opacity={0.6-i*0.02} />)}
          <path d="M-20 125 Q95 200 220 115 T510 15" stroke="#eebb5d" strokeWidth="2"/>
          <circle cx="220" cy="115" r="5" fill="#eebb5d"/>
        </svg>
      </div>
      <section className="min-w-0 p-6 sm:p-12">
        <Brand />
        <h1 className="mt-8">{setup ? "Première installation" : recover ? "Mot de passe oublié" : register ? "Inscription client" : "Connexion"}</h1>
        <p className="muted mt-2 mb-7 text-sm">{setup ? "Créez le premier compte administrateur." :
          recover ? "Recevez un code pour choisir un nouveau mot de passe." : register ? "Créez votre compte pour consulter les études et télécharger les rapports." : "Accédez à votre espace de veille."}</p>
        {message && mode === "login" && !recover && <p role="status" className="box">{message}</p>}
        {loading ? <Loading /> : error ? <ErrorBox error={error} /> :
          setup && !data?.setup_enabled ? <p>Définissez SCIFORECAST_API_TOKEN côté serveur pour initialiser les comptes.</p> :
          recover ? <ResetForm cancel={() => setRecover(false)} done={text => { setRecover(false); setMessage(text); }} /> :
          <CredentialsForm key={mode} forgot={() => { setMessage(""); setRecover(true); }} mode={mode} switchMode={setup ? undefined : () => setRegister(!register)}
            submit={async (credentials, key) => {
              if (setup) await api.setup(credentials, key);
              if (register) await api.register(credentials);
              connected(await api.login(credentials));
            }} />}
      </section>
    </div>
  </main>;
}
