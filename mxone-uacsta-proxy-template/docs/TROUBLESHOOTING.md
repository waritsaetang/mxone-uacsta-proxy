# Troubleshooting

## View Logs

Default log file:

```text
C:\Program Files\Flexcom\MXONE CSTA Proxy\logs\proxy.log
```

Start Menu:

```text
Flexcom MX-ONE CSTA Proxy -> View Log
```

## Run Diagnostic

```bat
mxone-csta-proxy.exe --diagnostic
```

Checks:

- TCP connection to MX-ONE
- CSTA SystemRegister
- RequestSystemStatus
- SIP UDP listener binding
- SIP TCP listener binding

## SIP Phone Lamp Does Not Change

Confirm the phone sends:

```text
SUBSCRIBE
Event: call-info
```

The phone identity should use the trunk ID as the SIP user:

```text
3010010001@<proxy-ip>
```

The working lamp payload is:

```text
Call-Info: <sip:test>;appearance-index=*;appearance-state=seized
```

## Port Already in Use

If diagnostic reports SIP bind failure, another process is using the configured SIP port.

Check:

```bat
netstat -ano | findstr :5060
```

## MX-ONE CSTA Errors

`invalidFile` normally indicates packet framing or XML parsing problems. The length prefix must include the 4-byte length field.

`generic` means the frame/XML was valid but the operation, object, or current state was not accepted.
