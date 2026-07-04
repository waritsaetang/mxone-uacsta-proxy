# TODO.md

## Immediate
- [ ] Implement packet encoder with `len(body)+4`
- [ ] Implement packet decoder with `total_length-4`
- [ ] Implement InvokeID manager
- [ ] Implement transport reconnect logic
- [ ] Implement SystemRegister
- [ ] Implement RequestSystemStatus
- [ ] Implement MonitorStart candidate for trunk `3010010001`
- [ ] Log all received XML

## Next
- [ ] Parse MonitorStartResponse
- [ ] Store monitorCrossRefID
- [ ] Parse DeliveredEvent
- [ ] Parse EstablishedEvent
- [ ] Parse ConnectionClearedEvent
- [ ] Map events to trunk state
- [ ] Broadcast state to multiple phones
