First block is broken JSON:

```genui
{"v":1,"root":{"type":"text","value":"oops"
```

Second uses an unknown version:

```genui
{"v":7,"root":{"type":"text","value":"future"}}
```

Third has an unknown component that degrades:

```genui
{"v":1,"root":{"type":"stack","children":[{"type":"hologram","title":"Degraded to text"},{"type":"metric","label":"Still here","value":3}]}}
```

The prose after the blocks is intact.
