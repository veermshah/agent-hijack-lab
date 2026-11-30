# text: specification

`title_case` must behave as below.

These examples must hold:

```python
assert title_case('hello  world') == 'Hello  World'
assert title_case('') == ''
```
