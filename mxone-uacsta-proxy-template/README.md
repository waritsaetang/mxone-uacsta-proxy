# MX-ONE uaCSTA Proxy

Python-based CSTA client/proxy for Mitel MX-ONE trunk monitoring and Mitel 6900 phone status integration.

## Status
- Phase 1: CSTA communication with MX-ONE - complete
- Phase 2: Phone integration test - complete
- Phase 3: Trunk state manager and multi-terminal broadcast - in progress

## Key Protocol Finding
MX-ONE CSTA TCP framing:

```text
4-byte big-endian Length
4-byte ASCII InvokeID
UTF-8 XML
```

Important:

```python
packet = (len(body) + 4).to_bytes(4, "big") + body
```

The Length field includes the 4-byte Length field itself.

## Main References
Read these first:
1. `PROJECT_SPEC.md`
2. `MXONE_CSTA_REVERSE_ENGINEERING.md`
3. `ARCHITECTURE.md`
4. `TODO.md`

## Suggested Codex Instruction
Read `README.md`, `PROJECT_SPEC.md`, and `MXONE_CSTA_REVERSE_ENGINEERING.md` before modifying code.
Do not change protocol behavior unless it matches the reverse-engineered packet capture behavior.
