# PROJECT_SPEC.md

## Objective
Develop a Python-based CSTA client compatible with Mitel MX-ONE.

Primary goal: monitor MX-ONE trunk status through CSTA and distribute real-time trunk state to multiple Mitel 6900 phones.

## Confirmed Environment
- PBX: Mitel MX-ONE
- CSTA TCP Port: 8882
- Phone family: Mitel 6900
- Target trunk example: `3010010001`
- Direction: emulate MiCollab behavior toward MX-ONE

## Protocol
Packet format:

```text
Length(4 bytes, Big Endian)
InvokeID(4 ASCII digits)
UTF-8 XML
```

The Length field includes the 4-byte Length field itself.

```python
body = invoke_id.encode("utf-8") + xml.encode("utf-8")
packet = (len(body) + 4).to_bytes(4, "big") + body
```

Receiving:

```python
hdr = recv_all(sock, 4)
packet_length = int.from_bytes(hdr, "big")
body = recv_all(sock, packet_length - 4)
```

## InvokeID
- ASCII
- 4 digits
- Increment sequentially
- Response uses same InvokeID

## Startup Sequence Observed from MiCollab PCAP
```text
Connect TCP
GetSwitchingFunctionDevices(00000)
SystemRegister
RequestSystemStatus
GetSwitchingFunctionDevices(target)
MonitorStart(...)
Receive events
```

## Architecture
```text
MX-ONE -> Python CSTA Client -> State Manager -> Phone Manager -> Mitel 6900 Phones
```

Only one MonitorStart per trunk. Multiple phones subscribe to the State Manager.

## Non-Goals
- Do not make Mitel 6900 phone act as direct uaCSTA client.
- Do not rely on `csta proxy` phone setting.
- Do not use BroadSoft SCA/BLA as core trunk-monitor logic.
