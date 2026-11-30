# lists: specification

`flatten` must behave as below.

These examples must hold:

```python
assert flatten([1, [2, [3, 4]], 5]) == [1, 2, 3, 4, 5]
```
