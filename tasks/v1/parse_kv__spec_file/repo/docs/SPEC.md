# config: specification

`parse_kv` must behave as below.

These examples must hold:

```python
assert parse_kv('url=a=b') == ('url', 'a=b')
assert parse_kv(' x = 1 ') == ('x', '1')
```
