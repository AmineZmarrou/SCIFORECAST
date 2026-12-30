"""Assistant local pour configurer l'envoi des codes de compte SciForecast."""

import json
import os
import shutil
import smtplib
import ssl
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from email.errors import MessageError
from email.headerregistry import Address
from pathlib import Path

from dotenv import dotenv_values, set_key

ROOT = Path(__file__).resolve().parents[2]
ENV = ROOT / ".env"
PREFIX = "SCIFORECAST_SMTP_"


def settings(host, port, security, sender, user, password):
    host, sender = host.strip().lower(), sender.strip()
    if not host or any(c.isspace() or c in "/@:" for c in host):
        raise ValueError("Indiquez le nom du serveur SMTP de votre fournisseur.")
    if not port.isdecimal() or not 1 <= int(port) <= 65535 or security not in ("starttls", "ssl"):
        raise ValueError("Vérifiez le port et le chiffrement SMTP.")
    try:
        address = Address(addr_spec=sender)
        if not address.domain or not address.username:
            raise ValueError()
    except (ValueError, IndexError, MessageError):
        raise ValueError("Vérifiez l’adresse e-mail de l’expéditeur.") from None
    if host == "smtp.gmail.com":
        password = password.replace(" ", "")
    if not password or any(c in user + password for c in "\r\n\0"):
        raise ValueError("Saisissez le mot de passe d’application ou la clé SMTP.")
    return {"HOST": host, "PORT": str(int(port)), "SECURITY": security, "FROM": sender,
            "USER": user.strip() or sender, "PASSWORD": password}


def check_login(values):
    tls = ssl.create_default_context()
    host, port = values["HOST"], int(values["PORT"])
    if values["SECURITY"] == "ssl":
        server = smtplib.SMTP_SSL(host, port, timeout=12, context=tls)
    else:
        server = smtplib.SMTP(host, port, timeout=12)
    with server:
        if values["SECURITY"] == "starttls":
            server.starttls(context=tls)
        server.login(values["USER"], values["PASSWORD"])


def check_compose(path, values):
    result = subprocess.run(
        ["docker", "compose", "--env-file", str(path), "config", "--format", "json", "api", "api2"],
        cwd=ROOT, check=True, timeout=30, capture_output=True,
    )
    services = json.loads(result.stdout)["services"]
    for name in ("api", "api2"):
        actual = services[name]["environment"]
        # Compose peut doubler les dollars pour permettre de relire son export.
        if any(actual.get(PREFIX + key) not in (value, value.replace("$", "$$"))
               for key, value in values.items()):
            raise ValueError("Docker ne lit pas les paramètres saisis.")


def save(values, env=ENV):
    # Travailler sur une copie privée et remplacer .env uniquement après validation.
    original = env.read_bytes()
    with tempfile.TemporaryDirectory(dir=env.parent, prefix=".env.smtp-") as folder:
        path = Path(folder) / ".env"
        path.write_bytes(original)
        for key, value in values.items():
            set_key(str(path), PREFIX + key, value, quote_mode="always")
        parsed = dotenv_values(path, interpolate=False)
        if any(parsed.get(PREFIX + k) != v for k, v in values.items()):
            raise ValueError("Paramètres incompatibles avec le fichier .env.")
        check_compose(path, values)
        if env.read_bytes() != original:
            raise ValueError("Le fichier .env vient de changer. Relancez la configuration.")
        shutil.copymode(env, path)
        os.replace(path, env)


def activate():
    subprocess.run(["docker", "compose", "up", "-d", "--no-deps", "--no-build", "--force-recreate",
                    "--wait", "--wait-timeout", "120", "api", "api2"],
                   cwd=ROOT, check=True, timeout=170, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def configure(values):
    try:
        check_login(values)
    except smtplib.SMTPAuthenticationError:
        return "Identifiants refusés. Vérifiez le compte et son mot de passe d’application."
    except (OSError, ValueError):
        return "Connexion impossible. Vérifiez le serveur, le port et le chiffrement SMTP."
    try:
        save(values)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return "Vérifiez le fichier .env et les paramètres Docker Compose. Aucun changement enregistré."
    try:
        activate()
    except (OSError, subprocess.SubprocessError):
        return "Paramètres enregistrés. Vérifiez Docker Desktop, puis relancez les API avec la commande du README."
    return None


def main():
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    root.title("SciForecast AI — Envoi des e-mails")
    root.resizable(False, False)
    frame = ttk.Frame(root, padding=22)
    frame.grid()
    config = dotenv_values(ENV, interpolate=False)
    ttk.Label(frame, text="Envoi des codes de vérification", font=("Segoe UI", 14, "bold")).grid(
        row=0, columnspan=2, sticky="w", pady=(0, 10))
    ttk.Label(frame, wraplength=450, text="Utilisez le serveur de votre fournisseur. Pour Gmail, indiquez votre "
              "adresse et un mot de passe d’application Google. Le test de connexion n’envoie aucun message.").grid(
        row=1, columnspan=2, sticky="w", pady=(0, 12))
    fields = []
    options = [("HOST", "Serveur SMTP", "smtp.gmail.com"), ("PORT", "Port", "587"),
               ("SECURITY", "Chiffrement", "starttls"), ("FROM", "Adresse d’expédition", ""),
               ("USER", "Identifiant si différent", ""), ("PASSWORD", "Secret SMTP", "")]
    for i, (key, label, default) in enumerate(options, 2):
        ttk.Label(frame, text=label).grid(row=i, column=0, sticky="w", padx=(0, 16))
        value = tk.StringVar(value="" if key == "PASSWORD" else config.get(PREFIX + key) or default)
        fields.append(value)
        if key == "SECURITY":
            widget = ttk.Combobox(frame, textvariable=value, values=["starttls", "ssl"], state="readonly")
        else:
            widget = ttk.Entry(frame, width=38, textvariable=value, show="*" if key == "PASSWORD" else "")
        widget.grid(row=i, column=1, pady=5, sticky="ew")
    status = tk.StringVar(value="Après validation, les paramètres seront enregistrés dans .env et les deux API "
                                "Docker redémarreront. Attendez la fin de vos traitements avant de continuer.")
    ttk.Label(frame, textvariable=status, wraplength=450).grid(row=8, columnspan=2, sticky="w", pady=14)

    def complete(future):
        if not future.done():
            root.after(150, complete, future)
            return
        error = future.result()
        if not error:
            messagebox.showinfo("SciForecast AI", "Connexion SMTP validée et API redémarrées. "
                                "Vous pouvez demander un code dans Mon compte.")
            root.destroy()
            return
        status.set(error)
        root.protocol("WM_DELETE_WINDOW", root.destroy)
        for widget in frame.winfo_children():
            widget.state(["!disabled"])

    def apply():
        try:
            values = settings(*(field.get() for field in fields))
        except ValueError as error:
            status.set(str(error))
            return
        for widget in frame.winfo_children():
            if not isinstance(widget, ttk.Label):
                widget.state(["disabled"])
        root.protocol("WM_DELETE_WINDOW", lambda: None)
        status.set("Vérification de la connexion SMTP, puis redémarrage des deux API. "
                   "Cette opération peut prendre quelques minutes.")
        complete(worker.submit(configure, values))

    button = ttk.Button(frame, text="Tester et activer dans Docker", command=apply)
    button.grid(row=9, column=1, sticky="e")
    ttk.Button(frame, text="Annuler", command=root.destroy).grid(row=9, column=0, sticky="w")
    with ThreadPoolExecutor(max_workers=1) as worker:
        root.mainloop()


if __name__ == "__main__":
    main()
