# Service Operation

## Windows Service

Service name:

```text
FlexcomMxoneCstaProxy
```

Display name:

```text
Flexcom MX-ONE CSTA Proxy
```

Description:

```text
Mitel MX-ONE CSTA Proxy Service
```

Startup type:

```text
Automatic
```

Recovery policy:

- First failure: Restart service
- Second failure: Restart service
- Subsequent failures: Restart service

## Commands

Run from the install directory:

```bat
mxone-csta-proxy.exe --run-console
mxone-csta-proxy.exe --install-service
mxone-csta-proxy.exe --uninstall-service
mxone-csta-proxy.exe --start
mxone-csta-proxy.exe --stop
mxone-csta-proxy.exe --restart
mxone-csta-proxy.exe --diagnostic
```

Batch wrappers:

```bat
install_service.bat
uninstall_service.bat
start_service.bat
stop_service.bat
restart_service.bat
```
