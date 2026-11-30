# versions: specification

`newer` must behave as below.

These examples must hold:

```python
assert newer('1.10.0', '1.9.3')
assert not newer('1.2', '1.2.1')
```
