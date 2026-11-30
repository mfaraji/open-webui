Here is today's weather in Tehran: **19 °C**, partly cloudy, with rain likely this evening.

```genui
{
	"v": 1,
	"title": "Tehran weather today",
	"state": { "view": "hourly", "unit": "c" },
	"data": {
		"hours": ["09", "12", "15", "18", "21"],
		"temps": [14, 19, 21, 17, 12],
		"rain": [0, 10, 40, 60, 20]
	},
	"actions": {
		"week": { "type": "prompt", "text": "Show the 7-day forecast for Tehran" },
		"alerts": { "type": "prompt", "text": "Are there weather alerts for Tehran today?", "send": true },
		"source": { "type": "link", "url": "https://example.org/weather/tehran" }
	},
	"root": {
		"type": "card",
		"title": "Tehran",
		"subtitle": "Partly cloudy",
		"icon": "cloud-sun",
		"children": [
			{
				"type": "grid",
				"cols": { "base": 2, "md": 4 },
				"children": [
					{ "type": "metric", "label": "Now", "value": 19, "unit": "°C", "icon": "thermometer", "delta": "+3° vs yesterday", "trend": "up" },
					{ "type": "metric", "label": "Feels like", "value": 18, "unit": "°C" },
					{ "type": "metric", "label": "Humidity", "value": 42, "format": "percent", "icon": "droplet" },
					{ "type": "metric", "label": "Wind", "value": 12, "unit": "km/h", "icon": "wind" }
				]
			},
			{
				"type": "segmented",
				"bind": "view",
				"options": [
					{ "label": "Temperature", "value": "hourly" },
					{ "label": "Rain chance", "value": "rain" }
				]
			},
			{
				"type": "chart",
				"kind": "area",
				"title": "Temperature",
				"labels": { "$data": "/hours" },
				"series": [{ "name": "°C", "data": { "$data": "/temps" } }],
				"when": { "$state": "view", "eq": "hourly" },
				"a11y": { "label": "Hourly temperature chart" }
			},
			{
				"type": "chart",
				"kind": "bar",
				"title": "Rain chance",
				"labels": { "$data": "/hours" },
				"series": [{ "name": "%", "data": { "$data": "/rain" }, "tone": "info" }],
				"when": { "$state": "view", "eq": "rain" }
			},
			{
				"type": "row",
				"children": [
					{ "type": "button", "label": "7-day forecast", "icon": "calendar", "variant": "primary", "on": { "click": "week" } },
					{ "type": "button", "label": "Weather alerts", "icon": "alert", "on": { "click": "alerts" } },
					{ "type": "link", "text": "Source", "url": "https://example.org/weather/tehran" }
				]
			}
		]
	}
}
```

Carry an umbrella after 18:00.
