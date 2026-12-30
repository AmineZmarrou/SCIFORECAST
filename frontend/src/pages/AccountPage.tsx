import { useState, type FormEvent } from "react";
import { api, type Names, type User } from "../api";
import { KeyRoundIcon, UsersIcon } from "../icons";

type Identity = Names & { email: string };
type Done = (text: string) => void;

export function displayName(user: Identity) {
  return [user.first_name, user.last_name].filter(Boolean).join(" ") || user.email;
}

export function initials(user: Identity) {
  return ([user.first_name, user.last_name].map(s => s?.[0]).join("") || user.email[0]).toUpperCase();
}

function useForm() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = (handle: (data: FormData) => Promise<void>) => async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await handle(new FormData(event.currentTarget));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Veuillez réessayer.");
    } finally {
      setBusy(false);
    }
  };
  return { busy, submit, setError, alert: error && <p role="alert" className="text-rose-700 dark:text-rose-300">{error}</p> };
}

function NewPassword() {
  return <>
    <label className="grid gap-2">Nouveau mot de passe
      <input type="password" required autoComplete="new-password" name="replacement" minLength={12} maxLength={256} />
      <span className="muted text-xs">12 caractères minimum</span>
    </label>
    <label className="grid gap-2">Confirmer le nouveau mot de passe
      <input type="password" required autoComplete="new-password" name="confirm" minLength={12} maxLength={256} />
    </label>
  </>;
}

function replacement(data: FormData) {
  if (data.get("replacement") !== data.get("confirm")) throw new Error("Les deux mots de passe ne correspondent pas.");
  return String(data.get("replacement"));
}

function VerificationCode() {
  return <label className="grid gap-2">Code de vérification
    <input className="tracking-widest" required name="code" inputMode="numeric" autoComplete="one-time-code"
      minLength={8} maxLength={8} pattern="[0-9]{8}" placeholder="8 chiffres" />
    <span className="muted text-xs">Le code expire après 15 minutes. Vérifiez aussi vos courriers indésirables.</span>
  </label>;
}

const passwordSuccess = "Votre mot de passe a été modifié. Reconnectez-vous avec votre nouveau mot de passe.";

export function ResetForm({ account, cancel, done }: { account?: string; cancel: () => void; done: Done }) {
  const [email, setEmail] = useState(account ?? "");
  const [sent, setSent] = useState(false);
  const { submit, alert, busy, setError } = useForm();
  return <form className="grid min-w-0 gap-4 text-sm" onSubmit={submit(async data => {
    if (!sent) {
      await api.requestReset(email.trim());
      setSent(true);
    } else {
      await api.confirmReset(email.trim(), String(data.get("code")), replacement(data));
      done(passwordSuccess);
    }
  })}>
    <label className="grid gap-2">Adresse e-mail du compte
      <input type="email" name="email" required autoComplete="username" maxLength={254} value={email}
        onChange={e => setEmail(e.target.value)} readOnly={!!account || sent} />
    </label>
    {sent && <>
      <p className="muted" role="status">Si ce compte est actif, vous recevrez un code par e-mail. Patientez une minute avant de renouveler la demande.</p>
      <VerificationCode />
      <NewPassword />
    </>}
    {alert}
    <button disabled={busy}>{busy ? "Veuillez patienter…" : sent ? "Réinitialiser mon mot de passe" : "Recevoir un code"}</button>
    {sent && <button type="button" disabled={busy} className="link" onClick={() => { setSent(false); setError(""); }}>
      Demander un autre code
    </button>}
    <button type="button" disabled={busy} className="ghost" onClick={cancel}>{account ? "Annuler" : "Retour à la connexion"}</button>
  </form>;
}

function EmailForm({ cancel, done }: { cancel: () => void; done: Done }) {
  const [target, setTarget] = useState("");
  const { submit, alert, busy, setError } = useForm();
  return <form className="grid gap-4 text-sm" onSubmit={submit(async data => {
    if (!target) {
      const email = String(data.get("email")).trim();
      await api.requestEmail(email, String(data.get("password")));
      setTarget(email);
    } else {
      await api.confirmEmail(target, String(data.get("code")));
      done("Adresse vérifiée. Reconnectez-vous avec votre nouvelle adresse e-mail.");
    }
  })}>
    {target ? <>
      <p role="status" className="break-words">Un code a été envoyé à <strong>{target}</strong>. L’adresse actuelle reste valable jusqu’à la confirmation.</p>
      <VerificationCode />
    </> : <>
      <label className="grid gap-2">Nouvelle adresse e-mail
        <input type="email" required autoComplete="email" name="email" maxLength={254} defaultValue={target} />
      </label>
      <label className="grid gap-2">Mot de passe actuel
        <input type="password" required name="password" autoComplete="current-password" maxLength={256} />
      </label>
      <p className="muted">Un code sera envoyé à la nouvelle adresse. Après vérification, vous devrez vous reconnecter.</p>
    </>}
    {alert}
    <button disabled={busy}>{busy ? "Veuillez patienter…" : target ? "Confirmer mon adresse" : "Envoyer le code"}</button>
    {target && <button type="button" disabled={busy} className="link" onClick={() => { setTarget(""); setError(""); }}>
      Modifier l’adresse ou demander un autre code
    </button>}
    <button type="button" className="ghost" disabled={busy} onClick={cancel}>Annuler</button>
  </form>;
}

function PasswordForm({ email, cancel, done }: { email: string; cancel: () => void; done: Done }) {
  const { submit, alert, busy } = useForm();
  return <form className="grid gap-4 text-sm" onSubmit={submit(async data => {
    await api.changePassword(String(data.get("current")), replacement(data));
    done(passwordSuccess);
  })}>
    <input type="hidden" name="email" autoComplete="username" value={email} />
    <label className="grid gap-2">Mot de passe actuel
      <input type="password" required autoComplete="current-password" name="current" maxLength={256} />
    </label>
    <NewPassword />
    <p className="muted">Après ce changement, reconnectez-vous sur tous vos appareils.</p>
    {alert}
    <button disabled={busy}>Enregistrer et me déconnecter</button>
    <button type="button" disabled={busy} className="ghost" onClick={cancel}>Annuler</button>
  </form>;
}

export default function AccountPage({ user, done, updateUser }: {
  user: User; done: Done; updateUser: (user: User) => void;
}) {
  const [panel, setPanel] = useState<"email" | "password" | "reset" | null>(null);
  const [saved, setSaved] = useState(false);
  const { submit, alert, busy } = useForm();
  const cancel = () => setPanel(null);
  return <section className="mx-auto mt-8 max-w-5xl space-y-6">
    <div className="flex items-center gap-4">
      <span className="grid size-16 shrink-0 place-items-center rounded-full bg-brand-700 text-xl font-semibold text-white">
        {initials(user)}
      </span>
      <div className="min-w-0">
        <h1>Mon compte</h1>
        <p className="muted mt-1 break-words text-sm">{displayName(user)} · {user.role === "admin" ? "Administrateur" : "Client"}</p>
      </div>
    </div>
    <div className="grid items-start gap-5 md:grid-cols-2">
      <section className="card min-w-0">
        <h2 className="mt-0 flex items-center gap-2"><UsersIcon size={20} /> Informations personnelles</h2>
        <form className="mt-5 grid gap-4 text-sm" onChange={() => setSaved(false)} onSubmit={submit(async data => {
          setSaved(false);
          const updated = await api.saveProfile({
            first_name: String(data.get("first_name")).trim(), last_name: String(data.get("last_name")).trim(),
          });
          updateUser(updated);
          setSaved(true);
        })}>
          <label className="grid gap-2">Prénom
            <input autoComplete="given-name" name="first_name" maxLength={80} defaultValue={user.first_name} />
          </label>
          <label className="grid gap-2">Nom
            <input autoComplete="family-name" name="last_name" maxLength={80} defaultValue={user.last_name} />
          </label>
          {alert}
          {saved && <p role="status" className="text-brand-700 dark:text-brand-300">Profil enregistré.</p>}
          <button disabled={busy}>{busy ? "Enregistrement…" : "Enregistrer mon profil"}</button>
        </form>
      </section>
      <section className="card min-w-0 space-y-5">
        <h2 className="mt-0 flex items-center gap-2"><KeyRoundIcon size={20} /> Connexion et sécurité</h2>
        <div className="space-y-3 text-sm">
          <h3>Adresse e-mail</h3>
          <p className="muted break-all">{user.email}</p>
          {panel === "email" ? <EmailForm cancel={cancel} done={done} /> :
            <button className="ghost" onClick={() => setPanel("email")}>Changer mon adresse e-mail</button>}
        </div>
        <div className="space-y-3 border-t border-slate-200 pt-5 text-sm dark:border-[#283e36]">
          <h3>{panel === "reset" ? "Réinitialiser mon mot de passe" : "Mot de passe"}</h3>
          {panel === "reset" ? <ResetForm account={user.email} cancel={cancel} done={done} /> : <>
            {panel === "password" ? <PasswordForm email={user.email} cancel={cancel} done={done} /> :
              <button className="ghost" onClick={() => setPanel("password")}>Modifier mon mot de passe</button>}
            <button className="link block" onClick={() => setPanel("reset")}>Mot de passe oublié ? Réinitialiser par e-mail</button>
          </>}
        </div>
      </section>
    </div>
  </section>;
}
