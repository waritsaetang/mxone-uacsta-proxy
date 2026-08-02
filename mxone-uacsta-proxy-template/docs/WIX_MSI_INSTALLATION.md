# WiX MSI Installation

This project can produce an enterprise-friendly MSI package with WiX Toolset v3.11.

## Prerequisites

- Windows build machine
- Python 3.10 or newer
- WiX Toolset v3.11
- WiX `bin` folder in `PATH`
- Administrator shell for service installation tests

Required WiX commands:

```bat
where heat
where candle
where light
```

## Build MSI

```bat
build.bat
package_msi_wix.bat
```

Output:

```text
installer\Output\Flexcom_MXONE_CSTA_Proxy.msi
```

## Interactive Install

The MSI is intended for enterprise deployment and does not show a custom wizard page.
Pass configuration values as MSI public properties:

```bat
msiexec /i installer\Output\Flexcom_MXONE_CSTA_Proxy.msi MXONE_HOST=192.168.9.37 MXONE_CSTA_PORT=8882 SIP_LISTEN_PORT=5060
```

Defaults:

```text
MXONE_HOST=127.0.0.1
MXONE_CSTA_PORT=8882
SIP_LISTEN_PORT=5060
START_SERVICE=1
```

## Silent Install

```bat
msiexec /i installer\Output\Flexcom_MXONE_CSTA_Proxy.msi /qn MXONE_HOST=192.168.9.37 MXONE_CSTA_PORT=8882 SIP_LISTEN_PORT=5060 START_SERVICE=1
```

To install but not start the service immediately:

```bat
msiexec /i installer\Output\Flexcom_MXONE_CSTA_Proxy.msi /qn MXONE_HOST=192.168.9.37 START_SERVICE=0
```

## Uninstall

```bat
msiexec /x installer\Output\Flexcom_MXONE_CSTA_Proxy.msi
```

Silent uninstall:

```bat
msiexec /x installer\Output\Flexcom_MXONE_CSTA_Proxy.msi /qn
```

## Generated Configuration

The MSI writes:

```text
C:\Program Files\Flexcom\MXONE CSTA Proxy\config.yaml
```

The generated file contains:

```yaml
application:
  name: Flexcom MX-ONE CSTA Proxy
  version: 1.0.3

mxone:
  host: <MXONE_HOST>
  csta_port: <MXONE_CSTA_PORT>

sip:
  listen_ip: 0.0.0.0
  listen_port: <SIP_LISTEN_PORT>
```

## Notes

- The Inno Setup installer remains available for technician-driven installs with a wizard.
- The MSI is better for GPO, SCCM, Intune, or scripted enterprise deployment.
- Build the Python executables before packaging MSI, or let `package_msi_wix.bat` call `build.bat` automatically.
