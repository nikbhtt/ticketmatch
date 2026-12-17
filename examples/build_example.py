"""Write examples/tickets.csv: a synthetic helpdesk export for a small online electronics shop.

Solved history carries resolutions; open tickets are what ticketmatch works on. Includes an
app-crash spike (error E1043 after an update), reworded duplicates, typos, quoted replies,
signatures, and a few tickets with no past answer. Deterministic (seed 11). No real people.
"""
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

rng = random.Random(11)
T0 = datetime(2026, 12, 1, 9, 0)

TOPICS = {
    "reset": {
        "subjects": ["Password reset email not received", "Didn't get reset link", "Cannot reset my password",
                     "Reset password mail never comes"],
        "bodies": ["I clicked forgot password three times but the reset email never arrived.",
                   "No password reset link in my inbox, checked twice. Please help, I can't log in.",
                   "Forgot password page says email sent but nothing comes. Tried again after an hour.",
                   "reset pasword link not recieved on my registered email"],
        "resolution": "Reset emails come from no-reply@shop.example and often land in spam or Promotions. "
                      "Please add that address to contacts and request a new link; each link is valid for 30 minutes.",
    },
    "refund": {
        "subjects": ["Refund not received after return", "Where is my refund?", "Return picked up, no refund yet",
                     "Refund still pending"],
        "bodies": ["My return was picked up last week for order #ORD{n} but the refund is not in my account.",
                   "Refund for order #ORD{n} shows processed but my bank has not credited it.",
                   "It has been 6 days since pickup and refund is still pending. Order #ORD{n}.",
                   "returned the headphones, refund not credited till now"],
        "resolution": "Refunds are issued within 24 hours of pickup and take 5-7 business days to reach cards "
                      "(2 days for UPI). If it is past that, we share the bank reference (RRN) so your bank can trace it.",
    },
    "crash": {
        "subjects": ["App crashes on launch", "App keeps crashing after update", "Error E1043 when opening app",
                     "Android app not opening - ERR 1043"],
        "bodies": ["Since today's update the app closes immediately with error E1043.",
                   "After updating to 5.2 the app crashes on the home screen, shows E1043.",
                   "App shows ERR-1043 and quits. Reinstalled once, same thing.",
                   "cant open the app after update, error code 1043 popup then crash"],
        "resolution": "Version 5.2.0 had a startup bug (E1043) on some Android devices. Please update to 5.2.1 "
                      "from the Play Store; if it still crashes, clear the app cache in Settings > Apps.",
    },
    "invoice": {
        "subjects": ["Need GST invoice", "How to download tax invoice", "GST invoice missing GSTIN",
                     "Invoice download not working"],
        "bodies": ["I need the GST invoice for order #ORD{n} for office reimbursement.",
                   "Where can I download the tax invoice? I only got the order confirmation email.",
                   "My invoice does not show our company GSTIN, can you reissue it?",
                   "invoice download button gives blank pdf for my last order"],
        "resolution": "Open Orders, choose the order and tap Download invoice. A GSTIN must be added in "
                      "Account > Business details before ordering; for past orders we can reissue once within 30 days.",
    },
    "delivery": {
        "subjects": ["Order not delivered yet", "Tracking not updating", "Delivery delayed",
                     "Package stuck in transit"],
        "bodies": ["Order #ORD{n} was supposed to arrive yesterday and tracking has not moved for 3 days.",
                   "Tracking page shows in transit since Monday, no update.",
                   "My parcel is late, expected delivery date has passed.",
                   "where is my order, delivery date passed"],
        "resolution": "Our courier partner has delays on some routes this week. We raised a priority request; "
                      "you will get an updated delivery date within 24 hours, and you can cancel for a full refund if it is late by 5+ days.",
    },
}
SIGS = ["\n\nThanks,\nCustomer", "\n\nRegards,\nA. Buyer", "\n\nSent from my phone", ""]
QUOTE = "\n\nOn Tue, 2 Dec 2026 Support <help@shop.example> wrote:\n> Thanks for contacting us. A ticket was created."

rows, n = [], 0


def ticket(topic, when, status, resolution=""):
    global n
    n += 1
    t = TOPICS[topic]
    body = rng.choice(t["bodies"]).format(n=rng.randint(1000000, 9999999))
    body = rng.choice(["Hi team,\n", "Hello,\n", ""]) + body + rng.choice(SIGS) + (QUOTE if rng.random() < 0.2 else "")
    rows.append({"id": f"T-{100 + n}", "created_at": when.strftime("%Y-%m-%d %H:%M"),
                 "subject": rng.choice(t["subjects"]), "body": body, "status": status,
                 "resolution": resolution, "customer": f"cust{rng.randint(1, 400):03d}"})


# solved history: 3 per topic in the first week
for topic in TOPICS:
    for k in range(3):
        ticket(topic, T0 + timedelta(days=rng.randint(0, 6), hours=rng.randint(0, 9)), "resolved",
               TOPICS[topic]["resolution"])
# the app update lands on 10 Dec: a burst of crash tickets in a few hours
for k in range(8):
    ticket("crash", datetime(2026, 12, 10, 10, 0) + timedelta(minutes=17 * k), "open")
# everyday open tickets
for topic in ("reset", "refund", "invoice", "delivery"):
    for k in range(2):
        ticket(topic, datetime(2026, 12, 9) + timedelta(hours=rng.randint(0, 40)), "open")
# tickets nobody has answered before
for subj, body in [("Bulk order for our office", "We want 40 laptops for our team. Do you offer a corporate price?"),
                   ("Delete my account and data", "Please delete my account and all personal data you hold."),
                   ("Warranty claim for speaker", "The speaker stopped charging after 4 months, how do I claim warranty?")]:
    n += 1
    rows.append({"id": f"T-{100 + n}", "created_at": "2026-12-10 16:00", "subject": subj, "body": body,
                 "status": "open", "resolution": "", "customer": f"cust{rng.randint(1, 400):03d}"})

rows.sort(key=lambda r: (r["created_at"], r["id"]))
out = Path(__file__).with_name("tickets.csv")
with out.open("w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
print(f"wrote {len(rows)} tickets to {out}")
