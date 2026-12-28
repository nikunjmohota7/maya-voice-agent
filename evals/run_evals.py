"""Scores Maya's rules and document search.  Run:  python -m evals.run_evals

Runs on your computer and uses no Sarvam credits. evals/EVALS.md explains what is and isn't covered.
"""
from agent.tools import apply_card_rules, validate_and_save_lead
from database import bank
from knowledge import search as kb

# (age, yearly income, employment, credit history, CIBIL score, eligible cards, cards they may qualify for)
ELIGIBILITY = [
    (28, 800_000, "salaried", "known", 760, {"Everyday", "Cashback", "Secure"}, set()),
    (35, 3_000_000, "self_employed", "known", 775, {"Everyday", "Cashback", "Voyager", "Elite", "Secure"}, set()),
    (22, 0, "student", "none", 0, {"Secure"}, set()),                          # no income, no score
    (28, 800_000, "salaried", "none", 0, {"Secure"}, set()),                   # good income, no credit history
    (28, 800_000, "salaried", "unknown", 0, {"Secure"}, {"Everyday", "Cashback"}),   # doesn't know the score
    (28, 800_000, "salaried", "known", 0, {"Secure"}, {"Everyday", "Cashback"}),     # 0 isn't a real score
    (28, 100_000, "salaried", "unknown", 0, {"Secure"}, set()),                # income too low, score or not
    (30, 350_000, "self_employed", "known", 800, {"Everyday", "Secure"}, set()),   # higher bar if self-employed
    (30, 300_000, "salaried", "known", 719, {"Everyday", "Secure"}, set()),        # one point short of Cashback
    (17, 900_000, "salaried", "known", 800, set(), set()),                         # under 18
]

# (name, mobile, intent, consent given, should it be saved?)
LEADS = [
    ("Asha Rao", "+91 98123 45678", "apply", True, True),
    ("Asha Rao", "98123", "apply", True, False),                    # number too short
    ("Asha Rao", "9812345678", "apply", False, False),              # no consent
    ("Asha Rao", "9812345678", "callback", True, False),            # no callback time
]

# (what the customer says, English keywords, title of the right section, its document)
# Several keywords deliberately avoid the document's own words, to test paraphrases.
SEARCHES = [
    ("What's the annual fee on Cashback?", "Cashback annual fee waiver", "Joining fee", "Lumen Cashback"),
    ("Does Voyager get me into lounges?", "Voyager lounge access", "Benefits", "Lumen Voyager"),
    ("What papers do I need?", "documents required to apply", "Documents you need", "Applying"),
    ("What if I forget to pay my bill on time?", "penalty for missing bill", "Late payment", "Schedule"),
    ("I lost my wallet, what now?", "wallet lost", "Lost or stolen", "Safety"),
    ("Will checking this hurt my score?", "impact on CIBIL score", "Effect on your credit score", "Applying"),
    ("Someone used my card without asking me", "unknown purchase someone else", "Fraud", "Safety"),
    ("I'm going to Dubai, any extra cost?", "travel abroad extra cost", "foreign currency", "Schedule"),
    ("Can my wife get one too?", "card for spouse", "Add-on", "Applying"),
    ("Can I pay for a phone in parts?", "pay monthly instalments", "EMI", "Using"),
    ("लेट पेमेंट पर कितना charge लगता है?", "late payment charge", "Late payment", "Schedule"),
    ("मेरा card खो गया है", "lost card", "Lost or stolen", "Safety"),
    ("क्या points expire होते हैं?", "reward points expiry", "How long reward points", "Rewards"),
    ("மின்னணு KYC எப்படி செய்வது?", "video KYC process", "Video KYC", "Applying"),
    ("मला कार्ड बंद करायचे आहे", "close card", "Closing your card", "Most Important"),
]


def card_names(*customer):
    result = apply_card_rules(*customer)
    return [{card["name"].removeprefix("Lumen ") for card in result[key]} for key in ("eligible", "may_qualify")]


def in_top_3(ranking, title, document):
    return any(title in kb.SECTIONS[i]["title"] and document in kb.SECTIONS[i]["document"] for i in ranking[:3])


def main():
    bank.add_lead = lambda *details: "LUM-TEST"  # don't write test people into the database

    rules = sum(card_names(*customer) == [eligible, may_qualify]
                for *customer, eligible, may_qualify in ELIGIBILITY)
    leads = sum(validate_and_save_lead(*details)["saved"] == expected for *details, expected in LEADS)

    words = meaning = hybrid = 0
    for question, keywords, title, document in SEARCHES:
        by_words, by_meaning = kb.rank_by_words(keywords), kb.rank_by_meaning(question)
        words += in_top_3(by_words, title, document)
        meaning += in_top_3(by_meaning, title, document)
        found = in_top_3(kb.combine(by_words, by_meaning), title, document)
        hybrid += found
        if not found:
            print(f"Search missed: {question}")

    print(f"\nEligibility rules        {rules} of {len(ELIGIBILITY)}")
    print(f"Lead rules               {leads} of {len(LEADS)}")
    print(f"Search, words (BM25)     {words} of {len(SEARCHES)}")
    if kb.MODEL:
        print(f"Search, embeddings       {meaning} of {len(SEARCHES)}")
        print(f"Search, hybrid           {hybrid} of {len(SEARCHES)}")
    else:
        print("Embeddings and hybrid    not scored: the embedding model did not load")


if __name__ == "__main__":
    main()
