import smtplib
from unittest.mock import Mock, patch

import pytest
from dotenv import dotenv_values

from scripts import configure_smtp as smtp


def example():
    return smtp.settings("smtp.example.org", "587", "starttls", "sender@example.org", "", "demo$test#123")


def test_gmail_defaults():
    values = smtp.settings(" SMTP.GMAIL.COM ", "587", "starttls", "demo@example.org", "", "abcd efgh ijkl mnop")
    assert values["PASSWORD"] == "abcdefghijklmnop"
    assert values["USER"] == values["FROM"] == "demo@example.org"


@pytest.mark.parametrize("security", ["starttls", "ssl"])
def test_login_encrypted_without_sending(security):
    values = example()
    values.update(SECURITY=security, PORT="465" if security == "ssl" else "587")
    with patch.object(smtplib, "SMTP") as plain, patch.object(smtplib, "SMTP_SSL") as encrypted:
        smtp.check_login(values)
        server = (encrypted if security == "ssl" else plain).return_value
        server.login.assert_called_once_with(values["USER"], values["PASSWORD"])
        server.send_message.assert_not_called()
        calls = [call[0] for call in server.method_calls]
        assert calls == (["login"] if security == "ssl" else ["starttls", "login"])


def test_refusal_never_writes_or_restarts(monkeypatch):
    login = Mock(side_effect=smtplib.SMTPAuthenticationError(535, b"bad password"))
    monkeypatch.setattr(smtp, "check_login", login)
    with patch.object(smtp, "save") as save, patch.object(smtp, "activate") as activate:
        assert "refusés" in smtp.configure(example())
        save.assert_not_called()
        activate.assert_not_called()


def test_save_preserves_other_settings_and_cleans_up(tmp_path):
    env = tmp_path / ".env"
    original = "# développement\nOTHER='abc'\nSCIFORECAST_SMTP_HOST=old\n"
    env.write_text(original, encoding="utf8")
    with patch.object(smtp, "check_compose", side_effect=ValueError), pytest.raises(ValueError):
        smtp.save(example(), env)
    assert env.read_text(encoding="utf8") == original
    with patch.object(smtp, "check_compose"):
        smtp.save(example(), env)
    assert env.read_text(encoding="utf8").startswith("# développement\nOTHER='abc'\n")
    assert dotenv_values(env, interpolate=False) == {
        "OTHER": "abc", **{smtp.PREFIX + k: v for k, v in example().items()}
    }
    assert list(tmp_path.iterdir()) == [env]
