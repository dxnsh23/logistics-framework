"""
Demonstrates Step 7 (Evidence Preservation) end-to-end:
  1. Collect a shipment's evidence and hash every record into the audit trail.
  2. Confirm the chain verifies as intact.
  3. Simulate someone editing a record AFTER collection (e.g. changing a
     sensor reading to hide a shock event).
  4. Show that re-hashing the (now-edited) record no longer matches the
     hash stored at collection time -- the tamper is caught.
"""

from framework.scenarios import scenario_1_credible_impact
from framework.preservation import AuditTrail

shipment = scenario_1_credible_impact()
trail = AuditTrail()

original_payloads = {}
for item in shipment.evidence:
    payload = {"etype": item.etype.value, "timestamp": str(item.timestamp),
               "source": item.source, "payload": item.payload}
    trail.record(item.item_id, payload)
    original_payloads[item.item_id] = payload

print("Chain intact after honest collection:", trail.verify_chain())

target_id = "e2"  # the shock-sensor anomaly reading
print(f"\nRecord {target_id} verifies against its stored hash (untampered):",
      trail.verify_record(target_id, original_payloads[target_id]))

# Someone now quietly edits the stored shock magnitude after the fact.
tampered_payload = dict(original_payloads[target_id])
tampered_payload["payload"] = dict(tampered_payload["payload"])
tampered_payload["payload"]["magnitude"] = 0.1  # was 0.9 -- tampering to hide the impact

print(f"Record {target_id} verifies after tampering with its magnitude:  ",
      trail.verify_record(target_id, tampered_payload))
print("\n(False = tampering detected. The audit trail chain itself is still intact:",
      trail.verify_chain(), "-- only the record content changed, which Step 2's")
print(" credibility assessment never sees, which is exactly why hashing and")
print(" credibility scoring are kept as two separate checks.)")
