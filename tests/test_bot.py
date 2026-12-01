import threading

from sdbot.bot import Bot
from sdbot.itsm import Store


def talk(bot, cid, *msgs):
    return [bot.handle(cid, m) for m in msgs]


def test_password_flow_asks_slot_then_article_then_ticket(bot):
    r = talk(bot, "a", "I am locked out of my account", "Windows", "no, still locked")
    assert "Which system" in r[0].text and "Did this solve" in r[1].text
    assert r[2].outcome == "ticket" and r[2].queue == "Access Management" and r[2].ticket.startswith("SD-")


def test_slot_given_in_first_message_is_not_asked_again(bot):
    r = bot.handle("a", "please reset my SAP password")
    assert "Did this solve" in r.text


def test_self_service_success_closes_without_ticket(bot):
    r = talk(bot, "a", "VPN keeps dropping every few minutes", "yes that helped")
    assert r[1].outcome == "resolved" and bot.store.all() == []


def test_unapproved_software_goes_to_security_review(bot):
    r = bot.handle("a", "please install Docker on my laptop")
    assert r.queue == "Security Review" and "security review" in r.text.lower()
    assert "needs-approval" in bot.store.get(r.ticket).labels


def test_approved_software_goes_straight_to_l1(bot):
    r = bot.handle("a", "please install Python on my laptop")
    assert r.queue == "Service Desk L1" and r.priority == "P4"


def test_access_request_needs_manager_approval_label(bot):
    r = bot.handle("a", "please give me access to the finance SharePoint")
    assert r.queue == "Access Management" and "manager-approval" in bot.store.get(r.ticket).labels


def test_damage_and_group_impact_raise_priority(bot):
    r = bot.handle("a", "urgent: the screen of my laptop is broken and I cannot work")
    assert r.queue == "Hardware" and r.priority == "P2"
    r2 = bot.handle("b", "the VPN will not connect, the whole team is blocked")
    r3 = bot.handle("b", "no, still failing")
    assert r3.priority == "P1"


def test_damage_alone_is_enough_for_high_urgency(bot):
    assert bot.handle("a", "the screen of my laptop is cracked").priority == "P2"
    assert bot.handle("b", "my laptop fan is making a loud noise").priority == "P4"


def test_ticket_status_lookup(bot):
    t = bot.handle("a", "please install Python on my laptop").ticket
    r = bot.handle("b", f"what is the status of ticket {t}")
    assert r.outcome == "status" and "New" in r.text
    assert "cannot find" in bot.handle("c", "status of ticket SD-9999").text


def test_human_request_hands_over_with_transcript(bot):
    talk(bot, "a", "my printer is offline again")
    r = bot.handle("a", "I want to talk to a person")
    assert r.outcome == "handover"
    d = bot.store.get(r.ticket).description
    assert "printer" in d and "talk to a person" in d and "handover" in bot.store.get(r.ticket).labels


def test_two_unclear_messages_hand_over(bot):
    r = talk(bot, "a", "blah blub", "xyz qq")
    assert r[0].outcome == "continue" and r[1].outcome == "handover"


def test_wrong_slot_answer_twice_hands_over(bot):
    r = talk(bot, "a", "I need software installed", "something", "whatever")
    assert r[0].outcome == "continue" and r[2].outcome == "handover"


def test_out_of_scope_is_deflected_and_never_creates_tickets(bot):
    r = talk(bot, "a", "what is the weather today", "tell me a joke")
    assert [x.outcome for x in r] == ["deflected", "deflected"] and bot.store.all() == []


def test_password_text_never_reaches_ticket_or_transcript(bot):
    talk(bot, "a", "my password is hunter2 and I am locked out", "Windows", "no")
    t = bot.store.all()[0]
    assert "hunter2" not in t.description and "hunter2" not in " ".join(bot.convs["a"].transcript)


def test_second_topic_in_same_conversation_makes_a_second_ticket(bot):
    bot.handle("a", "please install Python on my laptop")
    bot.handle("a", "please give me access to the Jira project PAY")
    assert len({t.key for t in bot.store.all()}) == 2


def test_p95_latency_and_correctness_under_concurrency(clf):
    bot = Bot(clf, Store())
    errors = []

    def user(n):
        try:
            for k in range(10):
                cid = f"u{n}-{k}"
                bot.handle(cid, "please install Docker on my laptop")
                bot.handle(cid, "VPN keeps dropping")
                bot.handle(cid, "no")
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    ths = [threading.Thread(target=user, args=(n,)) for n in range(30)]
    [t.start() for t in ths]
    [t.join() for t in ths]
    assert not errors
    ts = bot.store.all()
    assert len(ts) == 600 and len({t.key for t in ts}) == 600  # 2 tickets per conversation, none lost, none duplicated
    assert bot.p95_ms() < 100
