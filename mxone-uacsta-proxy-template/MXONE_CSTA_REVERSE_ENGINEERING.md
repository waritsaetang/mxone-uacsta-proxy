# MXONE_CSTA_REVERSE_ENGINEERING.md

## Key Finding

The original `invalidFile` issue was caused by incorrect length prefix.

Wrong:

```python
packet = len(body).to_bytes(4, "big") + body
```

Correct:

```python
packet = (len(body) + 4).to_bytes(4, "big") + body
```

## Confirmed Packet Format

```text
00 00 00 FA        Length = total packet length including this field
30 30 31 37        InvokeID = "0017"
3C 3F 78 6D 6C     XML begins: <?xml
```

## Confirmed Behavior

- `invalidFile`: framing/XML parse problem
- `generic`: framing/XML parse valid, operation/object/state not accepted

## Confirmed MiCollab Role

MiCollab communicates with MX-ONE using CSTA. Mitel 6900 phones are UI endpoints in this design.

## Event Goal

```text
cleared/free       -> idle
seized/initiated   -> seized
delivered/alerting -> seized
established        -> seized
timeout/error      -> idle until confirmed otherwise
```
