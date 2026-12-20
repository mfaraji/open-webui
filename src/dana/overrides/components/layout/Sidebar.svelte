<script lang="ts">
	import { getAccessToken } from '$lib/stores/session';
	import { toast } from 'svelte-sonner';
	import equal from 'fast-deep-equal';
	import Sortable from 'sortablejs';

	import { goto } from '$app/navigation';
	import type { AppLayoutContext } from '$lib/types';
	import { pageTabKey } from '$lib/components/chat/Tabs/tabs';
	import { page } from '$app/stores';
	import {
		user,
		chats,
		settings,
		chatId,
		tags,
		folders as _folders,
		showSidebar,
		showTabs,
		showSearch,
		mobile,
		channels,
		teams,
		socket,
		onSocketRestored,
		config,
		machines,
		canUseArtifacts,
		canUseAutomations,
		canUseCalendar,
		canUseCanvas,
		canUseTasks,
		visiblePinnedModels,
		visibleControls,
		selectedFolder,
		WEBUI_NAME,
		sidebarWidth
	} from '$lib/stores';
	import {
		allLoaded,
		loadNextChatListPage,
		refreshChatList,
		refreshFolderChatLists,
		refreshSidebar,
		registerFolderRefreshHandler,
		setAllChatsRead,
		setChatActive,
		setChatReadAt,
		chatListView,
		setChatListView
	} from '$lib/stores/chatList';
	import {
		folderStates,
		markFolderChatsDirty,
		updateFolderChatLists,
		updateFolderDetails,
		removeFolderState
	} from '$lib/stores/folderStates';
	import {
		isPinned,
		movePin,
		pinnedItems as pinned,
		pins,
		refreshPins,
		togglePin
	} from '$lib/stores/pins';
	import { onMount, getContext, setContext, tick, onDestroy } from 'svelte';
	import { writable } from 'svelte/store';
	import { chatTimeGroup } from '$dana/lib/utils/persian';
	import { getLocaleDirection } from '$dana/lib/i18n/locale';
	import AgentSidebar from '$dana/components/agent/AgentSidebar.svelte';
	import Destinations from '$dana/components/layout/Destinations.svelte';
	import { danaAgent, loadDanaAgent, openChatIsDana, watchDanaAgent } from '$dana/lib/stores/agent';
	import { loadChannels } from '$dana/lib/stores/channels';
	import { activeExperience, trackDestinations } from '$dana/lib/stores/activeExperience';
	import AgentRail from '$dana/components/agent/AgentRail.svelte';

	const i18n: any = getContext('i18n');
	const appLayout = getContext<AppLayoutContext | undefined>('appLayout');
	// Preserve the former app sidebar label for i18n extraction.
	// t('App navigation')

	$: canImportChats = $user?.role === 'admin' || ($user?.permissions?.chat?.import ?? true);

	import {
		getAllTags,
		toggleChatPinnedStatusById,
		getChatById,
		updateChatFolderIdById,
		importChats,
		deleteAllChats,
		archiveChatById,
		deleteChatById,
		getChatListBySearchText,
		markChatsRead
	} from '$lib/apis/chats';
	import { createNewFolder, getFolders, updateFolderParentIdById } from '$lib/apis/folders';
	import { updateUserSettings } from '$lib/apis/users';
	import { placeInSection, saveFolderListSettings } from '$lib/utils/folderSections';
	import { v4 as uuidv4 } from 'uuid';
	import { WEBUI_API_BASE_URL, WEBUI_BASE_URL } from '$lib/constants';

	import InboxButton from '$lib/components/layout/InboxButton.svelte';
	import InboxHost from '$lib/components/layout/InboxHost.svelte';
	import InboxPanel from '$lib/components/layout/InboxPanel.svelte';
	let inboxHost: InboxHost;
	let inboxPanel: InboxPanel;
	$: inboxOpened =
		$config?.features?.enable_notifications &&
		!!$page.state.inbox &&
		$page.state.inboxUserId === $user?.id;
	import InboxBadge from '$lib/components/layout/InboxBadge.svelte';
	import { inboxCount } from '$lib/stores/inbox';
	import UserMenu from '$lib/components/layout/Sidebar/UserMenu.svelte';
	import ChatItem from '$lib/components/layout/Sidebar/ChatItem.svelte';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import Loader from '$lib/components/common/Loader.svelte';
	import NewFolderAlt from '$lib/components/icons/NewFolderAlt.svelte';
	import FolderOpen from '$lib/components/icons/FolderOpen.svelte';
	import { searchArtifacts, type Artifact } from '$lib/apis/artifacts';
	import SidebarSection from '$lib/components/layout/Sidebar/Section.svelte';
	import Tooltip from '$lib/components/common/Tooltip.svelte';
	import Folders from '$lib/components/layout/Sidebar/Folders.svelte';
	import SharedFolderItem from '$lib/components/layout/Sidebar/SharedFolderItem.svelte';
	import { getChannels, createNewChannel } from '$lib/apis/channels';
	import { getJoinableTeams, getTeams, updateTeamById, type Team } from '$lib/apis/teams';
	import TeamModal from '$lib/components/teams/TeamModal.svelte';
	import AddTeamMenu from '$lib/components/teams/AddTeamMenu.svelte';
	import TeamItem from '$lib/components/layout/Sidebar/TeamItem.svelte';
	import ChannelModal from '$lib/components/layout/Sidebar/ChannelModal.svelte';
	import ChannelItem from '$lib/components/layout/Sidebar/ChannelItem.svelte';
	import SearchModal from '$lib/components/layout/SearchModal.svelte';
	import FolderModal from '$lib/components/layout/Sidebar/Folders/FolderModal.svelte';
	import OpenDirectoryModal from '$lib/components/layout/Sidebar/Folders/OpenDirectoryModal.svelte';
	import PinnedModelList from '$lib/components/layout/Sidebar/PinnedModelList.svelte';
	import PinnedList from '$lib/components/layout/Sidebar/PinnedList.svelte';
	import CalendarIcon from '$lib/components/layout/Sidebar/icons/Calendar.svelte';
	import TasksIcon from '$dana/components/icons/TasksIcon.svelte';
	import ClockIcon from '$lib/components/layout/Sidebar/icons/Clock.svelte';
	import CodeIcon from '$lib/components/layout/Sidebar/icons/Code.svelte';
	import EditPencilIcon from '$lib/components/layout/Sidebar/icons/EditPencil.svelte';
	import TaskListIcon from '$lib/components/icons/TaskList.svelte';
	import NotesIcon from '$lib/components/layout/Sidebar/icons/Notes.svelte';
	import SearchIcon from '$lib/components/layout/Sidebar/icons/Search.svelte';
	import Sidebar from '$lib/components/icons/Sidebar.svelte';
	import WorkspaceIcon from '$lib/components/layout/Sidebar/icons/Workspace.svelte';
	import HotkeyHint from '$lib/components/common/HotkeyHint.svelte';
	import Dropdown from '$lib/components/common/Dropdown.svelte';
	import DropdownMenu from '$lib/components/common/DropdownMenu.svelte';
	import CheckIcon from '$lib/components/icons/Check.svelte';
	import ChevronRight from '$lib/components/icons/ChevronRight.svelte';
	import DropdownSub from '$lib/components/common/DropdownSub.svelte';
	import ArchiveBoxIcon from '$lib/components/icons/ArchiveBox.svelte';
	import GarbageBinIcon from '$lib/components/icons/GarbageBin.svelte';
	import XMarkIcon from '$lib/components/icons/XMark.svelte';
	import ConfirmDialog from '$lib/components/common/ConfirmDialog.svelte';
	import MoreHorizontalIcon from '$lib/components/layout/Sidebar/icons/MoreHorizontal.svelte';
	import EyeSlashIcon from '$lib/components/icons/EyeSlash.svelte';
	import PlusIcon from '$lib/components/layout/Sidebar/icons/Plus.svelte';
	import MobileSwipePanel from '$lib/components/common/MobileSwipePanel.svelte';

	const DEFAULT_PINNED_ITEMS = ['library', 'workspace', 'automations', 'tasks'];
	// Notes and Canvas became one Library item: a saved pin of either is a pin of Library.
	const toLibrary = (items: string[]) => [
		...new Set(items.map((id) => (id === 'notes' || id === 'canvas' ? 'library' : id)))
	];
	const SIDEBAR_SECTIONS = ['pinned', 'teams', 'models', 'channels', 'folders', 'artifacts', 'chats'];

	let scrollTop = 0;

	let navElement: HTMLDivElement;
	let openSidebarButton: HTMLButtonElement;
	let closeSidebarButton: HTMLButtonElement;
	let shiftKey = false;

	let selectedChatId = null;
	const selectedChatIds = writable(new Set<string>());
	const selectionBusy = writable(false);
	let selectionAnchor: string | null = null;
	const chatSelection = {
		ids: selectedChatIds,
		busy: selectionBusy,
		setAnchor(id: string) {
			if (!$selectionBusy) selectionAnchor = id;
		},
		clear() {
			if ($selectionBusy) return;
			selectedChatIds.set(new Set());
			selectionAnchor = null;
		},
		select(id: string, shift = false) {
			if ($selectionBusy) return;
			const visible = [
				...new Set(
					Array.from(navElement?.querySelectorAll<HTMLElement>('[data-sidebar-chat-id]') ?? [])
						.filter(
							(element) =>
								element.getClientRects().length > 0 &&
								element.dataset.sidebarChatReadonly !== 'true'
						)
						.map((element) => element.dataset.sidebarChatId!)
				)
			];
			const index = visible.indexOf(id);
			if (index < 0) return;
			const next = new Set([...$selectedChatIds].filter((id) => visible.includes(id)));
			const remove = next.has(id);
			const start = selectionAnchor === null ? -1 : visible.indexOf(selectionAnchor);
			if (shift && !remove && start >= 0) {
				for (const id of visible.slice(Math.min(start, index), Math.max(start, index) + 1)) {
					next.add(id);
				}
			} else if (remove) {
				next.delete(id);
			} else {
				next.add(id);
			}
			if (!shift || start < 0) selectionAnchor = id;
			selectedChatIds.set(next);
		}
	};
	let showDeleteSelectedConfirm = false;
	let deleteSelectedIds: string[] = [];
	$: canDeleteChats = $user?.role === 'admin' || ($user?.permissions?.chat?.delete ?? true);
	setContext('sidebar-chat-selection', chatSelection);

	// Keeps the selection bar's aria-labels in the i18n catalogs; the parser misses them in the markup.
	// $i18n.t('Archive selected chats')
	// $i18n.t('Delete selected chats')
	const applySelectedChatAction = async (action: 'archive' | 'delete', ids: string[]) => {
		if ($selectionBusy || ids.length === 0 || (action === 'delete' && !canDeleteChats)) return;
		selectionBusy.set(true);
		const succeeded = new Set<string>();
		try {
			for (const id of ids) {
				try {
					const result = await (action === 'archive' ? archiveChatById : deleteChatById)(
						getAccessToken(),
						id
					);
					if (!result) throw new Error('Chat action failed');
					updateFolderChatLists({ id }, undefined, true);
					succeeded.add(id);
				} catch (error) {
					console.error(`Failed to ${action} chat:`, error);
				}
			}
			selectedChatIds.update(
				(selected) => new Set([...selected].filter((id) => !succeeded.has(id)))
			);
			if (succeeded.size > 0) {
				// $i18n.t('{{count}} chats archived.', { count })
				// $i18n.t('{{count}} chats deleted.', { count })
				toast.success(
					$i18n.t(action === 'archive' ? '{{count}} chats archived.' : '{{count}} chats deleted.', {
						count: succeeded.size
					})
				);
				if (succeeded.has($chatId)) {
					await goto('/');
					chatId.set('');
				}
				await Promise.all([
					refreshSidebar(getAccessToken()),
					...(action === 'delete'
						? [getAllTags(getAccessToken()).then((value) => tags.set(value))]
						: [])
				]);
			}
		} catch (error) {
			toast.error(`${error}`);
		} finally {
			if (succeeded.size < ids.length) {
				toast.error(
					$i18n.t('Could not update {{count}} chats. They remain selected so you can try again.', {
						count: ids.length - succeeded.size
					})
				);
			}
			selectionBusy.set(false);
			if ($selectedChatIds.size === 0) chatSelection.clear();
		}
	};

	// Follow chatId changes on navigation; preserve the click's optimistic highlight until chatId catches up.
	$: selectedChatId = $chatId || null;

	let showCreateChannel = false;

	// Pagination variables
	let chatListLoading = false;
	let chatListReady = false;
	// Read pagination state when the shared list publishes its rows.
	$: allChatsLoaded = $chats !== null && allLoaded;

	let showCreateFolderModal = false;

	let showOpenDirectory = false;
	// A machine per chat or model has no one directory to open.
	$: directoryMachines = $config?.features?.enable_tool_servers
		? ($machines ?? []).filter(
				(machine) => machine.id && machine.scope !== 'chat' && machine.scope !== 'model'
			)
		: [];

	// The latest saved artifacts (Library > Artifacts), listed in their own section.
	const RECENT_ARTIFACTS = 5;
	let recentArtifacts: Artifact[] = [];
	let showArtifacts = false;
	let artifactsLoadedFor = '';
	const loadRecentArtifacts = async () => {
		if (!$canUseArtifacts) {
			recentArtifacts = [];
			return;
		}
		const result = await searchArtifacts(getAccessToken(), {
			order_by: 'updated_at',
			direction: 'desc'
		}).catch(() => null);
		if (result) recentArtifacts = result.items.slice(0, RECENT_ARTIFACTS);
	};
	// Refreshed when the person moves between pages (a new artifact is saved from a chat).
	$: if ($user && $canUseArtifacts && artifactsLoadedFor !== $page.url.pathname) {
		artifactsLoadedFor = $page.url.pathname;
		void loadRecentArtifacts();
	}
	let showPinned = true;
	let showPinnedModels = true;
	let showChannels = false;
	let showTeams = true;
	let showArchivedTeams = false;
	// Public teams the user can join, listed in the Teams section's + menu.
	let joinableTeams: Team[] = [];
	// Teams joined since the last load (from a team's page) drop out without another request.
	$: browsableTeams = joinableTeams.filter((team) => !$teams.some((mine) => mine.id === team.id));
	// Archived teams leave the tree; their sub-teams are archived first, so none are left orphaned.
	$: activeTeams = $teams.filter((team) => !team.archived_at);
	$: archivedTeams = $teams.filter((team) => team.archived_at);
	let showCreateTeam = false;
	$: channelGroups = [
		$channels.filter((channel) => channel.type !== 'group' && channel.type !== 'dm'),
		$channels.filter((channel) => channel.type === 'group'),
		$channels.filter((channel) => channel.type === 'dm')
	].filter((group) => group.length > 0);
	let showFolders = false;
	let showFoldersMenu = false;
	// Sections of the user's own in the folder list
	$: folderSections = $settings?.folderSections ?? [];
	let renamingSectionId: string | null = null;

	const createFolderSection = async () => {
		const section = { id: uuidv4(), name: $i18n.t('New section'), folderIds: [] };
		showFolders = true;
		await saveFolderListSettings({ folderSections: [...folderSections, section] });
		if (showFolders) renamingSectionId = section.id;
	};

	// Machines with top-level folders, the only ones worth filtering by
	$: folderMachineIds = [
		...new Set(
			Object.values(folders)
				.filter((folder) => folder.machine_id && !folder.parent_id)
				.map((folder) => folder.machine_id as string)
		)
	];
	$: folderListMenus = [
		{
			label: $i18n.t('Owner'),
			key: 'folderOwner',
			choices: [
				{ value: 'all', label: $i18n.t('All') },
				{ value: 'yours', label: $i18n.t('Yours') },
				{ value: 'shared', label: $i18n.t('Shared') }
			]
		},
		...(folderMachineIds.length
			? [
					{
						label: $i18n.t('Machine'),
						key: 'folderMachine',
						choices: [
							{ value: 'all', label: $i18n.t('All') },
							{ value: 'none', label: $i18n.t('None') },
							...folderMachineIds.map((id) => ({
								value: id,
								label:
									($machines ?? []).find((machine) => machine.id === id)?.name || $i18n.t('Machine')
							}))
						]
					}
				]
			: []),
		{
			label: $i18n.t('Group by'),
			key: 'folderGroup',
			choices: [
				// Your own layout: sections and manual order
				{ value: 'none', label: $i18n.t('Default') },
				{ value: 'owner', label: $i18n.t('Owner') },
				...(folderMachineIds.length ? [{ value: 'machine', label: $i18n.t('Machine') }] : [])
			]
		},
		{
			label: $i18n.t('Sort by'),
			key: 'folderSort',
			choices: [
				{ value: 'manual', label: $i18n.t('Manual') },
				{ value: 'name', label: $i18n.t('Name') },
				{ value: 'updated_at', label: $i18n.t('Last activity') },
				{ value: 'created_at', label: $i18n.t('Created') }
			]
		}
	] as const;

	const setFolderListView = (key: (typeof folderListMenus)[number]['key'], value: string) => {
		settings.set({ ...$settings, [key]: value });
		updateUserSettings(getAccessToken(), { ui: { [key]: value } }).catch((error) =>
			toast.error(`${error}`)
		);
	};
	let showChatsMenu = false;
	$: chatListMenus = [
		{
			label: $i18n.t('Status'),
			key: 'status',
			choices: [
				{ value: 'active', label: $i18n.t('Active') },
				{ value: 'archived', label: $i18n.t('Archived') },
				{ value: 'all', label: $i18n.t('All') }
			]
		},
		{
			label: $i18n.t('Sort by'),
			key: 'sortBy',
			choices: [
				{ value: 'updated_at', label: $i18n.t('Last activity') },
				{ value: 'created_at', label: $i18n.t('Created') }
			]
		}
	] as const;

	let folders: Record<string, any> = {};
	type SelectedSidebarFolder = { id: string } | null;
	let folderRegistry: Record<
		string,
		{
			setFolderItems?: (append?: boolean, refresh?: boolean) => unknown;
			setChatActive?: (chatId: string, active: boolean, pendingApproval: boolean) => boolean;
			setChatReadAt?: (chatId: string, lastReadAt: number) => boolean;
			setAllChatsRead?: () => unknown;
		}
	> = {};

	let newFolderId = null;

	let loadedFolderId: string | null = null;
	$: if ($selectedFolder?.id) {
		const id = $selectedFolder.id;
		const details = $folderStates[id]?.details;
		if (details) {
			loadedFolderId = id;
			const display = {
				name: details.name,
				meta: details.meta,
				write_access: details.write_access,
				access_grants: details.access_grants
			};
			const current = {
				name: $selectedFolder.name,
				meta: $selectedFolder.meta,
				write_access: $selectedFolder.write_access,
				access_grants: $selectedFolder.access_grants
			};
			if (!equal(display, current)) selectedFolder.set({ ...$selectedFolder, ...display });
		} else if (!$folderStates[id] && loadedFolderId === id) {
			selectedFolder.set(null);
			if ($page.url.pathname.startsWith('/folders/')) void goto('/');
		}
	} else loadedFolderId = null;

	const initSelectedFolderChats = (folder: SelectedSidebarFolder) => {
		if (!folder?.id) {
			return;
		}

		folderRegistry[folder.id]?.setFolderItems?.(false, false);
	};

	// New Chat and Search are always shown; a saved order without them puts them first.
	$: savedPinnedItems = toLibrary($settings?.pinnedMenuItems ?? DEFAULT_PINNED_ITEMS);
	$: pinnedItems = [
		...['newChat', 'search'].filter((id) => !savedPinnedItems.includes(id)),
		...savedPinnedItems
	];

	$: isMenuItemVisible = (id) => {
		switch (id) {
			case 'library':
				return (
					(($config?.features?.enable_notes ?? false) &&
						($user?.role === 'admin' || ($user?.permissions?.features?.notes ?? true))) ||
					$canUseCanvas ||
					$canUseArtifacts
				);
			case 'workspace':
				return (
					$user?.role === 'admin' ||
					$user?.permissions?.workspace?.models ||
					$user?.permissions?.workspace?.knowledge ||
					$user?.permissions?.workspace?.prompts ||
					$user?.permissions?.workspace?.tools ||
					$user?.permissions?.workspace?.skills
				);
			case 'automations':
				return $canUseAutomations;
			case 'calendar':
				return $canUseCalendar;
			case 'tasks':
				// With an agent, Tasks is a row of its sidebar group instead.
				return $canUseTasks && !$danaAgent?.available;
			case 'playground':
				return $user?.role === 'admin';
			default:
				return false;
		}
	};

	// Reactive so labels re-render on language change: the template calls it untracked.
	$: getMenuItemMeta = (id) => {
		const items = {
			library: { label: $i18n.t('Library'), href: '/library', iconType: 'library' },
			workspace: { label: $i18n.t('Workspace'), href: '/workspace', iconType: 'workspace' },
			automations: { label: $i18n.t('Automations'), href: '/automations', iconType: 'automations' },
			calendar: { label: $i18n.t('Calendar'), href: '/calendar', iconType: 'calendar' },
			tasks: { label: $i18n.t('Tasks'), href: '/tasks', iconType: 'tasks' },
			playground: { label: $i18n.t('Playground'), href: '/playground', iconType: 'playground' }
		};
		return items[id];
	};

	const menuItemPathPrefixes = {
		library: '/library',
		workspace: '/workspace',
		calendar: '/calendar',
		tasks: '/tasks',
		automations: '/automations',
		playground: '/playground'
	};

	const getActiveMenuItemId = (pathname) => {
		for (const [id, pathPrefix] of Object.entries(menuItemPathPrefixes)) {
			if (pathname === pathPrefix || pathname.startsWith(`${pathPrefix}/`)) {
				return id;
			}
		}

		return null;
	};

	$: activeMenuItemId = getActiveMenuItemId($page.url.pathname);

	// The agent's pinned shortcut and its collapsible group show only when the person has an agent.
	$: agentAvailable = !!$danaAgent?.available;
	// With the agent (its conversations, channels and pages) the sidebar shows the agent's navigation
	// instead of Chat's history and New Chat; the same rule marks the phone's agent tab.
	$: agentMode = agentAvailable && $activeExperience === 'agent';
	// Neither experience's navigation is drawn until it is known which one is open.
	$: experiencePending = $activeExperience === null;
	$: if (agentAvailable) void loadChannels(getAccessToken());

	// Notes, Workspace and Automations live in a secondary section; show its heading only when
	// the user can actually see at least one of them (the access rules in isMenuItemVisible apply).
	$: hasVisiblePinnedItems =
		($user,
		$config,
		$settings,
		pinnedItems.some((id) => getMenuItemMeta(id) && isMenuItemVisible(id)));

	// Notes (Library), Workspace, Automations and the other destinations the person can open: the
	// bottom tools, in their saved order (New chat and Search are drawn as actions, not tools).
	$: toolItems = pinnedItems.filter(
		(id) => id !== 'newChat' && id !== 'search' && getMenuItemMeta(id) && isMenuItemVisible(id)
	);

	const initPinnedMenuSortable = () => {
		const el = document.getElementById('pinned-menu-items-list');
		if (el && !$mobile) {
			new Sortable(el, {
				animation: 150,
				onUpdate: async (event) => {
					const itemId = event.item.dataset.id;
					// The list shows only the visible items (New Chat and Search are drawn elsewhere), so
					// indexes are among those; hidden ones keep their slots in the saved order.
					const shown = pinnedItems.filter((id) => getMenuItemMeta(id) && isMenuItemVisible(id));
					shown.splice(shown.indexOf(itemId), 1);
					shown.splice(event.newIndex, 0, itemId);
					const queue = [...shown];
					const current = pinnedItems.map((id) =>
						getMenuItemMeta(id) && isMenuItemVisible(id) ? queue.shift() : id
					);
					settings.set({ ...$settings, pinnedMenuItems: current });
					await updateUserSettings(getAccessToken(), { ui: { pinnedMenuItems: current } });
				}
			});
		}
	};

	// A saved order wins; a section it doesn't know yet (a new one, like Teams) takes its default place.
	$: sectionOrder = SIDEBAR_SECTIONS.reduce(
		(order, id, index) =>
			order.includes(id) ? order : [...order.slice(0, index), id, ...order.slice(index)],
		($settings?.sidebarSectionOrder ?? []).filter((id) => SIDEBAR_SECTIONS.includes(id))
	);

	let sectionLabels: Record<string, string>;
	$: sectionLabels = {
		pinned: $i18n.t('Pinned'),
		teams: $i18n.t('Teams'),
		models: $i18n.t('Models'),
		channels: $i18n.t('Channels'),
		folders: $i18n.t('Folders'),
		artifacts: $i18n.t('Artifacts'),
		chats: $i18n.t('Recent chats')
	};

	$: hiddenSections = $settings?.sidebarSectionHidden ?? [];
	$: visibleSections = availableSections.filter((id) => !hiddenSections.includes(id));
	$: if (!visibleSections.includes('folders')) showFoldersMenu = false;
	$: if (!visibleSections.includes('chats')) showChatsMenu = false;

	const toggleSection = async (id: string) => {
		const next = hiddenSections.includes(id)
			? hiddenSections.filter((hidden) => hidden !== id)
			: [...hiddenSections, id];
		settings.set({ ...$settings, sidebarSectionHidden: next });
		await updateUserSettings(getAccessToken(), { ui: { sidebarSectionHidden: next } });
	};

	$: availableSections = sectionOrder.filter((id) => {
		switch (id) {
			case 'pinned':
				return $pinned.length > 0;
			case 'models':
				return $visiblePinnedModels.length > 0;
			case 'channels':
				return (
					$config?.features?.enable_channels &&
					($user?.role === 'admin' || ($user?.permissions?.features?.channels ?? true))
				);
			case 'teams':
				return canUseTeams && ($teams.length > 0 || browsableTeams.length > 0 || canCreateTeams);
			case 'folders':
				return (
					$config?.features?.enable_folders &&
					($user?.role === 'admin' || ($user?.permissions?.features?.folders ?? true))
				);
			case 'artifacts':
				// Only with a saved artifact, and only for those the Library lets in.
				return $canUseArtifacts && recentArtifacts.length > 0;
			default:
				return true;
		}
	});

	const sortableSections = (node: HTMLElement) => {
		if ($mobile) return;
		const sortable = new Sortable(node, {
			forceFallback: true,
			fallbackOnBody: true,
			fallbackTolerance: 4,
			ghostClass: 'opacity-40',
			draggable: '[data-section-id]',
			dataIdAttr: 'data-section-id',
			handle: '[data-section-handle]',
			onEnd: async ({ item, from, oldIndex, newIndex }) => {
				if (oldIndex === newIndex) return;
				const visibleOrder = sortable.toArray();
				// Put the node back so Svelte's keyed each does the move.
				from.insertBefore(item, from.children[oldIndex + (oldIndex < newIndex ? 0 : 1)] ?? null);

				// Hidden sections keep their slots; visible ones fill the rest in the new order.
				const queue = [...visibleOrder];
				const next = sectionOrder.map((id) => (visibleOrder.includes(id) ? queue.shift() : id));
				settings.set({ ...$settings, sidebarSectionOrder: next });
				await updateUserSettings(getAccessToken(), { ui: { sidebarSectionOrder: next } });
			}
		});
		return { destroy: () => sortable.destroy() };
	};

	$: initSelectedFolderChats($selectedFolder as SelectedSidebarFolder);

	const initFolders = async () => {
		if ($config?.features?.enable_folders === false) {
			return;
		}

		const folderList = await getFolders(getAccessToken()).catch((error) => {
			return [];
		});
		_folders.set(folderList.sort((a, b) => b.updated_at - a.updated_at));

		const folderMap: Record<string, any> = {};

		// First pass: Initialize all folder entries
		for (const folder of folderList) {
			// Ensure folder is added to folders with its data
			folderMap[folder.id] = { ...folder, shared: folder.user_id !== $user?.id };

			if (newFolderId && folder.id === newFolderId) {
				folderMap[folder.id].new = true;
				newFolderId = null;
			}
		}

		// Second pass: Tie child folders to their parents
		for (const folder of folderList) {
			// A shared folder's parent may not be shared
			if (folder.parent_id && folderMap[folder.parent_id]) {
				// Initialize childrenIds array if it doesn't exist and add the current folder id
				folderMap[folder.parent_id].childrenIds = folderMap[folder.parent_id].childrenIds
					? [...folderMap[folder.parent_id].childrenIds, folder.id]
					: [folder.id];

				// Recently updated folders get the front seats.
				folderMap[folder.parent_id].childrenIds.sort((a, b) => {
					return folderMap[b].updated_at - folderMap[a].updated_at;
				});
			}
		}

		folders = folderMap;
	};

	const createFolder = async ({ name, data, meta, parent_id }: any) => {
		name = name?.trim();
		if (!name) {
			toast.error($i18n.t('Folder name cannot be empty.'));
			return;
		}

		// Check sibling names before adding another folder called "New folder".
		const siblings = Object.values(folders).filter((folder) => folder.parent_id === parent_id);
		if (siblings.find((folder) => folder.name.toLowerCase() === name.toLowerCase())) {
			// Same name? Issue a numbered sequel.
			let i = 1;
			while (
				siblings.find((folder) => folder.name.toLowerCase() === `${name} ${i}`.toLowerCase())
			) {
				i++;
			}

			name = `${name} ${i}`;
		}

		const res = await createNewFolder(getAccessToken(), {
			name,
			data,
			meta,
			parent_id
		}).catch((error) => {
			toast.error(`${error}`);
			return null;
		});

		if (res) {
			// newFolderId = res.id;
			await initFolders();
			showFolders = true;
		}
		return res;
	};

	// Opens the folder on a machine's directory, or makes one named after it.
	const openDirectory = async (machineId: string, directory: string) => {
		const folderList = await getFolders(getAccessToken()).catch((error) => {
			toast.error(`${error}`);
			return null;
		});
		if (!folderList) return false;

		// Browsing ends a path with a slash; cloning and typing may not.
		const trim = (path: string) => path.replace(/\/+$/, '');
		const folder =
			folderList.find(
				(folder: any) =>
					folder.user_id === $user?.id &&
					folder.machine_id === machineId &&
					folder.directory &&
					trim(folder.directory) === trim(directory)
			) ??
			(await createFolder({
				name: directory.split('/').filter(Boolean).at(-1) ?? directory,
				data: { machine_id: machineId, working_directory: directory },
				parent_id: null
			}));
		if (!folder) return false;
		await goto(`/folders/${folder.id}`);
		closeMobileSidebar();
		return true;
	};

	// Only fetch channels if the feature is enabled and user has permission
	$: canUseChannels =
		$config?.features?.enable_channels &&
		($user?.role === 'admin' || ($user?.permissions?.features?.channels ?? true));
	$: if (canUseChannels) initChannels();

	const initChannels = async () => {
		if (!canUseChannels) {
			return;
		}

		const res = await getChannels(getAccessToken()).catch((error) => {
			return null;
		});

		if (res) {
			channels.set(res);
		}
	};

	$: canUseTeams = $config?.features?.enable_teams ?? false;
	$: canCreateTeams =
		canUseTeams && ($user?.role === 'admin' || ($user?.permissions?.features?.teams ?? false));
	$: if (canUseTeams) initTeams();

	const initTeams = async () => {
		if (!canUseTeams) return;
		// The store keeps archived teams too, for the sidebar's Archived list; pickers leave them out.
		const [active, archived, joinable] = await Promise.all([
			getTeams(getAccessToken()).catch(() => null),
			getTeams(getAccessToken(), true).catch(() => []),
			getJoinableTeams(getAccessToken()).catch(() => [])
		]);
		if (active) teams.set([...active, ...(archived ?? [])]);
		joinableTeams = joinable ?? [];
	};

	const moveTeam = async (id: string, parentId: string | null) => {
		const team = $teams.find((item) => item.id === id);
		if (!team) return;
		const res = await updateTeamById(getAccessToken(), id, {
			name: team.name,
			description: team.description,
			parent_id: parentId
		}).catch((error) => {
			toast.error(`${error}`);
			return null;
		});
		if (res) await initTeams();
	};

	const initChatList = async () => {
		// Mark the chat list as loading while tags, pins, and chats refresh.
		console.log('initChatList');
		chatListReady = false;

		await Promise.all([
			(async () => {
				console.log('Init tags');
				const _tags = await getAllTags(getAccessToken());
				tags.set(_tags);
			})(),
			refreshPins(getAccessToken()),
			(async () => {
				console.log('Init chat list');
				await refreshChatRows();
			})()
		]);
	};

	const initSidebarData = async () => {
		await initChatList();
	};

	const refreshChatRows = async () => {
		markFolderChatsDirty();
		const [result] = await Promise.all([
			refreshChatList(getAccessToken(), { refreshPinned: true }),
			initFolders()
		]);
		if (result.accepted) {
			await Promise.all(Object.values(folderRegistry).map((folder) => folder?.setFolderItems?.()));
			chatListReady = true;
		}
	};

	const loadMoreChats = async () => {
		if (chatListLoading || allChatsLoaded || !$showSidebar) {
			return;
		}

		chatListLoading = true;

		await loadNextChatListPage(getAccessToken());

		chatListLoading = false;
	};

	const applyFolderUnreadCounts = (folderUnreadCounts: Record<string, number>) => {
		folders = Object.fromEntries(
			Object.entries(folders).map(([id, folder]) => [
				id,
				id in folderUnreadCounts ? { ...folder, unread_count: folderUnreadCounts[id] } : folder
			])
		);
		_folders.update((folderList) =>
			folderList.map((folder) =>
				folder.id in folderUnreadCounts
					? { ...folder, unread_count: folderUnreadCounts[folder.id] }
					: folder
			)
		);
	};

	const applyChatReadState = (data) => {
		if (data?.folder_unread_counts) {
			applyFolderUnreadCounts(data.folder_unread_counts);
		}

		if (data?.chat_id && typeof data?.last_read_at === 'number') {
			setChatReadAt(data.chat_id, data.last_read_at);
			for (const folder of Object.values(folderRegistry)) {
				folder?.setChatReadAt?.(data.chat_id, data.last_read_at);
			}
		}
	};

	const markAllChatsReadHandler = async () => {
		const res = await markChatsRead(getAccessToken()).catch((error) => {
			toast.error(`${error}`);
			return null;
		});
		if (!res) return;

		showChatsMenu = false;
		if (res.folder_unread_counts) {
			applyFolderUnreadCounts(res.folder_unread_counts);
		}
		setAllChatsRead();
		for (const folder of Object.values(folderRegistry)) {
			folder?.setAllChatsRead?.();
		}
	};

	const importChatHandler = async (items, pinned = false, folderId = null) => {
		if (!canImportChats) {
			toast.error($i18n.t('Access prohibited'));
			return;
		}

		console.log('importChatHandler', items, pinned, folderId);
		for (const item of items) {
			console.log(item);
			if (item.chat) {
				await importChats(getAccessToken(), [
					{
						chat: item.chat,
						meta: item?.meta ?? {},
						pinned: pinned,
						folder_id: folderId,
						created_at: item?.created_at ?? null,
						updated_at: item?.updated_at ?? null
					}
				]);
			}
		}

		initChatList();
	};

	const pinDropHandler = async ({ type, id, item }) => {
		if (type === 'folder' || type === 'note') {
			if (!isPinned($pins, type, id)) await togglePin(getAccessToken(), type, id);
		} else if (type === 'chat') {
			const chat = await getChatById(getAccessToken(), id).catch(() => null);
			if (!chat) {
				if (item) await importChatHandler([item], true);
				return;
			}
			if (chat.pinned) return;

			const res = await toggleChatPinnedStatusById(getAccessToken(), id).catch((error) => {
				toast.error(`${error}`);
				return null;
			});
			if (!res) return;
			await movePin(getAccessToken(), id);
			await initChatList();
		}
	};

	const inputFilesHandler = async (files) => {
		console.log(files);

		for (const file of files) {
			const reader = new FileReader();
			reader.onload = async (e) => {
				const content = e.target.result;

				try {
					let chatItems = JSON.parse(content);
					if (chatItems?.chat) chatItems = [chatItems];
					if (!Array.isArray(chatItems)) throw new Error('Expected a chat or a list of chats');
					importChatHandler(chatItems);
				} catch {
					toast.error($i18n.t(`Invalid file format.`));
				}
			};

			reader.readAsText(file);
		}
	};

	const tagEventHandler = async (type, tagName, chatId) => {
		console.log(type, tagName, chatId);
		if (type === 'delete') {
			initChatList();
		} else if (type === 'add') {
			initChatList();
		}
	};

	let draggedOver = false;

	const onDragOver = (e) => {
		e.preventDefault();

		// Check if a file is being draggedOver.
		if (e.dataTransfer?.types?.includes('Files')) {
			draggedOver = true;
		} else {
			draggedOver = false;
		}
	};

	const onDragLeave = () => {
		draggedOver = false;
	};

	const onDrop = async (e) => {
		e.preventDefault();
		console.log(e); // Log the drop event

		// Perform file drop check and handle it accordingly
		if (e.dataTransfer?.files) {
			const inputFiles = Array.from(e.dataTransfer?.files);

			if (inputFiles && inputFiles.length > 0) {
				console.log(inputFiles); // Log the dropped files
				inputFilesHandler(inputFiles); // Handle the dropped files
			}
		}

		draggedOver = false; // Reset draggedOver status after drop
	};

	// Mobile drawer focus handling: upstream moves focus into the drawer when it opens (and handles
	// Escape); on close focus goes back to the sidebar toggle, so keyboard users keep their place.
	let drawerWasOpen = false;

	$: handleDrawerFocus($mobile && $showSidebar);

	const handleDrawerFocus = async (open: boolean) => {
		if (open === drawerWasOpen) return;
		drawerWasOpen = open;

		if (!open) {
			await tick();
			document.getElementById('sidebar-toggle-button')?.focus({ preventScroll: true });
		}
	};

	const onKeyDown = (e) => {
		if (
			e.key === 'Escape' &&
			!e.isComposing &&
			e.keyCode !== 229 &&
			!inboxOpened &&
			$selectedChatIds.size > 0 &&
			!showDeleteSelectedConfirm
		) {
			e.preventDefault();
			chatSelection.clear();
		} else if (
			e.key === 'Escape' &&
			!e.isComposing &&
			e.keyCode !== 229 &&
			!inboxOpened &&
			$mobile &&
			$showSidebar &&
			!document.querySelector(
				'.modal, [role="alertdialog"], [role="menu"], [role="listbox"], [data-dropdown]'
			)
		) {
			e.preventDefault();
			closeSidebarButton?.click();
		}
		if (e.key === 'Shift') {
			shiftKey = true;
		}
	};

	const onKeyUp = (e) => {
		if (e.key === 'Shift') {
			shiftKey = false;
		}
	};

	const onFocus = () => {};

	const onBlur = () => {
		shiftKey = false;
		selectedChatId = null;
	};

	const closeMobileSidebar = () => {
		if ($mobile) {
			showSidebar.set(false);
		}
	};

	const MIN_WIDTH = 220;
	const MAX_WIDTH = 480;
	let viewportWidth = 320;
	// The drawer opens from the inline-start edge: right in RTL.
	$: isRtl = getLocaleDirection($i18n.language) === 'rtl';
	$: mobileWidth = Math.min(324, Math.max(0, viewportWidth - 40));

	let isResizing = false;
	let activePointerId: number | null = null;
	let activeResizer: HTMLElement | null = null;

	let startWidth = 0;
	let startClientX = 0;

	const resizeStartHandler = (e: PointerEvent) => {
		if ($mobile) return;

		e.preventDefault();
		isResizing = true;
		activePointerId = e.pointerId;
		activeResizer = e.currentTarget as HTMLElement;
		activeResizer.setPointerCapture?.(e.pointerId);

		startClientX = e.clientX;
		startWidth = $sidebarWidth ?? 245;

		document.body.style.userSelect = 'none';
	};

	const resizeEndHandler = (e?: PointerEvent) => {
		if (!isResizing) return;
		if (e && activePointerId !== null && e.pointerId !== activePointerId) return;

		isResizing = false;

		if (activePointerId !== null && activeResizer?.hasPointerCapture?.(activePointerId)) {
			activeResizer.releasePointerCapture(activePointerId);
		}
		activePointerId = null;
		activeResizer = null;

		document.body.style.userSelect = '';
		localStorage.setItem('sidebarWidth', String($sidebarWidth));
	};

	const resizeSidebarHandler = (endClientX: number) => {
		// The sidebar grows toward the content, which is rightward in LTR and leftward in RTL.
		const dx = (endClientX - startClientX) * (document.documentElement.dir === 'rtl' ? -1 : 1);
		const newSidebarWidth = Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, startWidth + dx));

		sidebarWidth.set(newSidebarWidth);
		document.documentElement.style.setProperty('--sidebar-width', `${newSidebarWidth}px`);
	};

	const resizeKeyHandler = (e: KeyboardEvent) => {
		if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;

		e.preventDefault();
		const delta =
			(e.key === 'ArrowLeft' ? -10 : 10) * (document.documentElement.dir === 'rtl' ? -1 : 1);
		sidebarWidth.set(Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, ($sidebarWidth ?? 245) + delta)));
		localStorage.setItem('sidebarWidth', String($sidebarWidth));
	};

	onDestroy(() => {
		if (isResizing) {
			document.body.style.userSelect = '';
		}
	});

	onMount(() =>
		onSocketRestored(() => {
			initChannels();
			initTeams();
			refreshChatRows();
		})
	);

	// The person's own agent: loaded once here and again when the server says it changed.
	onMount(() => {
		void loadDanaAgent(getAccessToken());
		const stopRestored = onSocketRestored(() => void loadDanaAgent(getAccessToken()));
		// The last place in Chat and in the agent, so switching between them returns there.
		const stopTracking = trackDestinations();
		return () => {
			stopRestored();
			stopTracking();
		};
	});
	let stopAgentEvents = () => {};
	const listenAgent = (connection: typeof $socket) => {
		stopAgentEvents();
		stopAgentEvents = watchDanaAgent(connection, getAccessToken());
	};
	$: listenAgent($socket);
	onDestroy(() => stopAgentEvents());

	onMount(async () => {
		try {
			const width = Number(localStorage.getItem('sidebarWidth'));
			if (!Number.isNaN(width) && width >= MIN_WIDTH && width <= MAX_WIDTH) {
				sidebarWidth.set(width);
			} else {
				sidebarWidth.set(272); // design system default
			}
		} catch {}

		document.documentElement.style.setProperty('--sidebar-width', `${$sidebarWidth}px`);
		sidebarWidth.subscribe((w) => {
			document.documentElement.style.setProperty('--sidebar-width', `${w}px`);
		});

		showSidebar.set(!$mobile ? localStorage.sidebar === 'true' : false);

		const unsubscribers = [
			mobile.subscribe((value) => {
				if ($showSidebar && value) {
					showSidebar.set(false);
				}

				if ($showSidebar && !value) {
					const navElement = document.getElementsByTagName('nav')[0];
					if (navElement) {
						navElement.style['-webkit-app-region'] = 'drag';
					}
				}
			}),
			showSidebar.subscribe(async (value) => {
				localStorage.sidebar = value;
				if ($mobile && value) {
					if ($showTabs) showTabs.set(false);
					if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
				}

				// nav element is not available on the first render
				const navElement = document.getElementsByTagName('nav')[0];

				if (navElement) {
					if ($mobile) {
						if (!value) {
							navElement.style['-webkit-app-region'] = 'drag';
						} else {
							navElement.style['-webkit-app-region'] = 'no-drag';
						}
					} else {
						navElement.style['-webkit-app-region'] = 'drag';
					}
				}
				if ($mobile && value) {
					await tick();
					closeSidebarButton?.focus();
				}
			})
		];

		window.addEventListener('keydown', onKeyDown);
		window.addEventListener('keyup', onKeyUp);

		window.addEventListener('focus', onFocus);
		window.addEventListener('blur', onBlur);

		const dropZone = document.getElementById('sidebar');
		if (dropZone) {
			dropZone.addEventListener('dragover', onDragOver);
			dropZone.addEventListener('drop', onDrop);
			dropZone.addEventListener('dragleave', onDragLeave);
		}

		const socketInstance = $socket;
		socketInstance?.on('events', chatActiveEventHandler);

		const unregisterFolderRefreshHandler = registerFolderRefreshHandler(async (folderId, chat) => {
			// null refreshes the folder tree; undefined refreshes all folder chat lists.
			if (folderId === null) {
				return initFolders();
			}

			if (folderId) {
				return folderRegistry[folderId]?.setFolderItems?.();
			}

			return Promise.all(Object.values(folderRegistry).map((folder) => folder?.setFolderItems?.()));
		});

		await tick();
		await initSidebarData();
		initPinnedMenuSortable();

		return () => {
			unsubscribers.forEach((unsubscriber) => unsubscriber());

			window.removeEventListener('keydown', onKeyDown);
			window.removeEventListener('keyup', onKeyUp);

			window.removeEventListener('focus', onFocus);
			window.removeEventListener('blur', onBlur);

			if (dropZone) {
				dropZone.removeEventListener('dragover', onDragOver);
				dropZone.removeEventListener('drop', onDrop);
				dropZone.removeEventListener('dragleave', onDragLeave);
			}

			socketInstance?.off('events', chatActiveEventHandler);

			unregisterFolderRefreshHandler();
		};
	});

	// Handler for chat events (defined outside onMount for proper cleanup)
	const chatActiveEventHandler = async (event: {
		chat_id: string;
		message_id: string;
		data: {
			type: string;
			data: {
				active?: boolean;
				pending_approval?: boolean;
				folder_id?: string | null;
				last_read_at?: number;
				folder_unread_counts?: Record<string, number>;
			};
		};
	}) => {
		if (event.data?.type === 'chat:active') {
			updateFolderChatLists({
				id: event.chat_id,
				active: event.data.data?.active ?? false,
				pending_approval: event.data.data?.pending_approval ?? false
			});
			const eventData = event.data.data ?? {};
			if (eventData.folder_unread_counts) {
				applyFolderUnreadCounts(eventData.folder_unread_counts);
			}
			const active = eventData.active ?? false;
			const pendingApproval = eventData.pending_approval ?? false;
			const found = setChatActive(event.chat_id, active, pendingApproval);
			let foundInFolder = false;
			for (const folder of Object.values(folderRegistry)) {
				foundInFolder =
					folder?.setChatActive?.(event.chat_id, active, pendingApproval) || foundInFolder;
			}
			if (!foundInFolder && active && eventData.folder_id) {
				await folderRegistry[eventData.folder_id]?.setFolderItems?.();
			}
			if (!found && active) {
				await refreshChatRows();
			}
		} else if (event.data?.type === 'chat:list') {
			if (typeof event.data.data?.last_read_at === 'number')
				updateFolderChatLists({ id: event.chat_id, last_read_at: event.data.data.last_read_at });
			const eventData = event.data.data ?? {};
			const folderUnreadCounts = eventData.folder_unread_counts;
			if (folderUnreadCounts) {
				applyFolderUnreadCounts(folderUnreadCounts);
			}

			if (typeof eventData.last_read_at === 'number') {
				setChatReadAt(event.chat_id, eventData.last_read_at);
				for (const folder of Object.values(folderRegistry)) {
					folder?.setChatReadAt?.(event.chat_id, eventData.last_read_at);
				}
				return;
			}

			await refreshChatRows();
			if (eventData.folder_id) {
				await folderRegistry[eventData.folder_id]?.setFolderItems?.();
			}
		}
	};

	const openSidebarPage = (href: string, label = '') => {
		const url = new URL(href, location.origin);
		if (!appLayout?.openPageTab || url.origin !== location.origin || !pageTabKey(url)) return false;
		appLayout.openPageTab({ href: url.pathname + url.search + url.hash, label });
		closeMobileSidebar();
		return true;
	};
	const sidebarLinkClickHandler = (event: MouseEvent) => {
		if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)
			return;
		const link = (event.target as Element)?.closest<HTMLAnchorElement>('#sidebar a[href]');
		if (!link || link.target === '_blank' || link.hasAttribute('download')) return;
		if (link.closest('#sidebar-chat-item')?.querySelector('[role="checkbox"]')) return;
		if (link.pathname.startsWith('/c/') && link.pathname !== `/c/${$chatId}`) return;
		if (link.pathname === '/' && !link.search) return;
		if (openSidebarPage(link.href, link.getAttribute('aria-label') || link.textContent?.trim())) {
			event.preventDefault();
			event.stopImmediatePropagation();
		}
	};

	const sidebarPageDragHandler = (event: DragEvent) => {
		if (!(event.target instanceof Element) || !event.dataTransfer) return;
		const link =
			event.target.closest<HTMLAnchorElement>('#sidebar a[href]') ??
			(event.target.closest('#sidebar')
				? event.target.querySelector<HTMLAnchorElement>('a[href]')
				: null);
		if (!link) return;
		const url = new URL(link.href);
		if (
			url.origin !== location.origin ||
			!pageTabKey(url) ||
			url.pathname.startsWith('/c/') ||
			(url.pathname === '/' && !url.search)
		)
			return;
		const item = {
			type: 'page',
			href: url.pathname + url.search + url.hash,
			label: link.getAttribute('aria-label') || link.textContent?.trim() || ''
		};
		event.dataTransfer.setData('application/x-open-webui-page', JSON.stringify(item));
		event.dataTransfer.setData('application/x-open-webui-drag', '');
		event.dataTransfer.setData('text/plain', JSON.stringify(item));
		event.dataTransfer.effectAllowed = 'copyMove';
	};

	const newChatHandler = async (event?: MouseEvent) => {
		if (event && (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)) return;
		event?.preventDefault();
		selectedChatId = null;
		selectedFolder.set(null);
		closeMobileSidebar();

		if (appLayout?.initNewChat && !$page.url.pathname.startsWith('/teams/'))
			await appLayout.initNewChat({ preserveTabs: true });
		else await goto('/');
	};

	const itemClickHandler = async () => {
		selectedChatId = null;
		chatId.set('');

		closeMobileSidebar();

		await tick();
	};

	const isWindows = /Windows/i.test(navigator.userAgent);
</script>

<!-- One icon per workspace tool, shared by the tools grid and the collapsed rail. -->
{#snippet toolIcon(itemId: string, cls: string)}
	{#if itemId === 'library'}
		<NotesIcon className={cls} strokeWidth="1.5" />
	{:else if itemId === 'workspace'}
		<WorkspaceIcon className={cls} strokeWidth="1.5" />
	{:else if itemId === 'automations'}
		<ClockIcon className={cls} strokeWidth="1.5" />
	{:else if itemId === 'calendar'}
		<CalendarIcon className={cls} strokeWidth="1.5" />
	{:else if itemId === 'tasks'}
		<TasksIcon className={cls} strokeWidth="1.5" />
	{:else if itemId === 'playground'}
		<CodeIcon className={cls} strokeWidth="1.5" />
	{/if}
{/snippet}

<!-- Which sections show; in every section's ⋯ menu and the user menu, the way back once all are hidden. -->
{#snippet sectionChecklist()}
	<DropdownSub
		contentClass="select-none z-50 max-h-80 overflow-y-auto"
		maxWidth={320}
		sideOffset={6}
	>
		<button
			slot="trigger"
			type="button"
			class="flex h-[1.6875rem] w-full cursor-pointer select-none items-center gap-2 rounded-xl px-2 text-start text-[0.8125rem] outline-hidden"
		>
			<Sidebar className="size-3.5" />
			<span class="min-w-0 flex-1 truncate text-start">{$i18n.t('Sidebar')}</span>
			<ChevronRight className="size-3.5 shrink-0 text-base-400 rtl:rotate-180" />
		</button>
		{#each availableSections as section (section)}
			{@const shown = !hiddenSections.includes(section)}
			<button
				type="button"
				role="menuitemcheckbox"
				aria-checked={shown}
				on:click={() => toggleSection(section)}
			>
				<span class="flex-1 text-start">{sectionLabels[section]}</span>
				{#if shown}<CheckIcon className="size-3! shrink-0" />{/if}
			</button>
		{/each}
	</DropdownSub>
{/snippet}

<!-- Every section heading's ⋯ menu ends with these. -->
{#snippet sectionVisibilityItems(id: string, close = () => {})}
	<button
		class="flex h-[1.6875rem] w-full items-center gap-2 rounded-xl px-2 text-[0.8125rem] select-none cursor-pointer hover:bg-base-100 dark:hover:bg-base-900"
		on:click={() => {
			close();
			toggleSection(id);
		}}
	>
		<EyeSlashIcon className="size-3.5" />
		<div class="flex items-center">{$i18n.t('Hide from sidebar')}</div>
	</button>
	{@render sectionChecklist()}
{/snippet}

<!-- A ⋯ menu for headings that have no other menu items. -->
{#snippet sectionMoreMenu(id: string)}
	<Dropdown align="start">
		<Tooltip content={$i18n.t('More')}>
			<button
				type="button"
				class="flex items-center justify-center w-7 h-7 rounded-lg text-base-300 hover:text-base-500 dark:text-base-600 dark:hover:text-base-400 transition-colors duration-100"
				aria-label={$i18n.t('More')}
			>
				<MoreHorizontalIcon className="size-3.5" strokeWidth="2" />
			</button>
		</Tooltip>

		<div slot="content">
			<DropdownMenu className="min-w-[10.625rem]">
				{@render sectionVisibilityItems(id)}
			</DropdownMenu>
		</div>
	</Dropdown>
{/snippet}

<ConfirmDialog
	bind:show={showDeleteSelectedConfirm}
	title={$i18n.t('Delete {{count}} chats?', { count: deleteSelectedIds.length })}
	confirmLabel={$i18n.t('Delete')}
	on:confirm={() => applySelectedChatAction('delete', deleteSelectedIds)}
/>

<ChannelModal
	bind:show={showCreateChannel}
	onSubmit={async (payload: any) => {
		let { type, name, is_private, access_grants, group_ids, user_ids } = payload ?? {};
		name = name?.trim();

		if (type === 'dm') {
			if (!user_ids || user_ids.length === 0) {
				toast.error($i18n.t('Please select at least one user for Direct Message channel.'));
				return;
			}
		} else {
			if (!name) {
				toast.error($i18n.t('Channel name cannot be empty.'));
				return;
			}
		}

		const res = await createNewChannel(getAccessToken(), {
			type: type,
			name: name,
			is_private: is_private,
			access_grants: access_grants,
			group_ids: group_ids,
			user_ids: user_ids
		}).catch((error) => {
			toast.error(`${error}`);
			return null;
		});

		if (res) {
			$socket.emit('join-channels', {});
			await initChannels();
			showCreateChannel = false;
			showChannels = true;
			if (!openSidebarPage(`/channels/${res.id}`, res.name)) {
				closeMobileSidebar();
				goto(`/channels/${res.id}`);
			}
		}
	}}
/>

<TeamModal
	bind:show={showCreateTeam}
	onSaved={async (team) => {
		await initTeams();
		showTeams = true;
		closeMobileSidebar();
		goto(`/teams/${team.id}`);
	}}
/>

{#if $config?.features?.enable_folders && ($user?.role === 'admin' || ($user?.permissions?.features?.folders ?? true))}
	<FolderModal bind:show={showCreateFolderModal} onSubmit={createFolder} />

	{#if showOpenDirectory}
		<OpenDirectoryModal
			bind:show={showOpenDirectory}
			machines={directoryMachines}
			onSelect={openDirectory}
		/>
	{/if}
{/if}

<svelte:document on:click|capture={sidebarLinkClickHandler} />

<svelte:window
	on:dragstart|capture={sidebarPageDragHandler}
	bind:innerWidth={viewportWidth}
	on:pointermove={(e) => {
		if (!isResizing) return;
		if (activePointerId !== null && e.pointerId !== activePointerId) return;
		resizeSidebarHandler(e.clientX);
	}}
	on:pointerup={resizeEndHandler}
	on:pointercancel={resizeEndHandler}
/>

{#if $config?.features?.enable_notifications}
	{#key $user?.id}<InboxHost bind:this={inboxHost} panel={inboxPanel} />{/key}
{/if}

<MobileSwipePanel
	open={$showSidebar}
	enabled={$mobile}
	side={isRtl ? 'right' : 'left'}
	blocked={!!$showTabs}
	width={$mobile ? mobileWidth : $sidebarWidth}
	onOpenChange={(open) => showSidebar.set(open)}
	let:visible
	let:progress
	let:panelStyle
	let:backdropStyle
>
	<!-- svelte-ignore a11y-no-static-element-interactions -->

	{#if visible}
		<div
			class="fixed md:hidden z-40 top-0 end-0 start-0 bottom-0 bg-base-1000 w-full h-dvh flex justify-center overflow-hidden overscroll-contain {progress >
			0.02
				? ''
				: 'pointer-events-none'}"
			style={backdropStyle}
			on:mousedown={() => {
				showSidebar.set(false);
			}}
		></div>
	{/if}

	<SearchModal
		bind:show={$showSearch}
		onClose={() => {
			if ($mobile) {
				showSidebar.set(false);
			}
		}}
	/>

	<button
		id="sidebar-new-chat-button"
		class="hidden"
		on:click={() => {
			newChatHandler();
		}}
	/>

	{#if !$mobile && !$showSidebar}
		<!-- Collapsed: a 56px icon rail with a tooltip on every action (expand, New chat, Search,
			Chat/Assistant, the workspace tools, profile). Its state is kept in localStorage.sidebar. -->
		<div
			class="w-[calc(56px*var(--app-text-scale,1))] shrink-0 pt-1 pb-1.5 px-1.5 flex flex-col justify-between items-center text-base-700 dark:text-base-300 hover:bg-base-50/30 dark:hover:bg-base-800/30 h-full z-10 transition-all border-e-[0.5px] border-base-50 dark:border-base-850/30"
			id="sidebar"
			role="navigation"
			aria-label={$i18n.t(inboxOpened ? 'Notifications' : 'Chat history')}
		>
			<!-- svelte-ignore a11y-click-events-have-key-events -->
			<div
				class="flex flex-col items-center gap-0.5 flex-1 w-full {isWindows ? 'cursor-pointer' : 'cursor-[e-resize]'}"
				role="presentation"
				on:click={async () => {
					showSidebar.set(!$showSidebar);
					await tick();
					closeSidebarButton?.focus();
				}}
			>
				<div class="pb-1">
					<Tooltip
						content={$showSidebar ? $i18n.t('Close Sidebar') : $i18n.t('Open Sidebar')}
						placement="right"
					>
						<button
							bind:this={openSidebarButton}
							id="sidebar-open-button"
							class="flex size-9 shrink-0 items-center justify-center rounded-lg transition group focus-ring {isWindows
								? 'cursor-pointer'
								: 'cursor-[e-resize]'}"
							aria-label={`${$i18n.t('Open Sidebar')}${$config?.features?.enable_notifications && $inboxCount ? ` · ${$i18n.t('Notifications')} (${$inboxCount})` : ''}`}
						>
							<div
								class="self-center relative flex size-[calc(34px*var(--app-text-scale,1))] items-center justify-center rounded-lg transition group-hover:bg-base-100 dark:group-hover:bg-base-900"
							>
								<!-- LICENSE covers this Open WebUI sidebar logo.
							Do not alter, remove, obscure, or replace it except as LICENSE permits:
							https://docs.openwebui.com/license. -->
								<img
									src="{WEBUI_BASE_URL}/static/favicon.png"
									class="sidebar-new-chat-icon size-5 rounded-full group-hover:hidden"
									alt=""
								/>

								<Sidebar className="size-4 hidden group-hover:flex" />
								<InboxBadge className="-top-0.5 -translate-x-0.5 text-[0.5625rem]" />
							</div>
						</button>
					</Tooltip>
				</div>

				{#if agentMode}
					<!-- In the agent the rail carries only the agent's places. -->
					<AgentRail />
				{:else if !experiencePending}
					<Destinations rail {agentAvailable} />
					<Tooltip content={$i18n.t('New Chat')} placement="right">
						<a
							class="cursor-pointer flex size-9 items-center justify-center rounded-lg transition group focus-ring"
							href="/"
							draggable="false"
							on:click={async (e) => {
								e.stopImmediatePropagation();
								e.preventDefault();

								newChatHandler();
							}}
							aria-label={$i18n.t('New Chat')}
						>
							<div
								class="self-center flex size-[calc(34px*var(--app-text-scale,1))] items-center justify-center rounded-lg transition group-hover:bg-base-100 dark:group-hover:bg-base-900"
							>
								<EditPencilIcon className="size-4" strokeWidth="1.5" />
							</div>
						</a>
					</Tooltip>
					<Tooltip content={$i18n.t('Search chats')} placement="right">
						<button
							class="cursor-pointer flex size-9 items-center justify-center rounded-lg transition group focus-ring"
							on:click={(e) => {
								e.stopImmediatePropagation();
								e.preventDefault();

								showSearch.set(true);
							}}
							draggable="false"
							aria-label={$i18n.t('Search chats')}
						>
							<div
								class="self-center flex size-[calc(34px*var(--app-text-scale,1))] items-center justify-center rounded-lg transition group-hover:bg-base-100 dark:group-hover:bg-base-900"
							>
								<SearchIcon className="size-4" strokeWidth="1.5" />
							</div>
						</button>
					</Tooltip>
				{/if}
			</div>

			<div class="flex w-full flex-col items-center gap-0.5">
				{#if !agentMode && !experiencePending}
					<!-- Notes (Library), Workspace and Automations, with the same active state as the open sidebar. -->
					{#each toolItems as itemId (itemId)}
						{@const meta = getMenuItemMeta(itemId)}
						<Tooltip content={meta.label} placement="right">
							<a
								class="cursor-pointer flex size-9 items-center justify-center rounded-lg transition group focus-ring"
								href={meta.href}
								draggable="false"
								aria-label={meta.label}
								aria-current={itemId === activeMenuItemId ? 'page' : undefined}
							>
								<div
									class="self-center flex size-[calc(34px*var(--app-text-scale,1))] items-center justify-center rounded-lg transition {itemId ===
									activeMenuItemId
										? 'bg-black/[0.06] text-(--dana-primary) dark:bg-white/[0.08]'
										: 'group-hover:bg-base-100 dark:group-hover:bg-base-900'}"
								>
									{@render toolIcon(itemId, 'size-4')}
								</div>
							</a>
						</Tooltip>
					{/each}
				{/if}

				{#if $user !== undefined && $user !== null}
					<Tooltip content={$i18n.t('User menu')} placement="right">
						<UserMenu role={$user?.role} profile={$config?.features?.enable_user_status ?? true}>
							<svelte:fragment slot="sidebar">{@render sectionChecklist()}</svelte:fragment>
							<button
								type="button"
								class="cursor-pointer flex size-9 items-center justify-center rounded-lg transition group focus-ring"
								aria-label={$i18n.t('User menu')}
							>
								<div
									class="self-center relative flex size-[calc(34px*var(--app-text-scale,1))] items-center justify-center rounded-lg transition group-hover:bg-base-100 dark:group-hover:bg-base-900"
								>
									<img
										src={`${WEBUI_API_BASE_URL}/users/${$user?.id}/profile/image`}
										class="size-5.5 object-cover rounded-full"
										alt={$i18n.t('Open User Profile Menu')}
									/>

									{#if $config?.features?.enable_user_status}
										<div class="absolute -bottom-0.5 -end-0.5">
											<span class="relative flex size-2.5">
												<span
													class="relative inline-flex size-2.5 rounded-full bg-green-500 border-2 border-base-0 dark:border-base-900"
												></span>
											</span>
										</div>
									{/if}
								</div>
							</button>
						</UserMenu>
					</Tooltip>
				{/if}
			</div>
		</div>
	{/if}

	<!-- {$i18n.t('New Folder')} -->
	<!-- {$i18n.t('Pinned')} -->

	{#if visible || !$mobile}
		<div
			bind:this={navElement}
			id={visible ? 'sidebar' : undefined}
			role="navigation"
			aria-label={$i18n.t('Chat history')}
			aria-hidden={!$showSidebar}
			inert={!$showSidebar}
			class="h-dvh select-none {$mobile
				? visible
					? 'bg-base-50 dark:bg-base-950 z-50'
					: 'bg-transparent z-0 pointer-events-none'
				: `bg-base-50 dark:bg-base-950 z-50 ${$showSidebar ? '' : 'pointer-events-none'}`} shrink-0 text-base-700 dark:text-base-300 text-[0.8125rem] leading-5 fixed top-0 start-0 overflow-x-hidden
        "
			style={$mobile
				? `${panelStyle} --sidebar-width: ${mobileWidth}px;`
				: `width: ${$showSidebar ? 'var(--sidebar-width)' : '0'}; transition: width 250ms cubic-bezier(0.22, 1, 0.36, 1);`}
			data-state={$showSidebar}
		>
			<div
				class=" my-auto flex flex-col justify-between h-full w-[var(--sidebar-width)] overflow-x-hidden scrollbar-hidden z-50 border-e border-gray-50 dark:border-gray-850/30"
			>
				<div
					class="sidebar {$mobile
						? 'px-2.5 pt-1.5 pb-1'
						: 'px-2.5 pt-1 pb-1'} flex shrink-0 items-center justify-between gap-1 text-base-600 dark:text-base-400 sticky top-0 z-10"
				>
					<a
						class="flex items-center rounded-lg size-9 shrink-0 justify-center hover:bg-base-100 dark:hover:bg-base-900 transition no-drag-region"
						href="/"
						draggable="false"
						aria-label={$i18n.t('New Chat')}
						on:click={newChatHandler}
					>
						<!-- LICENSE covers this Open WebUI sidebar logo.
					Do not alter, remove, obscure, or replace it except as LICENSE permits:
					https://docs.openwebui.com/license. -->
						<img
							crossorigin="anonymous"
							src="{WEBUI_BASE_URL}/static/favicon.png"
							class="sidebar-new-chat-icon size-5 rounded-full"
							alt=""
						/>
					</a>

					<a href="/" class="flex min-w-0 flex-1 px-0.5" on:click={newChatHandler}>
						<!-- LICENSE covers this Open WebUI sidebar name.
					Do not alter, remove, obscure, or replace it except as LICENSE permits:
					https://docs.openwebui.com/license. -->
						<div
							id="sidebar-webui-name"
							class=" self-center truncate font-normal text-base-700 dark:text-base-200"
						>
							{$WEBUI_NAME}
						</div>
					</a>
					<div class="flex shrink-0 items-center gap-1">
						{#if $config?.features?.enable_notifications}<InboxButton
								onClose={() => inboxHost.close()}
							/>{/if}
						<Tooltip
							content={$showSidebar ? $i18n.t('Close Sidebar') : $i18n.t('Open Sidebar')}
							placement="bottom"
						>
							<button
								bind:this={closeSidebarButton}
								class="flex size-8 justify-center items-center rounded-lg hover:bg-base-100 dark:hover:bg-base-900 transition focus-ring {isWindows
									? 'cursor-pointer'
									: 'cursor-[w-resize]'}"
								on:click={async () => {
									showSidebar.set(!$showSidebar);
									await tick();
									(openSidebarButton ?? document.getElementById('sidebar-toggle-button'))?.focus();
								}}
								aria-label={$showSidebar ? $i18n.t('Close Sidebar') : $i18n.t('Open Sidebar')}
							>
								<div class=" self-center">
									<Sidebar className="size-4" />
								</div>
							</button>
						</Tooltip>
					</div>

				</div>

				{#if $config?.features?.enable_notifications}
					{#key $user?.id}
						<InboxPanel
							bind:this={inboxPanel}
							active={inboxOpened}
							onClose={() => void inboxHost.close()}
							onSelect={(item) => inboxHost.select(item)}
						/>
					{/key}
				{/if}

				<!-- Fixed at the top: the Chat/Assistant switcher, New chat (primary) and Search (secondary).
					In the agent, its own sidebar carries the switcher and the other two have no place. -->
				<div class="grid shrink-0 gap-1.5 px-2.5 pb-2 pt-1" style:display={inboxOpened || agentMode || experiencePending ? 'none' : undefined}>
					{#if !agentMode}<Destinations {agentAvailable} />{/if}
					<a
						id="sidebar-new-chat-button"
						class="group flex h-9 items-center gap-2 rounded-lg px-2.5 font-medium bg-[var(--dana-primary)] text-[var(--dana-on-primary)] hover:bg-[var(--dana-primary-hover)] transition focus-ring pointer-coarse:min-h-11"
						href="/"
						draggable="false"
						on:click={newChatHandler}
						aria-label={$i18n.t('New Chat')}
					>
						<div class="self-center flex size-4 shrink-0 items-center justify-center">
							<EditPencilIcon className="size-4" strokeWidth="1.75" />
						</div>

						<div class="flex min-w-0 flex-1 self-center">
							<div class="self-center truncate text-sm leading-5">{$i18n.t('New Chat')}</div>
						</div>

						<HotkeyHint name="newChat" className=" hover-reveal !text-[var(--dana-on-primary)] " />
					</a>

					<button
						id="sidebar-search-button"
						class="group flex h-8 items-center gap-2 rounded-lg px-2.5 text-start text-base-600 dark:text-base-400 hover:bg-base-100 dark:hover:bg-base-900 transition focus-ring pointer-coarse:min-h-11"
						on:click={() => {
							showSearch.set(true);
						}}
						draggable="false"
						aria-label={$i18n.t('Search chats')}
					>
						<div class="self-center flex size-4 shrink-0 items-center justify-center">
							<SearchIcon strokeWidth="1.5" className="size-4" />
						</div>

						<div class="flex min-w-0 flex-1 self-center">
							<div class="self-center truncate text-[0.8125rem] leading-5">
								{$i18n.t('Search chats')}
							</div>
						</div>
						<HotkeyHint name="search" className=" hover-reveal " />
					</button>
				</div>

				<div
					class="relative flex flex-col flex-1 overflow-y-auto scrollbar-hidden space-y-1.5 {$mobile
						? 'pt-1.5'
						: ''} pb-2.5"
					style:display={inboxOpened ? 'none' : undefined}
					on:scroll={(e) => {
						if (e.target.scrollTop === 0) {
							scrollTop = 0;
						} else {
							scrollTop = e.target.scrollTop;
						}
					}}
				>
					{#if agentMode}
						<!-- With the agent: its conversations and pages instead of the chat history. -->
						<AgentSidebar />
					{:else if experiencePending}
						<div class="flex-1" aria-busy="true" data-experience-pending></div>
					{:else}
					<div class="space-y-1.5">

					<div class="flex flex-col space-y-1.5" use:sortableSections>
						{#each visibleSections as sectionId (sectionId)}
							<div data-section-id={sectionId}>
								{#if sectionId === 'pinned'}
									<SidebarSection
										id="sidebar-pinned"
										bind:open={showPinned}
										name={$i18n.t('Pinned')}
										on:import={(e) => {
											importChatHandler(e.detail, true);
										}}
										on:drop={(e) => pinDropHandler(e.detail)}
									>
										<svelte:fragment slot="action">
											{@render sectionMoreMenu('pinned')}
										</svelte:fragment>
										<PinnedList
											bind:selectedChatId
											{shiftKey}
											onChange={initChatList}
											onReadStateChange={applyChatReadState}
											onTag={tagEventHandler}
										/>
									</SidebarSection>
								{:else if sectionId === 'models'}
									<SidebarSection
										id="sidebar-models"
										bind:open={showPinnedModels}
										name={$i18n.t('Models')}
										dragAndDrop={false}
									>
										<svelte:fragment slot="action">
											{@render sectionMoreMenu('models')}
										</svelte:fragment>
										<PinnedModelList bind:selectedChatId {shiftKey} />
									</SidebarSection>
								{:else if sectionId === 'channels'}
									<SidebarSection
										id="sidebar-channels"
										bind:open={showChannels}
										name={$i18n.t('Channels')}
										dragAndDrop={false}
										onAdd={$user?.role === 'admin' ||
										($user?.permissions?.features?.channels ?? true)
											? async () => {
													await tick();

													setTimeout(() => {
														showCreateChannel = true;
													}, 0);
												}
											: null}
										onAddLabel={$i18n.t('Create Channel')}
									>
										<svelte:fragment slot="action">
											{@render sectionMoreMenu('channels')}
										</svelte:fragment>
										{#each channelGroups as group, groupIdx}
											{#if groupIdx > 0}
												<hr class=" border-base-100/40 dark:border-base-800/10 my-1.5 w-full" />
											{/if}
											{#each group as channel (channel.id)}
												<ChannelItem
													{channel}
													onUpdate={async () => {
														await initChannels();
													}}
												/>
											{/each}
										{/each}
									</SidebarSection>
								{:else if sectionId === 'teams'}
									<SidebarSection
										id="sidebar-teams"
										bind:open={showTeams}
										name={$i18n.t('Teams')}
										on:drop={(e) => {
											// A sub-team dropped on the section heading moves to the top level.
											const { type, id } = e.detail;
											if (type === 'team' && $teams.find((team) => team.id === id)?.parent_id) {
												moveTeam(id, null);
											}
										}}
									>
										<!-- One +: search the teams to join, or create one. -->
										<svelte:fragment slot="action">
											{@render sectionMoreMenu('teams')}
											{#if canCreateTeams || browsableTeams.length > 0}
												<AddTeamMenu
													teams={browsableTeams}
													onCreate={canCreateTeams ? () => (showCreateTeam = true) : null}
													onOpen={(team) => {
														closeMobileSidebar();
														goto(`/teams/${team.id}`);
													}}
													onJoined={async () => {
														await initTeams();
														showTeams = true;
													}}
												/>
											{/if}
										</svelte:fragment>
										{#each activeTeams.filter((team) => !activeTeams.some((parent) => parent.id === team.parent_id)) as team (team.id)}
											<TeamItem {team} onMove={moveTeam} />
										{/each}
										{#if archivedTeams.length > 0}
											<button
												type="button"
												class="flex w-full items-center gap-1 rounded-xl px-2 py-1 text-xs text-base-400 transition hover:text-base-600 dark:text-base-500 dark:hover:text-base-300"
												aria-expanded={showArchivedTeams}
												on:click={() => (showArchivedTeams = !showArchivedTeams)}
											>
												{$i18n.t('Archived')}
												<span>{archivedTeams.length}</span>
											</button>
											{#if showArchivedTeams}
												<div class="opacity-60">
													{#each archivedTeams as team (team.id)}
														<TeamItem {team} onMove={moveTeam} />
													{/each}
												</div>
											{/if}
										{/if}
									</SidebarSection>
								{:else if sectionId === 'artifacts'}
									<SidebarSection
										id="sidebar-artifacts"
										bind:open={showArtifacts}
										name={$i18n.t('Artifacts')}
										dragAndDrop={false}
									>
										<svelte:fragment slot="action">
											{@render sectionMoreMenu('artifacts')}
										</svelte:fragment>
										<div role="list">
											{#each recentArtifacts as artifact (artifact.id)}
												<div role="listitem">
													<a
														href="/artifacts/{artifact.id}"
														draggable="false"
														class="flex h-8 w-full items-center rounded-lg px-2 transition focus-ring hover:bg-base-100 dark:hover:bg-base-900 {$page.url.pathname ===
														`/artifacts/${artifact.id}`
															? 'bg-base-1000/[0.035] dark:bg-base-0/[0.045]'
															: ''}"
														aria-current={$page.url.pathname === `/artifacts/${artifact.id}`
															? 'page'
															: undefined}
														title={artifact.title}
														on:click={itemClickHandler}
													>
														<span dir="auto" class="min-w-0 flex-1 truncate [text-align:match-parent]"
															>{artifact.title}</span
														>
													</a>
												</div>
											{/each}
											<a
												href="/library/artifacts"
												draggable="false"
												class="flex h-8 w-full items-center rounded-lg px-2 text-xs text-base-500 transition hover:bg-base-100 hover:text-base-700 focus-ring dark:text-base-400 dark:hover:bg-base-900 dark:hover:text-base-200"
												on:click={itemClickHandler}>{$i18n.t('See all')}</a
											>
										</div>
									</SidebarSection>
								{:else if sectionId === 'folders'}
									<SidebarSection
										id="sidebar-folders"
										bind:open={showFolders}
										name={$i18n.t('Folders')}
										on:change={(e) => {
											if (!e.detail) renamingSectionId = null;
										}}
										onAdd={directoryMachines.length
											? null
											: () => {
													showCreateFolderModal = true;
												}}
										onAddLabel={$i18n.t('New Folder')}
										on:drop={async (e) => {
											const { type, id, item } = e.detail;

											if (type === 'folder') {
												// Dropped on the section itself: top level, outside any section of yours.
												// While grouped, sections are hidden and keep their folders.
												if (
													($settings?.folderGroup ?? 'none') === 'none' &&
													folderSections.some((section) => section.folderIds.includes(id))
												) {
													saveFolderListSettings({
														folderSections: placeInSection(folderSections, id)
													});
												}
												if (folders[id].parent_id === null || folders[id].shared) {
													return;
												}

												const res = await updateFolderParentIdById(
													getAccessToken(),
													id,
													null
												).catch((error) => {
													toast.error(`${error}`);
													return null;
												});

												if (res) {
													updateFolderDetails(id, res);
													await initFolders();
												}
											}
										}}
									>
										<svelte:fragment slot="action">
											<Dropdown bind:show={showFoldersMenu} align="start">
												<Tooltip content={$i18n.t('More')}>
													<button
														type="button"
														class="flex items-center justify-center w-7 h-7 rounded-lg text-base-300 hover:text-base-500 dark:text-base-600 dark:hover:text-base-400 transition-colors duration-100"
														aria-label={$i18n.t('More')}
													>
														<MoreHorizontalIcon className="size-3.5" strokeWidth="2" />
													</button>
												</Tooltip>

												<div slot="content">
													<DropdownMenu className="min-w-[10.625rem]">
														{#each folderListMenus as menu (menu.key)}
															{@const current =
																menu.choices.find(
																	(choice) =>
																		choice.value ===
																		($settings as Record<string, unknown> | undefined)?.[menu.key]
																) ?? menu.choices[0]}
															<DropdownSub
																contentClass="select-none z-50 max-h-80 overflow-y-auto"
																maxWidth={320}
																sideOffset={6}
															>
																<button
																	slot="trigger"
																	type="button"
																	class="flex h-[1.6875rem] w-full cursor-pointer select-none items-center gap-2 rounded-xl px-2 text-start text-[0.8125rem] outline-hidden"
																>
																	<span class="min-w-0 flex-1 truncate text-start"
																		>{menu.label}</span
																	>
																	<span class="truncate text-base-500 dark:text-base-400"
																		>{current.label}</span
																	>
																	<ChevronRight
																		className="size-3.5 shrink-0 text-base-400 rtl:rotate-180"
																	/>
																</button>
																{#each menu.choices as choice (choice.value)}
																	<button
																		type="button"
																		role="menuitemradio"
																		aria-checked={choice.value === current.value}
																		on:click={() => {
																			showFoldersMenu = false;
																			if (choice.value !== current.value)
																				setFolderListView(menu.key, choice.value);
																		}}
																	>
																		<span class="flex-1 text-start">{choice.label}</span>
																		{#if choice.value === current.value}<CheckIcon
																				className="size-3! shrink-0"
																			/>{/if}
																	</button>
																{/each}
															</DropdownSub>
														{/each}
														<hr class="border-base-50/30 dark:border-base-800/30" />
														<button
															class="flex h-[1.6875rem] w-full items-center gap-2 rounded-xl px-2 text-[0.8125rem] select-none cursor-pointer hover:bg-base-100 dark:hover:bg-base-900"
															on:click={() => {
																showFoldersMenu = false;
																createFolderSection();
															}}
														>
															<PlusIcon className="size-3.5" />
															<div class="flex items-center">{$i18n.t('New section')}</div>
														</button>
														<hr class="border-base-50/30 dark:border-base-800/30" />
														{@render sectionVisibilityItems(
															'folders',
															() => (showFoldersMenu = false)
														)}
													</DropdownMenu>
												</div>
											</Dropdown>

											{#if directoryMachines.length}
												<Dropdown align="start" closeOnSelect>
													<Tooltip content={$i18n.t('New Folder')}>
														<button
															type="button"
															class="flex items-center justify-center w-7 h-7 rounded-lg text-base-300 hover:text-base-500 dark:text-base-600 dark:hover:text-base-400 transition-colors duration-100"
															aria-label={$i18n.t('New Folder')}
														>
															<PlusIcon className="size-3.5" />
														</button>
													</Tooltip>

													<div slot="content">
														<DropdownMenu className="min-w-[10.625rem]">
															<button type="button" on:click={() => (showCreateFolderModal = true)}>
																<NewFolderAlt />
																{$i18n.t('New Folder')}
															</button>
															<button type="button" on:click={() => (showOpenDirectory = true)}>
																<FolderOpen />
																{$i18n.t('Open directory')}
															</button>
														</DropdownMenu>
													</div>
												</Dropdown>
											{/if}
										</svelte:fragment>
										<Folders
											bind:folderRegistry
											bind:renamingSectionId
											{folders}
											{shiftKey}
											onFolderUnreadCounts={applyFolderUnreadCounts}
											onDelete={(folderId) => {
												for (const childId of Object.keys(folders)) {
													let parentId = childId;
													while (parentId && parentId !== folderId)
														parentId = folders[parentId]?.parent_id;
													if (parentId) removeFolderState(childId);
												}
												let id = $selectedFolder?.id;
												while (id && id !== folderId) id = folders[id]?.parent_id;
												if (id) selectedFolder.set(null);
												initChatList();
											}}
											on:update={() => {
												initChatList();
											}}
											on:import={(e) => {
												const { folderId, items } = e.detail;
												importChatHandler(items, false, folderId);
											}}
											on:change={async () => {
												initChatList();
											}}
										/>
									</SidebarSection>
								{:else}
									<SidebarSection
										id="sidebar-chats"
										name={$i18n.t('Recent chats')}
										on:change={async (e) => {
											selectedFolder.set(null);
										}}
										on:import={(e) => {
											importChatHandler(e.detail);
										}}
										on:drop={async (e) => {
											const { type, id, item } = e.detail;

											if (type === 'chat') {
												let chat = await getChatById(getAccessToken(), id).catch((error) => {
													return null;
												});
												if (!chat && item) {
													if (!canImportChats) {
														toast.error($i18n.t('Access prohibited'));
														return;
													}

													chat = await importChats(getAccessToken(), [
														{
															chat: item.chat,
															meta: item?.meta ?? {},
															pinned: false,
															folder_id: null,
															created_at: item?.created_at ?? null,
															updated_at: item?.updated_at ?? null
														}
													]);
												}

												if (chat) {
													console.log(chat);
													if (!chat.folder_id && !chat.pinned) {
														return;
													}

													if (chat.folder_id) {
														const res = await updateChatFolderIdById(
															getAccessToken(),
															chat.id,
															null
														).catch((error) => {
															toast.error(`${error}`);
															return null;
														});

														folderRegistry[chat.folder_id]?.setFolderItems();

														if (res) {
															updateFolderChatLists(res, null);
															chat = res;
														}
													}

													if (chat.pinned) {
														const res = await toggleChatPinnedStatusById(getAccessToken(), chat.id);
													}

													await initChatList();
													void refreshFolderChatLists();
												}
											} else if (type === 'folder') {
												if (folders[id].parent_id === null || folders[id].shared) {
													return;
												}

												const res = await updateFolderParentIdById(
													getAccessToken(),
													id,
													null
												).catch((error) => {
													toast.error(`${error}`);
													return null;
												});

												if (res) {
													await initFolders();
												}
											}
										}}
									>
										<svelte:fragment slot="action">
											<Dropdown bind:show={showChatsMenu} align="start">
												<Tooltip content={$i18n.t('More')}>
													<button
														type="button"
														class="flex items-center justify-center w-7 h-7 rounded-lg text-base-300 hover:text-base-500 dark:text-base-600 dark:hover:text-base-400 transition-colors duration-100"
														aria-label={$i18n.t('More')}
													>
														<MoreHorizontalIcon className="size-3.5" strokeWidth="2" />
													</button>
												</Tooltip>

												<div slot="content">
													<DropdownMenu className="min-w-[10.625rem]">
														{#each chatListMenus as menu (menu.key)}
															{@const current = menu.choices.find(
																(choice) => choice.value === $chatListView[menu.key]
															)}
															<DropdownSub
																contentClass="select-none z-50 max-h-80 overflow-y-auto"
																maxWidth={320}
																sideOffset={6}
															>
																<button
																	slot="trigger"
																	type="button"
																	class="flex h-[1.6875rem] w-full cursor-pointer select-none items-center gap-2 rounded-xl px-2 text-start text-[0.8125rem] outline-hidden"
																>
																	<span class="min-w-0 flex-1 truncate text-start"
																		>{menu.label}</span
																	>
																	<span class="truncate text-base-500 dark:text-base-400"
																		>{current?.label}</span
																	>
																	<ChevronRight
																		className="size-3.5 shrink-0 text-base-400 rtl:rotate-180"
																	/>
																</button>
																{#each menu.choices as choice (choice.value)}
																	<button
																		type="button"
																		role="menuitemradio"
																		aria-checked={choice.value === current?.value}
																		on:click={() => {
																			showChatsMenu = false;
																			if (choice.value !== current?.value) {
																				setChatListView(getAccessToken(), {
																					[menu.key]: choice.value
																				});
																			}
																		}}
																	>
																		<span class="flex-1 text-start">{choice.label}</span>
																		{#if choice.value === current?.value}<CheckIcon
																				className="size-3! shrink-0"
																			/>{/if}
																	</button>
																{/each}
															</DropdownSub>
														{/each}
														<hr class="border-base-50/30 dark:border-base-800/30" />
														<button
															class="flex h-[1.6875rem] w-full items-center gap-2 rounded-xl px-2 text-[0.8125rem] select-none cursor-pointer hover:bg-base-100 dark:hover:bg-base-900"
															on:click={markAllChatsReadHandler}
														>
															<CheckIcon className="size-3.5" />
															<div class="flex items-center">{$i18n.t('Mark all as read')}</div>
														</button>
														<hr class="border-base-50/30 dark:border-base-800/30" />
														{@render sectionVisibilityItems('chats', () => (showChatsMenu = false))}
													</DropdownMenu>
												</div>
											</Dropdown>
										</svelte:fragment>

										<div class=" flex-1 flex flex-col overflow-y-auto scrollbar-hidden">
											<div class="pt-1.5">
												{#if $chats}
													<div role="list">
														{#each $chats as chat, idx (`chat-${chat?.id ?? idx}`)}
															<div role="listitem">
																{#if idx === 0 || (idx > 0 && chatTimeGroup(chat, $i18n.language, $i18n.t).key !== chatTimeGroup($chats[idx - 1], $i18n.language, $i18n.t).key)}
																	<h3
																		class="w-full ps-2.5 text-xs text-base-500 dark:text-base-500 font-normal {idx ===
																		0
																			? ''
																			: 'pt-3'} pb-1"
																	>
																		{chatTimeGroup(chat, $i18n.language, $i18n.t).label}
																		<!-- localisation keys for time_range to be recognized from the i18next parser (so they don't get automatically removed):
							{$i18n.t('Today')}
							{$i18n.t('Yesterday')}
							{$i18n.t('Previous 7 days')}
							{$i18n.t('Previous 30 days')}
							{$i18n.t('January')}
							{$i18n.t('February')}
							{$i18n.t('March')}
							{$i18n.t('April')}
							{$i18n.t('May')}
							{$i18n.t('June')}
							{$i18n.t('July')}
							{$i18n.t('August')}
							{$i18n.t('September')}
							{$i18n.t('October')}
							{$i18n.t('November')}
							{$i18n.t('December')}
							-->
																	</h3>
																{/if}

																<ChatItem
																	className=""
																	id={chat.id}
																	title={chat.title}
																	createdAt={chat.created_at}
																	updatedAt={chat.updated_at}
																	lastReadAt={chat.last_read_at}
																	archived={chat.archived === true}
																	active={chat.active ?? false}
																	pendingApproval={chat.pending_approval ?? false}
																	{shiftKey}
																	selected={selectedChatId === chat.id}
																	on:select={() => {
																		selectedChatId = chat.id;
																	}}
																	on:unselect={() => {
																		selectedChatId = null;
																	}}
																	on:change={async () => {
																		initChatList();
																	}}
																	onReadStateChange={applyChatReadState}
																	on:tag={(e) => {
																		const { type, name } = e.detail;
																		tagEventHandler(type, name, chat.id);
																	}}
																/>
															</div>
														{/each}
													</div>

													{#if chatListReady && !allChatsLoaded}
														<Loader
															on:visible={(e) => {
																if (!chatListLoading) {
																	loadMoreChats();
																}
															}}
														>
															<div
																class="w-full flex justify-center py-1 text-xs animate-pulse items-center gap-2"
															>
																<Spinner className=" size-4" />
																<div class=" ">{$i18n.t('Loading...')}</div>
															</div>
														</Loader>
													{/if}
												{:else}
													<div
														class="w-full flex justify-center py-1 text-xs animate-pulse items-center gap-2"
													>
														<Spinner className=" size-4" />
														<div class=" ">{$i18n.t('Loading...')}</div>
													</div>
												{/if}
											</div>
										</div>
									</SidebarSection>
								{/if}
							</div>
						{/each}
					</div>
					</div>
					{/if}
				</div>

				<!-- Fixed at the bottom, below (not over) the scrolling conversations: the selection bar, the
					three workspace tools and the profile menu. -->
				<div
					class="px-2.5 pt-1.5 pb-[max(0.375rem,calc(env(safe-area-inset-bottom)/2))] shrink-0 z-10 sidebar bg-base-50 dark:bg-base-950"
				>
					{#if !inboxOpened && $selectedChatIds.size > 0}
						<div
							class="flex items-center justify-between gap-1 px-2 py-0.5 text-[0.6875rem] text-base-500 dark:text-base-400"
							aria-busy={$selectionBusy}
						>
							<span role="status"
								>{$i18n.t('{{count}} selected', { count: $selectedChatIds.size })}</span
							>
							<div class="flex items-center gap-0.5">
								{#if $visibleControls['chat.archive']}
									<Tooltip content={$i18n.t('Archive')}>
										<button
											type="button"
											aria-label={$i18n.t('Archive selected chats')}
											disabled={$selectionBusy}
											class="flex size-6 items-center justify-center rounded-md hover:bg-base-100 hover:text-base-900 dark:hover:bg-base-900 dark:hover:text-base-100 disabled:opacity-40"
											on:click={() => applySelectedChatAction('archive', [...$selectedChatIds])}
										>
											<ArchiveBoxIcon className="size-3.5" strokeWidth="1.7" />
										</button>
									</Tooltip>
								{/if}
								{#if canDeleteChats}
									<Tooltip content={$i18n.t('Delete')}>
										<button
											type="button"
											aria-label={$i18n.t('Delete selected chats')}
											disabled={$selectionBusy}
											class="flex size-6 items-center justify-center rounded-md hover:bg-base-100 hover:text-base-900 dark:hover:bg-base-900 dark:hover:text-base-100 disabled:opacity-40"
											on:click={() => {
												deleteSelectedIds = [...$selectedChatIds];
												showDeleteSelectedConfirm = true;
											}}
										>
											<GarbageBinIcon className="size-3.5" strokeWidth="1.7" />
										</button>
									</Tooltip>
								{/if}
								<Tooltip content={$i18n.t('Clear selection')}>
									<button
										type="button"
										disabled={$selectionBusy}
										class="flex h-6 items-center justify-center rounded-md hover:text-base-900 dark:hover:text-base-100 disabled:opacity-40 text-base-500 dark:text-base-400 px-0"
										aria-label={$i18n.t('Clear selection')}
										on:click={chatSelection.clear}
									>
										<XMarkIcon className="size-3.5" strokeWidth="1.7" />
									</button>
								</Tooltip>
							</div>
						</div>
					{/if}
					{#if hasVisiblePinnedItems && !agentMode && !experiencePending}
						<div
							id="pinned-menu-items-list"
							class="grid grid-cols-3 gap-1 pb-1.5"
							role="group"
							aria-label={$i18n.t('Workspace tools')}
						>
							{#each toolItems as itemId (itemId)}
								{@const meta = getMenuItemMeta(itemId)}
								<a
									id="sidebar-{itemId}-button"
									data-id={itemId}
									class="flex h-11 min-w-0 flex-col items-center justify-center gap-0.5 rounded-lg px-1 transition focus-ring pointer-coarse:min-h-12 {itemId ===
									activeMenuItemId
										? 'bg-black/[0.045] font-medium text-(--dana-primary) dark:bg-white/[0.06]'
										: 'text-base-600 hover:bg-base-100 dark:text-base-400 dark:hover:bg-base-900'}"
									href={meta.href}
									on:click={itemClickHandler}
									draggable="false"
									aria-label={meta.label}
									aria-current={itemId === activeMenuItemId ? 'page' : undefined}
								>
									{@render toolIcon(itemId, 'size-4 shrink-0')}
									<span class="max-w-full truncate text-[0.6875rem] leading-4">{meta.label}</span>
								</a>
							{/each}
						</div>
					{/if}
					<div class="flex flex-col">
						{#if $user !== undefined && $user !== null}
							<UserMenu
								role={$user?.role}
								profile={$config?.features?.enable_user_status ?? true}
								className="w-[calc(var(--sidebar-width)-1.25rem)]"
								style={$mobile ? `--sidebar-width: ${mobileWidth}px;` : ''}
							>
								<svelte:fragment slot="sidebar">{@render sectionChecklist()}</svelte:fragment>
								<button
									type="button"
									class="flex h-9 items-center rounded-lg px-1.5 w-full hover:bg-base-100 dark:hover:bg-base-900 transition focus-ring"
								>
									<div class=" self-center me-2.5 relative flex-shrink-0">
										<img
											src={`${WEBUI_API_BASE_URL}/users/${$user?.id}/profile/image`}
											class="size-5.5 object-cover rounded-full"
											alt={$i18n.t('Open User Profile Menu')}
										/>

										{#if $config?.features?.enable_user_status}
											<div class="absolute -bottom-0.5 -end-0.5">
												<span class="relative flex size-2.5">
													<span
														class="relative inline-flex size-2.5 rounded-full bg-green-500 border-2 border-base-0 dark:border-base-900"
													></span>
												</span>
											</div>
										{/if}
									</div>
									<div class="self-center font-normal truncate text-start" dir="auto">{$user?.name}</div>
								</button>
							</UserMenu>
						{/if}
					</div>
				</div>
			</div>
		</div>

		{#if !$mobile && visible}
			<div
				class="relative flex items-center justify-center group border-e border-base-50 dark:border-base-850/30 hover:border-base-200 dark:hover:border-base-800 transition z-20 bg-transparent p-0 appearance-none"
				id="sidebar-resizer"
				on:pointerdown={resizeStartHandler}
				on:keydown={resizeKeyHandler}
				role="separator"
				tabindex="0"
				aria-label={$i18n.t('Resize panel')}
				aria-orientation="vertical"
				aria-valuenow={$sidebarWidth}
				aria-valuemin={MIN_WIDTH}
				aria-valuemax={MAX_WIDTH}
			>
				<div
					class=" absolute -start-1.5 -end-1.5 -top-0 -bottom-0 z-20 cursor-col-resize bg-transparent"
					style="touch-action: none;"
				></div>
			</div>
		{/if}
	{/if}
</MobileSwipePanel>

<style>
	@media (max-width: 767px) {
		#sidebar {
			will-change: transform;
			touch-action: pan-y;
		}
	}
</style>
