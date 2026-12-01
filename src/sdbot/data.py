"""Synthetic utterances and knowledge articles. Invented; the generator is seeded.

Each intent has several phrasing templates. For honest evaluation the LAST TWO templates of every intent are held out
of training ("unseen phrasing"), on top of a random split.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

SOFTWARE = ["Python", "Docker", "Visual Studio Code", "Power BI", "Zoom", "Postman", "Git", "Excel add-in"]
APPROVED = {"Python", "Visual Studio Code", "Power BI", "Zoom", "Git", "Excel add-in"}  # Docker/Postman need a security review
RESOURCES = ["the finance SharePoint", "the Jira project PAY", "the Confluence space ENG", "the data-platform Git repo", "the shared mailbox support"]
SYSTEMS = ["Windows", "email", "SAP", "VPN"]

TEMPLATES: dict[str, list[str]] = {
    "password_reset": ["I forgot my password", "my password expired and I cannot log in", "please reset my {system} password",
                       "I am locked out of my account", "login fails after the password change", "how do I get a new password for {system}",
                       "the {system} says my credentials are wrong", "unable to sign in, account locked"],
    "vpn_issue": ["the VPN will not connect", "I cannot connect to VPN from home", "VPN keeps dropping every few minutes",
                  "vpn client shows an error on startup", "no access to the intranet, vpn is down for me", "my remote connection to the office fails",
                  "VPN is extremely slow today", "cannot establish a tunnel to the company network"],
    "software_install": ["I need {software} installed", "please install {software} on my laptop", "can you add {software} to my computer",
                         "request for {software} installation", "I would like to get {software}", "is it possible to have {software} on my machine",
                         "need {software} for a new project", "install {software} for me please"],
    "access_request": ["I need access to {resource}", "please give me access to {resource}", "can I get permissions for {resource}",
                       "request access to {resource}", "I cannot open {resource}, no permission", "add me to {resource}",
                       "my new teammate needs rights to {resource}", "grant read access to {resource}"],
    "hardware_issue": ["my laptop is overheating", "the screen of my laptop is broken", "keyboard is not working",
                       "battery drains very quickly", "my laptop will not turn on", "the docking station does not detect my monitors",
                       "mouse is dead and the touchpad too", "laptop fan is making a loud noise"],
    "email_problem": ["Outlook is not syncing", "I cannot send emails", "my mailbox is full", "emails are stuck in the outbox",
                      "calendar invites do not show up", "Outlook keeps asking for a password", "the shared mailbox is not visible in Outlook", "email attachments will not open"],
    "printer_issue": ["the printer on floor {n} is not working", "I cannot print anything", "printer says paper jam but there is none",
                      "print jobs are stuck in the queue", "how do I connect to the printer on floor {n}", "the printer on floor {n} prints blank pages",
                      "scan to email does not work on floor {n}", "printer is offline again"],
    "meeting_room": ["how do I book a meeting room", "the screen in the meeting room does not work", "can't share my screen in the conference room",
                     "how to reserve the large room on floor {n}", "the Teams room device is not responding", "which rooms have a projector",
                     "the camera in the meeting room is black", "room booking in Outlook fails"],
    "ticket_status": ["what is the status of ticket SD-{t}", "any update on SD-{t}", "check ticket SD-{t} please",
                      "I opened SD-{t} yesterday, what is happening", "where are we with SD-{t}", "status SD-{t}",
                      "has anybody looked at SD-{t} yet", "progress on my request SD-{t}"],
    "human_request": ["I want to talk to a person", "connect me with an agent", "let me speak to a human",
                      "I need a real person to help me", "transfer me to the service desk team", "can a colleague call me",
                      "stop the bot, I want an agent", "please escalate to a human operator"],
    "out_of_scope": ["what is the weather today", "tell me a joke", "who won the football match", "what is on the canteen menu",
                     "recommend a good book", "how many days of leave do I have", "what is the capital of France", "can you book me a holiday"],
}
INTENTS = list(TEMPLATES)
HELD_OUT = 2  # last templates per intent used only for the "unseen phrasing" test

PREFIX = ["", "", "", "hi, ", "hello, ", "hey ", "good morning, ", "urgent: ", "please help: ", "quick question: "]
URGENT_CUES = ["I cannot work", "it blocks my whole team", "production is affected", "everyone in my department has the same problem"]


@dataclass
class Utt:
    text: str
    intent: str
    template: int
    slots: dict[str, str]


def typo(s: str, rng: random.Random) -> str:
    w = s.split(" ")
    c = [i for i, x in enumerate(w) if len(x) > 5 and x.isalpha()]
    if not c:
        return s
    i = rng.choice(c)
    j = rng.randrange(1, len(w[i]) - 2)
    w[i] = w[i][:j] + w[i][j + 1] + w[i][j] + w[i][j + 2 :]
    return " ".join(w)


def fill(t: str, rng: random.Random) -> tuple[str, dict[str, str]]:
    slots: dict[str, str] = {}
    if "{software}" in t:
        slots["software"] = rng.choice(SOFTWARE)
    if "{resource}" in t:
        slots["resource"] = rng.choice(RESOURCES)
    if "{system}" in t:
        slots["system"] = rng.choice(SYSTEMS)
    if "{n}" in t:
        slots["floor"] = str(rng.randint(1, 9))
    if "{t}" in t:
        slots["ticket"] = f"SD-{rng.randint(100, 999)}"
    return t.format(software=slots.get("software"), resource=slots.get("resource"), system=slots.get("system"),
                    n=slots.get("floor"), t=slots.get("ticket", "")[3:]), slots


def generate(n_per_template: int = 12, seed: int = 7, noise: float = 0.25) -> list[Utt]:
    rng = random.Random(seed)
    out: list[Utt] = []
    for intent, temps in TEMPLATES.items():
        for ti, t in enumerate(temps):
            for _ in range(n_per_template):
                text, slots = fill(t, rng)
                text = rng.choice(PREFIX) + text
                if rng.random() < noise:
                    text = typo(text, rng)
                if rng.random() < 0.5:
                    text = text.lower()
                out.append(Utt(text, intent, ti, slots))
    rng.shuffle(out)
    return out


def split(utts: list[Utt], seed: int = 1) -> dict[str, list[Utt]]:
    """train: seen templates (80%); test_seen: seen templates (20%, new fillers); test_unseen: held-out templates."""
    rng = random.Random(seed)
    k = {i: len(TEMPLATES[i]) for i in INTENTS}
    seen = [u for u in utts if u.template < k[u.intent] - HELD_OUT]
    unseen = [u for u in utts if u.template >= k[u.intent] - HELD_OUT]
    rng.shuffle(seen)
    cut = int(len(seen) * 0.8)
    return {"train": seen[:cut], "test_seen": seen[cut:], "test_unseen": unseen}


ARTICLES: dict[str, str] = {
    "password_reset": "Self-service reset: open the password portal, choose 'Forgot password', confirm with the code sent to your phone. The new password must have 12+ characters. Accounts unlock automatically after 15 minutes.",
    "vpn_issue": "Try this: 1) disconnect and reconnect, 2) check that your home internet works, 3) restart the VPN client, 4) install the latest client from the software portal. If the client shows an error code, note it for the ticket.",
    "email_problem": "Restart Outlook, check that you are online (bottom bar), and empty 'Deleted items' if the mailbox is full. For sync problems remove and re-add the account under File > Account Settings.",
    "printer_issue": "Check that the printer shows 'Ready', cancel stuck jobs in the print queue and print a test page. Floor printers are named PR-<floor>; reinstall the driver from the software portal if needed.",
    "meeting_room": "Rooms are booked in Outlook: new meeting > Room Finder. Large rooms (floors 3 and 5) have a projector. If the room device does not respond, power-cycle it with the remote on the table.",
    "hardware_issue": "Hardware faults need a technician. Please note the asset tag (sticker under the laptop). Do not open the device.",
}
