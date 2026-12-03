"""A useful answer when the language model is down, over quota or not configured."""
import re

from claims.models import DocumentRequirement
from knowledge import policies, retriever
from speech import services as speech

from . import strings
from .tools import build_tools

CLAIM_WORDS = re.compile(
    r"claim|accident|died|death|stolen|damage|hospital|क्लेम|दावा|दुर्घटना|मृत्यु|मृत्यू|अपघात|चोरी|नुकसान", re.IGNORECASE)
STATUS_WORDS = re.compile(r"status|स्थिति|स्थिती", re.IGNORECASE)
AGENT_WORDS = re.compile(r"agent|call me|एजेंट|एजंट", re.IGNORECASE)
TYPE_WORDS = {
    "CROP": r"crop|field|hail|fasal|फसल|पीक|शेत|खेत",
    "LIVESTOCK": r"buffalo|cow|cattle|goat|animal|पशु|भैंस|गाय|म्हैस|जनावर",
    "VEHICLE": r"vehicle|car|bike|tractor|truck|गाड़ी|गाडी|ट्रैक्टर|ट्रॅक्टर|वाहन",
    "HEALTH": r"hospital|health|illness|surgery|अस्पताल|रुग्णालय|दवाखाना|बीमारी",
    "LIFE": r"death|died|life insurance|मृत्यु|मृत्यू",
    "PROPERTY": r"house|home|shop|fire|घर|दुकान|आग",
}


def answer(text, ctx):
    """Return (reply, intent) and add cards, using only keywords and the database."""
    tools = {t.name: t for intent in ("CLAIM", "AGENT") for t in build_tools(ctx, intent)}
    if AGENT_WORDS.search(text):
        tools["find_agents"].invoke({})
        return strings.say(strings.BUSY, ctx.language), "AGENT"
    if CLAIM_WORDS.search(text):
        if ctx.logged_in and STATUS_WORDS.search(text):
            tools["get_claims"].invoke({})
            return strings.say(strings.BUSY, ctx.language), "CLAIM_STATUS"
        for product_type, pattern in TYPE_WORDS.items():
            if re.search(pattern, text, re.IGNORECASE) and DocumentRequirement.objects.filter(
                    product_type=product_type).exists():
                tools["get_claim_process"].invoke({"product_type": product_type})
                break
        return strings.say(strings.BUSY, ctx.language), "CLAIM"
    # The knowledge base is in English, so translate the question in and the answer out.
    foreign = ctx.language != "en"
    query = (speech.translate(text, ctx.language, "en") if foreign else None) or text
    tools["search_policies"].invoke({"query": query})  # legal text needs explaining, so only the links are shown
    hits = retriever.search(query, limit=1, skip_types=(policies.SOURCE_TYPE,))
    if hits:
        chunk = hits[0].chunk
        ctx.sources.append({"title": chunk.title, "url": chunk.url})
        found = (speech.translate(chunk.text, "en", ctx.language) if foreign else None) or chunk.text
        return f"{strings.say(strings.BUSY, ctx.language)}\n\n{found}", "INFO"
    return strings.say(strings.BUSY, ctx.language), ""
