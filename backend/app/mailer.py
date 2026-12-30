"""SMTP delivery kept outside agent prompts and request logs."""
import ssl
import smtplib
from email.message import EmailMessage


def send_mail(*, host: str, port: int, tls_mode: str, username: str | None,
              password: str | None, sender: str, recipient: str, subject: str,
              body: str) -> None:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)
    context = ssl.create_default_context()
    if tls_mode == "ssl":
        with smtplib.SMTP_SSL(host, port, timeout=12, context=context) as server:
            if username and password:
                server.login(username, password)
            server.send_message(message)
    elif tls_mode == "starttls":
        with smtplib.SMTP(host, port, timeout=12) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            if username and password:
                server.login(username, password)
            server.send_message(message)
    else:
        raise ValueError("SMTP encryption required")
