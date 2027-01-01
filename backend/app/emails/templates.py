"""Plain text plus simple HTML for each transactional email.

Subjects are fixed: no names, addresses or other user content. Parameters are escaped for
HTML; a missing parameter renders as an empty string.
"""

import html
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Rendered:
    subject: str
    text: str
    html: str


@dataclass(frozen=True)
class Template:
    subject: str
    #: Paragraphs; "{name}" style placeholders. The link, if any, becomes a button.
    paragraphs: tuple[str, ...]
    button: str | None = None
    #: A parameter holding one item per line, shown as a list after the paragraphs.
    list_param: str | None = None
    #: Reminders and reports end with links to the settings and to unsubscribe.
    broadcast: bool = False
    #: When the subject is a parameter and it is missing.
    fallback_subject: str = "A note from Wayfarer"


TEMPLATES: dict[str, Template] = {
    # Reminders: the subject is built by code from counts ("2 habits due today"), never from
    # what the user typed. Titles only appear in the list, inside the body.
    "reminder": Template(
        "{heading}",
        ("{intro}",),
        "Open Wayfarer",
        list_param="lines",
        broadcast=True,
        fallback_subject="A reminder from Wayfarer",
    ),
    "weekly_review": Template(
        "Your week in Wayfarer",
        ("Here is what stood out this week, with the numbers behind each finding.",),
        "See all insights",
        list_param="lines",
        broadcast=True,
    ),
    "signup": Template(
        "Finish creating your Wayfarer account",
        (
            "Hi {name},",
            "Open this link within 24 hours to choose a password and start using Wayfarer.",
            "If you didn't ask for an account, ignore this email and nothing will happen.",
        ),
        "Finish creating your account",
    ),
    "signup_existing": Template(
        "You already have a Wayfarer account",
        (
            "Hi {name},",
            "Someone tried to create a Wayfarer account with this email address, but you "
            "already have one. Sign in as usual, or reset your password if you've forgotten it.",
            "If this wasn't you, ignore this email. Your account hasn't changed.",
        ),
        "Reset your password",
    ),
    "verify": Template(
        "Confirm your email for Wayfarer",
        (
            "Hi {name},",
            "Open this link within 24 hours to confirm that this is your email address.",
        ),
        "Confirm your email",
    ),
    "reset": Template(
        "Reset your Wayfarer password",
        (
            "Hi {name},",
            "Open this link within 1 hour to choose a new password. Choosing one signs you out "
            "everywhere else.",
            "If you didn't ask for this, ignore this email. Your password hasn't changed.",
        ),
        "Choose a new password",
    ),
    "email_change": Template(
        "Confirm your new email for Wayfarer",
        (
            "Hi {name},",
            "Open this link within 24 hours to use this address for your Wayfarer account.",
            "If you didn't ask for this, ignore this email.",
        ),
        "Confirm your new email",
    ),
    "email_change_notice": Template(
        "Your Wayfarer email is being changed",
        (
            "Hi {name},",
            "Someone asked to change the email of your Wayfarer account to {new_email}. "
            "Nothing changes until the new address is confirmed.",
            "If this wasn't you, change your password now.",
        ),
    ),
    "email_change_taken": Template(
        "Someone tried to use this email on Wayfarer",
        (
            "Hi {name},",
            "Someone asked to move another Wayfarer account to this email address. It already "
            "belongs to your account, so nothing changed.",
            "If this wasn't you, you don't need to do anything.",
        ),
    ),
    "export_ready": Template(
        "Your Wayfarer data is ready",
        (
            "Hi {name},",
            "Your data is ready to download. Sign in and download it within 24 hours; after "
            "that the file is deleted and you can ask for a new one.",
            "If you didn't ask for this, change your password.",
        ),
        "Download your data",
    ),
    "import_done": Template(
        "Your Wayfarer import is done",
        (
            "Hi {name},",
            "We imported {count} items into your Wayfarer account.",
        ),
        None,
    ),
    "import_failed": Template(
        "Your Wayfarer import didn't work",
        (
            "Hi {name},",
            "We couldn't import your file. {reason}",
            "Nothing was added to your account.",
        ),
        None,
    ),
    "deletion_confirm": Template(
        "Confirm deleting your Wayfarer account",
        (
            "Hi {name},",
            "Open this link within 1 hour to confirm that you want to delete your Wayfarer "
            "account. You'll still have 7 days to change your mind.",
            "If you didn't ask for this, ignore this email. Nothing will be deleted.",
        ),
        "Delete my account",
    ),
    "deletion_scheduled": Template(
        "Your Wayfarer account will be deleted",
        (
            "Hi {name},",
            "Your Wayfarer account and everything in it will be deleted on {date}. You have "
            "been signed out everywhere.",
            "Changed your mind? Open this link before then, or sign in and cancel in Settings.",
        ),
        "Keep my account",
    ),
    "payment_failed": Template(
        "Your Wayfarer payment didn't go through",
        (
            "Hi {name},",
            "We couldn't take the payment for your Wayfarer Plus plan. Stripe will try again "
            "over the next few days.",
            "To keep Plus, check or update your card. Nothing is deleted if the plan ends: you "
            "keep all your data on the Free plan.",
        ),
        "Update payment details",
    ),
    "deletion_cancelled": Template(
        "Your Wayfarer account will not be deleted",
        (
            "Hi {name},",
            "You cancelled the deletion of your Wayfarer account. Everything stays as it was.",
            "If this wasn't you, change your password.",
        ),
        None,
    ),
    "inactivity_warning": Template(
        "Your Wayfarer account is inactive",
        (
            "Hi {name},",
            "You haven't used Wayfarer for a long time. Inactive accounts are deleted, and "
            "yours will be in {days_left} days unless you sign in.",
            "Signing in once keeps your account. To keep a copy of your data instead, sign in "
            "and download it from Settings.",
        ),
        "Sign in",
    ),
    "account_deleted": Template(
        "Your Wayfarer account has been deleted",
        (
            "Hi {name},",
            "Your Wayfarer account and everything in it have been deleted. Backups are "
            "overwritten within 6 months.",
            "Thank you for using Wayfarer.",
        ),
        None,
    ),
}


class _Params(dict[str, str]):
    def __missing__(self, key: str) -> str:
        return ""


def render(template: str, params: Mapping[str, str]) -> Rendered:
    spec = TEMPLATES[template]
    plain = _Params({k: str(v) for k, v in params.items()})
    escaped = _Params({k: html.escape(v) for k, v in plain.items()})
    link = plain["link"]

    text_parts = [p.format_map(plain) for p in spec.paragraphs]
    html_parts = [f"<p>{p.format_map(escaped)}</p>" for p in spec.paragraphs]
    if spec.list_param:
        items = [line for line in plain[spec.list_param].split("\n") if line.strip()]
        if items:
            text_parts.append("\n".join(f"- {item}" for item in items))
            html_parts.append(
                "<ul>" + "".join(f"<li>{html.escape(item)}</li>" for item in items) + "</ul>"
            )
    if spec.button and link:
        text_parts.insert(2 if len(text_parts) > 2 else len(text_parts), f"{spec.button}: {link}")
        html_parts.insert(
            2 if len(html_parts) > 2 else len(html_parts),
            f'<p><a href="{html.escape(link)}" style="display:inline-block;padding:10px 16px;'
            f'background:#166534;color:#ffffff;border-radius:8px;text-decoration:none">'
            f"{html.escape(spec.button)}</a></p>"
            f'<p style="color:#6b7280;font-size:13px">Or paste this link into your browser: '
            f"{html.escape(link)}</p>",
        )
    if spec.broadcast:
        settings_link, unsubscribe = plain["settings_link"], plain["unsubscribe_link"]
        text_parts.append(
            f"Change what Wayfarer sends you: {settings_link}\nUnsubscribe from these emails: "
            f"{unsubscribe}"
        )
        html_parts.append(
            '<p style="color:#6b7280;font-size:13px">'
            f'<a href="{html.escape(settings_link)}">Change what Wayfarer sends you</a> · '
            f'<a href="{html.escape(unsubscribe)}">Unsubscribe from these emails</a></p>'
        )
    text = "\n\n".join([*text_parts, "Wayfarer"]) + "\n"
    body = "".join(html_parts)
    page = (
        '<!doctype html><html><body style="font-family:system-ui,sans-serif;line-height:1.5;'
        f'color:#111827;max-width:560px;margin:0 auto;padding:24px">{body}'
        '<p style="color:#6b7280">Wayfarer</p></body></html>'
    )
    subject = spec.subject.format_map(plain).strip() or spec.fallback_subject
    return Rendered(subject, text, page)
