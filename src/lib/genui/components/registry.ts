import type { HostComponent } from '../protocol/types';

import Card from './layout/Card.svelte';
import Stack from './layout/Stack.svelte';
import Row from './layout/Row.svelte';
import Grid from './layout/Grid.svelte';
import Tabs from './layout/Tabs.svelte';
import Collapsible from './layout/Collapsible.svelte';
import Divider from './layout/Divider.svelte';
import Carousel from './layout/Carousel.svelte';

import Chart from './data/Chart.svelte';
import Metric from './data/Metric.svelte';
import Progress from './data/Progress.svelte';
import Gauge from './data/Gauge.svelte';
import Table from './data/Table.svelte';
import Timeline from './data/Timeline.svelte';
import Calendar from './data/Calendar.svelte';
import KeyValue from './data/KeyValue.svelte';
import Causes from './data/Causes.svelte';

import Text from './content/Text.svelte';
import Heading from './content/Heading.svelte';
import MarkdownBlock from './content/MarkdownBlock.svelte';
import ImageBlock from './content/ImageBlock.svelte';
import IconBlock from './content/IconBlock.svelte';
import Badge from './content/Badge.svelte';
import LinkBlock from './content/LinkBlock.svelte';
import CodeBlock from './content/CodeBlock.svelte';
import Diagram from './content/Diagram.svelte';

import Button from './input/Button.svelte';
import Checkbox from './input/Checkbox.svelte';
import Slider from './input/Slider.svelte';
import Select from './input/Select.svelte';
import DateInput from './input/DateInput.svelte';
import TextInput from './input/TextInput.svelte';
import Form from './input/Form.svelte';
import Segmented from './input/Segmented.svelte';
import Questions from './input/Questions.svelte';

/** Component type (catalog_v1.json) -> renderer. Every catalogued type must be registered. */
export const registry: Record<string, HostComponent> = {
	card: Card,
	stack: Stack,
	row: Row,
	grid: Grid,
	tabs: Tabs,
	collapsible: Collapsible,
	divider: Divider,
	carousel: Carousel,
	chart: Chart,
	metric: Metric,
	progress: Progress,
	gauge: Gauge,
	table: Table,
	timeline: Timeline,
	calendar: Calendar,
	kv: KeyValue,
	text: Text,
	heading: Heading,
	markdown: MarkdownBlock,
	image: ImageBlock,
	icon: IconBlock,
	badge: Badge,
	link: LinkBlock,
	code: CodeBlock,
	diagram: Diagram,
	button: Button,
	checkbox: Checkbox,
	slider: Slider,
	select: Select,
	date: DateInput,
	input: TextInput,
	form: Form,
	segmented: Segmented,
	causes: Causes,
	questions: Questions
};
