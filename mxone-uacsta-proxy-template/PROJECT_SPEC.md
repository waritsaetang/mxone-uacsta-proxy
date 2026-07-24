# PROJECT_SPEC.md

## Objective

Develop a Python-based CSTA client compatible with Mitel MX-ONE.

Primary goal: monitor MX-ONE trunk status through CSTA and distribute real-time trunk state to multiple Mitel 6900 phones.

## Confirmed Environment

- PBX: Mitel MX-ONE
- CSTA TCP Port: 8882
- Phone family: Mitel 6900
- Direction: emulate MiCollab behavior toward MX-ONE

## Windows Product

- Product: Flexcom MX-ONE CSTA Proxy
- Company: บริษัท เฟล็กซ์คอม จำกัด
- Publisher: Flexcom Co., Ltd.
- Windows Service: FlexcomMxoneCstaProxy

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

## Architecture

```text
MITEL SIP Phone <--> CSTA Proxy <--> MX-ONE
```

Internally:

```text
MX-ONE -> Python CSTA Client -> State Manager -> Phone Manager -> Mitel 6900 Phones
```

Only one MonitorStart per trunk. Multiple phones subscribe to the State Manager.
