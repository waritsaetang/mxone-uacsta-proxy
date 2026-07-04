# CHANGELOG.md

## 0.1.0
Initial project skeleton.

Confirmed MX-ONE CSTA length prefix rule:

```python
packet = (len(body) + 4).to_bytes(4, "big") + body
```
