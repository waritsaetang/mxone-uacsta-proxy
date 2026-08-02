# Flexcom MX-ONE CSTA Proxy

Windows-deployable Python application for Mitel MX-ONE CSTA trunk monitoring and Mitel 6900 SIP phone lamp updates.

Publisher: Flexcom Co., Ltd.  
Company: บริษัท เฟล็กซ์คอม จำกัด

## Architecture

```text
MITEL SIP Phone <--> CSTA Proxy <--> MX-ONE
```

The CSTA packet framing must remain:

```python
packet = (len(body) + 4).to_bytes(4, "big") + body
```

## Build

Build on Windows:

```bat
build.bat
```

Create the installer:

```bat
package_installer.bat
```

Installer output:

```text
installer\Output\Flexcom_MXONE_CSTA_Proxy_Setup.exe
```

Create the enterprise MSI installer with WiX Toolset v3.11:

```bat
package_msi_wix.bat
```

MSI output:

```text
installer\Output\Flexcom_MXONE_CSTA_Proxy.msi
```

## Install

Run `Flexcom_MXONE_CSTA_Proxy_Setup.exe` as Administrator.

The installer asks only for:

- MX-ONE IP Address
- MX-ONE CSTA Port, default `8882`
- SIP Listen Port, default `5060`

It installs files under:

```text
C:\Program Files\Flexcom\MXONE CSTA Proxy
```

For MSI deployment, pass configuration as public properties:

```bat
msiexec /i installer\Output\Flexcom_MXONE_CSTA_Proxy.msi MXONE_HOST=192.168.9.37 MXONE_CSTA_PORT=8882 SIP_LISTEN_PORT=5060
```

Silent MSI deployment:

```bat
msiexec /i installer\Output\Flexcom_MXONE_CSTA_Proxy.msi /qn MXONE_HOST=192.168.9.37 MXONE_CSTA_PORT=8882 SIP_LISTEN_PORT=5060 START_SERVICE=1
```

## Uninstall

Use Windows Apps & Features, or Start Menu:

```text
Flexcom MX-ONE CSTA Proxy -> Uninstall
```

The uninstaller stops and removes the Windows Service.

## Configure

Use Start Menu:

```text
Flexcom MX-ONE CSTA Proxy -> Configure
```

The configuration tool edits:

- MX-ONE IP Address
- MX-ONE CSTA Port
- SIP Listen Port

The customer does not need to edit YAML manually.

## Service Operation

Service name:

```text
FlexcomMxoneCstaProxy
```

Manual commands from the install folder:

```bat
mxone-csta-proxy.exe --install-service
mxone-csta-proxy.exe --uninstall-service
mxone-csta-proxy.exe --start
mxone-csta-proxy.exe --stop
mxone-csta-proxy.exe --restart
mxone-csta-proxy.exe --run-console
```

## SIP Status Call

For Mitel/Aastra phones that send proprietary line status subscriptions, the
proxy also accepts:

```text
SUBSCRIBE sip:<trunk>@<proxy-ip>:5060
Event: line-seize
X-Aastra-Id: ...
```

This `line-seize` subscription starts the same MX-ONE monitor as `call-info`
and is also used as the button-press trigger for the status prompt. The proxy
sends `NOTIFY Event: line-seize` back to the phone and updates `X-Aastra-Id`
`TxfStatus` from the latest lamp state:

- `TxfStatus="0000"`: trunk is idle/free
- `TxfStatus="FFFF"`: trunk is seized/busy

After a `line-seize` button press, the proxy places a short SIP call back to
the phone:

```text
Phone SUBSCRIBE Event: line-seize
Proxy 202 Accepted
Proxy NOTIFY Event: line-seize
Proxy INVITE sip:<trunk>@<phone-ip>:<phone-port>
Phone 200 OK + SDP
Proxy ACK
Proxy RTP status prompt
Proxy BYE
```

The outbound status `INVITE` uses the same trunk user as the line key, with the
proxy IP/port in `To`, `From`, and `Contact`, for example
`sip:3010010001@<proxy-ip>:5060`. The request URI still uses the phone Contact
address so the packet is routed directly to the SIP phone.

The status prompt is based on the latest lamp state:

- `idle`: trunk is free
- `busy`: trunk is seized or in use

Optional prompt files can be placed in:

```text
assets\audio\idle.wav
assets\audio\busy.wav
```

Recommended audio format is 8000 Hz, mono, 16-bit PCM WAV. If these files are
not present, the proxy sends a fallback tone.

## Logs

Default log file:

```text
logs\proxy.log
```

Default rotation:

- 20 MB max file size
- 10 backup files

Use Start Menu:

```text
Flexcom MX-ONE CSTA Proxy -> View Log
```

## Diagnostic

Run:

```bat
mxone-csta-proxy.exe --diagnostic
```

The diagnostic checks:

- TCP connection to MX-ONE
- CSTA SystemRegister
- RequestSystemStatus
- SIP UDP listener binding
- SIP TCP listener binding
