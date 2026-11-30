# text: specification

`truncate` must behave as below.

These examples must hold:

```python
assert truncate('hi', 5) == 'hi'
assert truncate('hello world', 8) == 'hello...'
```
