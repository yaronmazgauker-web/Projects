"""Conservative guard for ambiguous single-airport searches, per request."""
import re
from app.agent.airport_search import normalize_query


def clarification(question, arguments, result):
    if not result.get('ok'):
        return None
    data = result.get('data', {})
    rows = data.get('results', [])
    if data.get('matched_count', 0) < 2 or not rows:
        return None
    # Do not infer singular intent from a search alone.
    if re.search(r'\b(compare|versus|vs|rank|all|both|airports|candidates|which airports)\b|השוו|השווה|דירוג|שדות תעופה', question, re.I):
        return None
    query = ' '.join(normalize_query(arguments.get('query')).split())
    if not query or not re.search(r'\b' + re.escape(query) + r'\b', question, re.I):
        return None
    # Explicit codes or state qualifiers in the user's own question may resolve it.
    for row in rows:
        code = row.get('airport_code', '')
        state = row.get('state_code', '')
        if any(v and re.search(r'\b'+re.escape(v)+r'\b', question) for v in (code,state)):
            return None
    # A full airport name can also uniquely identify a candidate.
    if any(r.get('airport_name') and r['airport_name'].casefold() in question.casefold() for r in rows):
        return None
    # Full state names and other qualifiers need another resolution step.
    # Only enforce for an unqualified '<city> airport' reference.
    if not re.search(r'\b'+re.escape(query)+r'\s+airport\s*[?.!]*\s*$', question, re.I):
        return None
    options = '; '.join(f"{r.get('airport_code')} — {r.get('airport_name')}, {r.get('city')}, {r.get('state_code')}" for r in rows)
    more = data['matched_count'] - len(rows)
    if more > 0:
        options += f'; {more} additional matches'
    if re.search(r'[\u0590-\u05ff]', question):
        return f'לאיזה שדה תעופה התכוונת? {options}. נא לציין קוד שדה תעופה.'
    return f'Which airport do you mean? {options}. Please specify the airport code.'
