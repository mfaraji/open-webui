Here's a comparison of the three laptops.

```genui
{
 "v": 1,
 "title": "Laptop comparison",
 "state": {
  "budget": 1500,
  "use": "work",
  "date": "2026-12-03",
  "email": "",
  "agree": false
 },
 "actions": {
  "pick": {
   "type": "prompt",
   "text": "Help me buy a laptop for {{use}} under ${{budget}}, delivered by {{date}}."
  },
  "copySpecs": {
   "type": "copy",
   "text": "Model A vs Model B"
  },
  "reset": {
   "type": "reset"
  }
 },
 "root": {
  "type": "stack",
  "children": [
   {
    "type": "heading",
    "text": "Which laptop fits?",
    "level": 2
   },
   {
    "type": "table",
    "caption": "Key specs",
    "columns": [
     {
      "label": "Model"
     },
     {
      "label": "Price",
      "format": "currency",
      "align": "end"
     },
     {
      "label": "Battery (h)",
      "align": "end",
      "highlight": true
     },
     {
      "label": "Backlit keyboard",
      "align": "center"
     }
    ],
    "rows": [
     [
      "Model A",
      1299,
      14,
      true
     ],
     [
      "Model B",
      999,
      9,
      false
     ],
     [
      "Model C",
      1599,
      18,
      true
     ]
    ]
   },
   {
    "type": "row",
    "children": [
     {
      "type": "progress",
      "label": "Budget used",
      "value": 1299,
      "max": 1500,
      "showValue": true,
      "tone": "accent"
     },
     {
      "type": "gauge",
      "label": "Value score",
      "value": 72,
      "min": 0,
      "max": 100,
      "thresholds": [
       {
        "value": 40,
        "tone": "danger"
       },
       {
        "value": 70,
        "tone": "warning"
       },
       {
        "value": 100,
        "tone": "success"
       }
      ]
     }
    ]
   },
   {
    "type": "chart",
    "kind": "bar",
    "title": "Battery life",
    "labels": [
     "Model A",
     "Model B",
     "Model C"
    ],
    "series": [
     {
      "name": "Hours",
      "data": [
       14,
       9,
       18
      ]
     }
    ],
    "unit": "h"
   },
   {
    "type": "timeline",
    "items": [
     {
      "time": "Mon",
      "title": "Order"
     },
     {
      "time": "Wed",
      "title": "Ships",
      "tone": "info"
     },
     {
      "time": "Fri",
      "title": "Delivered",
      "tone": "success",
      "icon": "check"
     }
    ]
   },
   {
    "type": "calendar",
    "month": "2026-12",
    "bind": "date",
    "events": [
     {
      "date": "2026-12-03",
      "title": "Delivery window",
      "tone": "success"
     },
     {
      "date": "2026-12-10",
      "title": "Return deadline",
      "tone": "warning"
     }
    ]
   },
   {
    "type": "kv",
    "cols": 2,
    "items": [
     {
      "label": "Warranty",
      "value": "2 years"
     },
     {
      "label": "Weight",
      "value": "1.3 kg"
     }
    ]
   },
   {
    "type": "collapsible",
    "title": "More details",
    "children": [
     {
      "type": "markdown",
      "text": "Model C has the **best battery**. See `specs`.\n\n```genui\n{\"v\":1,\"root\":{\"type\":\"text\",\"value\":\"nested must not render\"}}\n```"
     }
    ]
   },
   {
    "type": "carousel",
    "perView": 2,
    "children": [
     {
      "type": "card",
      "title": "Model A"
     },
     {
      "type": "card",
      "title": "Model B"
     },
     {
      "type": "card",
      "title": "Model C"
     }
    ]
   },
   {
    "type": "code",
    "lang": "python",
    "code": "print('hello')"
   },
   {
    "type": "diagram",
    "syntax": "mermaid",
    "source": "graph LR; Order-->Ship-->Deliver"
   },
   {
    "type": "form",
    "submitLabel": "Ask for a recommendation",
    "on": {
     "submit": "pick"
    },
    "children": [
     {
      "type": "slider",
      "label": "Budget",
      "bind": "budget",
      "min": 500,
      "max": 3000,
      "step": 100,
      "format": "currency"
     },
     {
      "type": "select",
      "label": "Main use",
      "bind": "use",
      "options": [
       {
        "label": "Work",
        "value": "work"
       },
       {
        "label": "Gaming",
        "value": "gaming"
       }
      ]
     },
     {
      "type": "date",
      "label": "Deliver by",
      "bind": "date"
     },
     {
      "type": "input",
      "label": "Email (optional)",
      "bind": "email",
      "placeholder": "you@example.com"
     },
     {
      "type": "checkbox",
      "label": "Include refurbished",
      "bind": "agree"
     }
    ]
   },
   {
    "type": "row",
    "children": [
     {
      "type": "button",
      "label": "Copy summary",
      "on": {
       "click": "copySpecs"
      }
     },
     {
      "type": "button",
      "label": "Reset",
      "variant": "ghost",
      "on": {
       "click": "reset"
      }
     },
     {
      "type": "badge",
      "text": "In stock",
      "tone": "success"
     },
     {
      "type": "icon",
      "name": "star",
      "tone": "warning",
      "label": "Featured"
     }
    ]
   }
  ]
 }
}
```

Ordinary code still renders as code:

```python
print("not a UI block")
```
