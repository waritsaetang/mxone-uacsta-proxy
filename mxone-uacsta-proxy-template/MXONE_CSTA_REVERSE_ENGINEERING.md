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

## Observed Startup
```text
GetSwitchingFunctionDevices(00000)
SystemRegister
RequestSystemStatus
GetSwitchingFunctionDevices(9388)
MonitorStart N<9388!4>
MonitorStart N<9388!3>
MonitorStart N<9388!2>
MonitorStart 9388
```

## Event Goal
```text
cleared/free       -> FREE
seized/initiated   -> BUSY/SEIZED
delivered/alerting -> RINGING
established        -> CONNECTED
timeout/error      -> UNKNOWN
```

## Remaining Unknowns
- Exact MonitorStart object format accepted for trunk `3010010001`
- Final event mapping for trunk-specific events
