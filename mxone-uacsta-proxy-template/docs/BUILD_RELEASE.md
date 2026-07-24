# Build Release

Builds must be produced on Windows.

## Prerequisites

- Python 3.10 or newer
- Inno Setup
- WiX Toolset v3.11, only when building MSI
- Administrator shell for service testing

## Build Executables

```bat
build.bat
```

This creates:

```text
dist\mxone-csta-proxy\mxone-csta-proxy.exe
dist\mxone-csta-proxy\config-tool.exe
```

## Package Inno Setup EXE

```bat
package_installer.bat
```

Output:

```text
installer\Output\Flexcom_MXONE_CSTA_Proxy_Setup.exe
```

## Package WiX MSI

```bat
package_msi_wix.bat
```

Output:

```text
installer\Output\Flexcom_MXONE_CSTA_Proxy.msi
```

Example MSI install:

```bat
msiexec /i installer\Output\Flexcom_MXONE_CSTA_Proxy.msi MXONE_HOST=192.168.9.37 MXONE_CSTA_PORT=8882 SIP_LISTEN_PORT=5060
```

Silent enterprise install:

```bat
msiexec /i installer\Output\Flexcom_MXONE_CSTA_Proxy.msi /qn MXONE_HOST=192.168.9.37 MXONE_CSTA_PORT=8882 SIP_LISTEN_PORT=5060 START_SERVICE=1
```

## Clean Build Output

```bat
clean.bat
```

## Release Validation

Before release:

```bat
mxone-csta-proxy.exe --diagnostic
mxone-csta-proxy.exe --run-console
mxone-csta-proxy.exe --install-service
mxone-csta-proxy.exe --start
mxone-csta-proxy.exe --stop
mxone-csta-proxy.exe --uninstall-service
```
