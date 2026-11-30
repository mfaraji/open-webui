Forecast from the tool:

```genui
{"v":1,"root":{"type":"card","title":{"$tool":"get_forecast","path":"/city"},"children":[
 {"type":"metric","label":"High","value":{"$tool":"get_forecast","path":"/days/0/high"},"unit":"°C"},
 {"type":"chart","kind":"line","labels":{"$tool":"get_forecast","path":"/labels"},"series":[{"name":"High","data":{"$tool":"get_forecast","path":"/highs"}}]},
 {"type":"metric","label":"Missing","value":{"$tool":"get_forecast","path":"/nope"}}
]}}
```
