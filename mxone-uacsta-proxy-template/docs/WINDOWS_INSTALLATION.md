# Windows Installation

## Product

Flexcom MX-ONE CSTA Proxy

Publisher: Flexcom Co., Ltd.

## Installer

Run as Administrator:

```text
Flexcom_MXONE_CSTA_Proxy_Setup.exe
```

The installer asks for:

- MX-ONE IP Address
- MX-ONE CSTA Port, default `8882`
- SIP Listen Port, default `5060`

The installer creates:

```text
C:\Program Files\Flexcom\MXONE CSTA Proxy
```

It also creates:

```text
config.yaml
logs\
```

## Generated Configuration

```yaml
application:
  name: Flexcom MX-ONE CSTA Proxy
  version: 1.0.0

mxone:
  host: <MXONE_IP_FROM_INSTALLER>
  csta_port: <MXONE_CSTA_PORT_FROM_INSTALLER>

sip:
  listen_ip: 0.0.0.0
  listen_port: <SIP_PORT_FROM_INSTALLER>
```

The application also uses internal logging defaults:

```yaml
logging:
  level: INFO
  path: logs/proxy.log
  max_size_mb: 20
  backup_files: 10
```
