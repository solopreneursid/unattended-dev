"""Pure validation for an exact OpenRouter free-model catalog entry.

No network calls, tokens, or claims of account eligibility. This check alone
never authorizes inference. Exact zero prices and free ID are necessary but
not sufficient; a trusted egress proxy must enforce provider routing and quota.
"""
from decimal import Decimal, InvalidOperation
import re

def qualify_free_model(entry: dict, expected_id: str) -> str:
    if not isinstance(expected_id,str) or not re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+:free",expected_id):
        raise ValueError("Exact :free model ID required; router aliases prohibited")
    if not isinstance(entry,dict) or entry.get("id") != expected_id:
        raise ValueError("Model identity mismatch")
    prices = entry.get("pricing")
    if not isinstance(prices,dict) or not {"prompt","completion"} <= prices.keys():
        raise ValueError("Incomplete pricing")
    for key,value in prices.items():
        try:
            if isinstance(value,bool) or not isinstance(value,(str,int,float)):
                raise ValueError("Unsupported price")
            if Decimal(str(value)) != 0:
                raise ValueError("Nonzero or unknown pricing: "+key)
        except (InvalidOperation,ValueError) as exc:
            raise ValueError("Unqualified pricing field: "+key) from exc
    return expected_id
