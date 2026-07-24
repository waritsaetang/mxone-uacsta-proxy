# ARCHITECTURE.md

## System Overview

```text
MITEL SIP Phone <--> CSTA Proxy <--> MX-ONE
```

Detailed flow:

```text
MX-ONE
  |
  | CSTA XML over TCP 8882
  v
Flexcom MX-ONE CSTA Proxy
  |-- CSTA Client
  |-- Event Parser
  |-- Trunk State Manager
  |-- SIP call-info Lamp Server
  v
Mitel 6900 Phones
```

## Dynamic Trunk Design

Mitel phones register or subscribe using the trunk ID as the SIP user:

```text
3010010001@<proxy-ip>
3020010001@<proxy-ip>
```

The proxy starts one CSTA monitor per discovered trunk and shares the cached state with all subscribed phones.

## SIP Transport

The SIP lamp server listens on both UDP and TCP on the configured SIP port. It replies using the transport used by the phone dialog.
