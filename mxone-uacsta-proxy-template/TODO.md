# TODO.md

## Completed

- [x] Packet encoder uses `len(body)+4`
- [x] Packet decoder reads `total_length-4`
- [x] InvokeID manager
- [x] SystemRegister
- [x] RequestSystemStatus
- [x] Dynamic trunk MonitorStart
- [x] MonitorStartResponse parsing
- [x] Trunk state mapping
- [x] Multi-phone SIP lamp broadcast
- [x] UDP and TCP SIP listener
- [x] Windows service entrypoint
- [x] Windows installer script

## Remaining

- [ ] Build and sign final Windows installer on a Windows build host
- [ ] Validate Windows service install/start/stop on customer-like Windows Server
- [ ] Capture and archive final customer acceptance test logs
