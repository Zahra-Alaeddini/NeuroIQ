"""Append-only hash-chained local audit events (tamper-evident, not tamper-proof)."""
from __future__ import annotations
import hashlib, json
from datetime import datetime, timezone
from pathlib import Path

def append_audit(data_dir: Path, action: str, entity_id: str, details: dict | None = None, actor: str = "local_operator") -> dict:
    path=data_dir/"audit.jsonl"; previous="0"*64
    if path.exists():
        try:
            with path.open("r",encoding="utf-8") as f:
                for line in f:
                    if line.strip(): previous=json.loads(line).get("hash",previous)
        except Exception:
            previous="AUDIT_CHAIN_READ_ERROR"
    event={"timestamp":datetime.now(timezone.utc).isoformat(),"actor":actor,"action":action,"entity_id":entity_id,"details":details or {},"previous_hash":previous}
    canonical=json.dumps(event,sort_keys=True,ensure_ascii=False,separators=(",",":"))
    event["hash"]=hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    with path.open("a",encoding="utf-8") as f: f.write(json.dumps(event,ensure_ascii=False)+"\n")
    return event

def verify_audit(data_dir: Path, limit: int = 200) -> dict:
    path=data_dir/"audit.jsonl"
    if not path.exists(): return {"events":[],"valid":True,"count":0,"notice":"No audit events recorded."}
    events=[]; previous="0"*64; valid=True; errors=[]
    with path.open("r",encoding="utf-8") as f:
        lines=f.readlines()
    for index,line in enumerate(lines):
        if not line.strip(): continue
        try: event=json.loads(line)
        except Exception:
            valid=False; errors.append({"line":index+1,"error":"invalid_json"}); continue
        supplied=event.get("hash"); body={k:v for k,v in event.items() if k!="hash"}
        canonical=json.dumps(body,sort_keys=True,ensure_ascii=False,separators=(",",":"))
        expected=hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if event.get("previous_hash")!=previous or supplied!=expected:
            valid=False; errors.append({"line":index+1,"error":"hash_or_link_mismatch"})
        previous=supplied or previous; events.append(event)
    return {"events":events[-max(1,min(limit,1000)):],"valid":valid,"count":len(events),"errors":errors,"notice":"Hash-chain verification detects modifications to logged events but does not provide authenticated identity, trusted timestamps or tamper-proof storage."}
