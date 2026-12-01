"""Declarative dialogue flows (the equivalent of 'topics' in a chatbot platform): slots, knowledge, routing."""
from __future__ import annotations

from dataclasses import dataclass, field

from .data import APPROVED, RESOURCES, SOFTWARE, SYSTEMS


@dataclass
class Flow:
    slots: list[str] = field(default_factory=list)  # required slots, asked in order
    article: str | None = None  # self-service answer shown first
    ticket_queue: str | None = None  # queue when the self-service answer did not help (or there is none)
    direct_ticket: bool = False  # create the ticket without trying self-service
    summary: str = ""


FLOWS: dict[str, Flow] = {
    "password_reset": Flow(["system"], "password_reset", "Access Management", False, "Password / account problem"),
    "vpn_issue": Flow([], "vpn_issue", "Network", False, "VPN problem"),
    "software_install": Flow(["software"], None, "Service Desk L1", True, "Software installation request"),
    "access_request": Flow(["resource"], None, "Access Management", True, "Access request"),
    "hardware_issue": Flow([], "hardware_issue", "Hardware", True, "Hardware fault"),
    "email_problem": Flow([], "email_problem", "Messaging", False, "Email / Outlook problem"),
    "printer_issue": Flow([], "printer_issue", "Service Desk L1", False, "Printer problem"),
    "meeting_room": Flow([], "meeting_room", "Service Desk L1", False, "Meeting room equipment"),
}
SLOT_CHOICES = {"software": SOFTWARE, "resource": RESOURCES, "system": SYSTEMS}
SLOT_QUESTION = {
    "software": "Which software do you need? (" + ", ".join(SOFTWARE) + ")",
    "resource": "Which resource do you need access to? (finance SharePoint, Jira project, Confluence space, Git repo, shared mailbox)",
    "system": "Which system is it about? (Windows, email, SAP, VPN)",
}
NEEDS_SECURITY_REVIEW = set(SOFTWARE) - APPROVED
