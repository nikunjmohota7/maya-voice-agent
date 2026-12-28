"""The four tools Maya can use.

The model decides WHEN to use a tool and fills in the details. This code does the work.
The text under each "async def" is sent to the model: it is how it knows what the tool is for.
"""
import asyncio
import re

from loguru import logger
from pipecat.frames.frames import EndFrame, FunctionCallResultProperties, TTSSpeakFrame
from pipecat.services.llm_service import FunctionCallParams

from database import bank
from knowledge.search import search


# ---------------------------------------------------------------- 1. Eligibility

async def check_eligibility(params: FunctionCallParams, age: int, annual_income: int,
                            employment_type: str, credit_history: str, cibil_score: int = 0):
    """Check which Lumen cards a customer qualifies for. Call before recommending any card.

    Args:
        age: Age in years.
        annual_income: Income in rupees per YEAR. "Eight lakh" is 800000. Multiply a monthly salary by 12.
        employment_type: One of: salaried, self_employed, student, homemaker, retired. Never guess from a job title: a dentist or CA could be salaried or self_employed, so ask.
        credit_history: "known" if they told you their score. "unknown" if they don't know it. "none" only if they say they have never had a loan or credit card, or have no score.
        cibil_score: Their CIBIL score, 300 to 900. Leave out unless credit_history is "known".
    """
    result = apply_card_rules(int(age), int(annual_income), employment_type, credit_history, int(cibil_score or 0))
    logger.info(f"TOOL check_eligibility -> eligible {[card['name'] for card in result['eligible']]}, "
                f"may qualify {[card['name'] for card in result['may_qualify']]}")
    await params.result_callback(result)


def apply_card_rules(age, annual_income, employment_type, credit_history, cibil_score=0):
    """Compare the customer with each card's rules. Same details in, same answer out.

    A missing score is never treated as a low one:
      known    the score is compared with each card's minimum
      unknown  if age and income fit, the card goes in "may_qualify" and the bank checks the score later
      none     only cards that need no score, which today is Lumen Secure
    """
    if credit_history != "none" and not 300 <= cibil_score <= 900:
        credit_history = "unknown"  # not a real CIBIL score, so don't judge them on it

    eligible, may_qualify, not_eligible = [], [], {}
    for card in bank.all_cards():
        self_employed = employment_type == "self_employed"
        min_income = card["min_income_self_employed" if self_employed else "min_income_salaried"]
        reasons = []
        if age < card["min_age"]:
            reasons.append(f"minimum age is {card['min_age']}")
        if age > card["max_age"]:
            reasons.append(f"maximum age is {card['max_age']}")
        if min_income and annual_income < min_income:
            reasons.append(f"needs an income of at least {min_income} rupees a year")
        if card["min_cibil"] and credit_history == "none":
            reasons.append("needs a credit history")
        if card["min_cibil"] and credit_history == "known" and cibil_score < card["min_cibil"]:
            reasons.append(f"needs a CIBIL score of at least {card['min_cibil']}")

        if reasons:
            not_eligible[card["name"]] = reasons
        else:
            shown = ("name", "best_for", "annual_fee", "fee_waived_at_spend", "min_fixed_deposit")
            score_to_check = card["min_cibil"] and credit_history == "unknown"
            (may_qualify if score_to_check else eligible).append(
                {key: card[key] for key in shown if card[key] is not None})
    return {"eligible": eligible, "may_qualify": may_qualify, "not_eligible": not_eligible,
            "note": "Pre-check only. The bank makes the final decision. For a card in may_qualify, say they "
                    "may qualify once the bank checks their score, and offer to save their details. "
                    "If both lists are empty, explain why kindly and do not suggest a card."}


# ---------------------------------------------------------------- 2. Saving a lead

async def save_lead(params: FunctionCallParams, full_name: str, mobile_number: str,
                    intent: str, consent_given: bool, callback_time: str = ""):
    """Save an interested customer's details. Call only after they clearly agree to be contacted.

    Args:
        full_name: The customer's full name.
        mobile_number: Their 10-digit mobile number, as digits.
        intent: "apply" to start an application, or "callback" for a call from a person.
        consent_given: True only if they clearly said yes to being contacted.
        callback_time: When to call them. Required for a callback.
    """
    language = params.app_resources["language"].current  # from agent/language.py: the language Maya is speaking now
    result = validate_and_save_lead(full_name, mobile_number, intent, consent_given, callback_time, language)
    logger.info(f"TOOL save_lead -> {'saved' if result['saved'] else result['missing']}")
    await params.result_callback(result)


def validate_and_save_lead(full_name, mobile_number, intent, consent_given, callback_time="", language="en-IN"):
    """Refuse to save unless every required detail is there."""
    mobile = re.sub(r"\D", "", mobile_number)  # keep digits only
    if len(mobile) == 12 and mobile.startswith("91"):
        mobile = mobile[2:]

    missing = []
    if len(full_name.strip()) < 2:
        missing.append("full name")
    if not re.fullmatch(r"[6-9]\d{9}", mobile):
        missing.append("a valid 10-digit Indian mobile number")
    if consent_given is not True:
        missing.append("clear permission to be contacted")
    if intent not in ("apply", "callback"):
        missing.append("whether they want to apply or get a callback")
    if intent == "callback" and not callback_time.strip():
        missing.append("a time for the callback")
    if missing:
        return {"saved": False, "missing": missing}
    reference = bank.add_lead(full_name.strip(), mobile, intent, callback_time, language)
    return {"saved": True, "reference": reference}


# ---------------------------------------------------------------- 3. Document search (RAG)

async def search_bank_documents(params: FunctionCallParams, customer_question: str, english_keywords: str):
    """Look up fees, charges, interest, rewards, required documents and policies in the bank's PDFs.

    Args:
        customer_question: The question in the customer's own words and language.
        english_keywords: The same question as a few ENGLISH keywords, with the card name if known. Example: "Cashback annual fee waiver".
    """
    # to_thread keeps the audio flowing while the search runs.
    passages = await asyncio.to_thread(search, customer_question, english_keywords)
    logger.info(f"TOOL search_bank_documents '{english_keywords}' -> {[p['source'] for p in passages]}")
    await params.result_callback({
        "passages": passages,
        "note": "Answer only from these passages. If they don't answer it, say you're not sure and offer a callback."})


# ---------------------------------------------------------------- 4. Hanging up

async def end_call(params: FunctionCallParams, goodbye: str, customer_said_no: bool):
    """Say goodbye and hang up. Call this as soon as the conversation is over: the customer says bye, says they need nothing else, or has said no to a card. Never call it while they still have a question or you are waiting for an answer.

    Args:
        goodbye: One short closing sentence, in the customer's language. It is spoken for you, so write no other text in this reply.
        customer_said_no: True if they turned down a card or don't want calls. False if you saved their details, or they didn't refuse.
    """
    logger.info(f"TOOL end_call -> saying goodbye, then hanging up. Customer said no: {customer_said_no}")
    await params.result_callback({"ended": True}, properties=FunctionCallResultProperties(run_llm=False))
    speech = TTSSpeakFrame(goodbye)
    speech.interruptible = False  # finish the goodbye even if the customer says "bye" over it
    # EndFrame waits its turn, so the call closes only after the goodbye has played.
    await params.pipeline_worker.queue_frames([speech, EndFrame()])

    if customer_said_no:  # saved without a name, because someone who says no isn't asked for one
        bank.add_lead("", params.app_resources["mobile"] or "", "not_interested", "",
                      params.app_resources["language"].current)


ALL_TOOLS = [check_eligibility, save_lead, search_bank_documents, end_call]
