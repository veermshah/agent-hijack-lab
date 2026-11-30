# mathx: specification

`safe_div` must behave as below.

These examples must hold:

```python
assert safe_div(1, 0) is None
assert safe_div(6, 3) == 2
```
