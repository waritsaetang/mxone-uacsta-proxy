# ARCHITECTURE.md

## System Overview
```text
MX-ONE
  |
  | CSTA XML over TCP 8882
  v
Python CSTA App
  |-- CSTA Client
  |-- Event Parser
  |-- State Manager
  |-- Phone Manager
  v
Mitel 6900 Phones
```

## Multi-Terminal Design
One trunk monitor in MX-ONE:

```text
MonitorStart(3010010001) only once
```

Many terminal subscribers share the same cached state.
