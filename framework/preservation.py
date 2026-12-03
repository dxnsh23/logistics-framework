"""
Step 7 — Evidence Preservation.

Every record is hashed with SHA-256 at collection time. Hashes are stored in
an append-only, hash-chained audit trail (each entry also hashes the previous
entry's hash, so the trail itself cannot be silently truncated or reordered
without detection). Hashing a record again later and comparing it to the
stored hash detects whether the record was changed; it does not prove the
original record was truthful — that is a separate question from Step 2.
"""

import hashlib
import json
from dataclasses import dataclass, asdict
from datetime import datetime


def _hash_payload(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class AuditEntry:
    index: int
    record_id: str
    record_hash: str
    prev_entry_hash: str
    entry_hash: str
    timestamp: str


class AuditTrail:
    """In-memory append-only audit trail (swap for a real log/DB in production)."""

    def __init__(self):
        self._entries: list[AuditEntry] = []

    def record(self, record_id: str, payload: dict) -> AuditEntry:
        record_hash = _hash_payload(payload)
        prev_hash = self._entries[-1].entry_hash if self._entries else "GENESIS"
        index = len(self._entries)
        entry_hash = hashlib.sha256(f"{index}|{record_id}|{record_hash}|{prev_hash}".encode()).hexdigest()
        entry = AuditEntry(
            index=index, record_id=record_id, record_hash=record_hash,
            prev_entry_hash=prev_hash, entry_hash=entry_hash,
            timestamp=datetime.utcnow().isoformat(),
        )
        self._entries.append(entry)
        return entry

    def verify_chain(self) -> bool:
        """Confirms the audit trail itself has not been tampered with."""
        prev_hash = "GENESIS"
        for e in self._entries:
            expected = hashlib.sha256(f"{e.index}|{e.record_id}|{e.record_hash}|{prev_hash}".encode()).hexdigest()
            if expected != e.entry_hash or e.prev_entry_hash != prev_hash:
                return False
            prev_hash = e.entry_hash
        return True

    def verify_record(self, record_id: str, current_payload: dict) -> bool:
        """Re-hashes a record now and compares to what was stored at collection time."""
        matches = [e for e in self._entries if e.record_id == record_id]
        if not matches:
            raise KeyError(f"No audit entry found for record {record_id}")
        return _hash_payload(current_payload) == matches[-1].record_hash

    def export(self) -> list[dict]:
        return [asdict(e) for e in self._entries]
