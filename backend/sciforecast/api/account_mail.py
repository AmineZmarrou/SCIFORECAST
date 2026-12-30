"""Envoi des codes de récupération et de changement d’adresse par SMTP chiffré."""

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.headerregistry import Address

from fastapi import HTTPException

from ..config import Settings

log = logging.getLogger(__name__)


def require_mail(settings: Settings) -> None:
    if not (settings.smtp_host and settings.smtp_from and settings.api_token) or (
            bool(settings.smtp_user) != bool(settings.smtp_password)):
        raise HTTPException(503, "L’envoi d’e-mails n’est pas configuré. Contactez l’administrateur.")


def send(settings: Settings, recipient: str, subject: str, body: str) -> bool:
    try:
        message = EmailMessage()
        message["From"] = Address("SciForecast AI", addr_spec=settings.smtp_from)
        message["To"] = Address(addr_spec=recipient)
        message["Subject"] = subject
        message.set_content(body)
        tls = ssl.create_default_context()
        if settings.smtp_security == "ssl":
            server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=12, context=tls)
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=12)
        with server:
            if settings.smtp_security == "starttls":
                server.starttls(context=tls)
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            server.send_message(message)
        return True
    except (OSError, ValueError, smtplib.SMTPException):
        # Une réponse SMTP peut contenir l’adresse du destinataire.
        log.warning("Échec de l’envoi du courrier de compte. Vérifiez la configuration SMTP.")
        return False


def send_code(settings: Settings, recipient: str, purpose: str, code: str) -> bool:
    action = "réinitialiser votre mot de passe" if purpose == "reset" else "confirmer votre nouvelle adresse e-mail"
    return send(settings, recipient, "Votre code SciForecast AI",
                f"Pour {action}, saisissez ce code dans SciForecast AI.\n\n{code}\n\n"
                "Ce code est valable 15 minutes. Ne le communiquez à personne. "
                "Si vous n’avez pas demandé cette opération, ignorez ce message.")
