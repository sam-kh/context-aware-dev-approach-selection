"""Configuration-backed publication privacy policies."""

from __future__ import annotations

import re

from ..config import load_config


PUBLIC_DROP_EXACT = {
    "row_number", "respondent_id", "timestamp", "email", "Respondent ID",
    "Timestamp", "Respondent email (if collected)", "Email Address",
    "Adresse e-mail", "response_key", "response_index", "_response_index",
    "_row_id", "_respondent_id_norm", "_timestamp_norm", "_email_norm",
}
SENSITIVE_COLUMN_PATTERN = re.compile(
    r"(^|_)(email|e_mail|mail_address|timestamp|respondent_id|response_key)($|_)",
    re.IGNORECASE,
)
PUBLIC_STATUS_PUBLIC = "public_aggregate"
PUBLIC_STATUS_SANITIZED = "public_sanitized"
PUBLIC_STATUS_RESTRICTED_MICRODATA = "restricted_microdata"
PUBLIC_STATUS_RESTRICTED_SENSITIVE = "restricted_sensitive"

_PRIVACY_CONFIG = load_config("privacy")
RESTRICTED_TABLE_POLICIES = {
    str(name): dict(policy)
    for name, policy in _PRIVACY_CONFIG["restricted_tables"].items()
}
RESTRICTED_PUBLIC_TABLES = set(RESTRICTED_TABLE_POLICIES)


__all__ = [
    "PUBLIC_DROP_EXACT",
    "PUBLIC_STATUS_PUBLIC",
    "PUBLIC_STATUS_RESTRICTED_MICRODATA",
    "PUBLIC_STATUS_RESTRICTED_SENSITIVE",
    "PUBLIC_STATUS_SANITIZED",
    "RESTRICTED_PUBLIC_TABLES",
    "RESTRICTED_TABLE_POLICIES",
    "SENSITIVE_COLUMN_PATTERN",
]
