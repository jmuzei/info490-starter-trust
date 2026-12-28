"""The settings this app needs from settings.toml, and what kind of value each one is.

When the app starts it checks settings.toml against this list. If a setting is
missing or has the wrong kind of value (for example "30" in quotes where a number
is needed), the app shows a message naming the setting to fix instead of crashing.

Code route: if you add a setting to settings.toml that your code depends on, add it
here too. A name ending in "?" is optional.
"""
from core.settings import LIST, NUMBER, TEXT, WHOLE_NUMBER

SCHEMA = {
    "app": {
        "name": TEXT,
        "tagline": TEXT,
        "welcome?": TEXT,
        "currency?": TEXT,
        "currency_symbol?": TEXT,
        "reply_days?": WHOLE_NUMBER,
    },
    "safety": {
        "typical_amount": NUMBER,
        "large_multiple": NUMBER,
        "warn_score": NUMBER,
        "hold_score": NUMBER,
        "hold_hours": NUMBER,
        "co_approve_over": NUMBER,
        "alert_over": NUMBER,
        "message_scam_score": NUMBER,
        "night_start_hour_end": LIST,
        "purposes": LIST,
        "high_risk_purposes": LIST,
        "weights": {
            "new_payee": NUMBER,
            "unusual_amount": NUMBER,
            "high_risk_purpose": NUMBER,
            "contacted_first": NUMBER,
            "secrecy": NUMBER,
            "urgency": NUMBER,
            "late_night": NUMBER,
        },
        "message_weights": {
            "urgency": NUMBER,
            "authority": NUMBER,
            "secrecy": NUMBER,
            "payment_method": NUMBER,
            "advance_fee": NUMBER,
            "threat": NUMBER,
            "changed_details": NUMBER,
            "too_good": NUMBER,
            "credentials": NUMBER,
            "link": NUMBER,
        },
    },
    "about?": {"team?": TEXT, "for_whom?": TEXT, "real_vs_simulated?": TEXT, "limitations?": TEXT},
}
