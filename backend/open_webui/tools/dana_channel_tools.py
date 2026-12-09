"""The personal agent's tools for its channels: optional conversations it keeps for ongoing topics.

Offered with the workflow tools in the agent's own conversations (not in workflow runs). Deleting a
channel is not a tool here: it goes through `propose_actions` (kind "channel_delete") so the person
approves it on a card, like any other change that cannot be undone.
"""

import logging

from fastapi import Request
from open_webui.utils import dana_channels
from open_webui.utils.json_codec import JSONCodec

log = logging.getLogger(__name__)


def _out(value) -> str:
    return JSONCodec.dumps(value, ensure_ascii=False)


async def _call(fn) -> str:
    try:
        return _out(await fn())
    except LookupError as e:
        return _out({'error': str(e) if 'channel' in str(e) else 'No such channel. Call list_channels for the names.'})
    except dana_channels.ChannelError as e:
        return _out({'error': str(e)})
    except Exception as e:  # pragma: no cover - reported to the model, logged for us
        log.exception('channel tool failed')
        return _out({'error': str(e)})


def _user_id(user: dict) -> str:
    return (user or {}).get('id')


class _User:
    def __init__(self, user: dict):
        self.id = _user_id(user)
        self.role = (user or {}).get('role')


async def list_channels(__user__: dict = None) -> str:
    """
    List the person's channels with you: optional conversations kept for ongoing topics (besides the main
    conversation), with how much ongoing work reports in each and whether it is archived.

    :return: JSON list of channels
    """
    return await _call(lambda: dana_channels.views(_user_id(__user__)))


async def create_channel(name: str, __request__: Request = None, __user__: dict = None) -> str:
    """
    Create a channel when the person asks for one ("make a Fitness channel"). Never create one on your own:
    when a topic clearly keeps coming back you may suggest it, once. Nothing else needs setting up: it is
    you, with the same memory and accounts. Tell them it is ready in the sidebar under Channels.

    :param name: Short name in the person's language, e.g. "Fitness"
    :return: The new channel
    """

    async def go():
        from open_webui.models.users import Users

        user = await Users.get_user_by_id(_user_id(__user__))
        row = await dana_channels.create(__request__.app, __request__, user, name)
        return {**await dana_channels.channel_view(user.id, row), 'created': True}

    return await _call(go)


async def rename_channel(channel: str, new_name: str, __user__: dict = None) -> str:
    """
    Rename a channel when the person asks. Its history and ongoing work stay as they are.

    :param channel: The channel's current name (or id)
    :param new_name: The new name
    :return: The renamed channel
    """

    async def go():
        row = await dana_channels.resolve(_user_id(__user__), channel)
        if row is None:
            raise dana_channels.ChannelError('The main conversation cannot be renamed')
        row = await dana_channels.rename(_User(__user__), row.id, new_name)
        return await dana_channels.channel_view(row.user_id, row)

    return await _call(go)


async def archive_channel(channel: str, archived: bool = True, __user__: dict = None) -> str:
    """
    Archive a channel the person no longer needs in the sidebar (archived=false brings it back). Its history
    is kept and its ongoing work keeps running and reporting there; say so. The main conversation cannot be
    archived. To delete a channel, use propose_actions with kind "channel_delete" instead.

    :param channel: The channel's name (or id)
    :param archived: true to archive, false to restore
    :return: The channel
    """

    async def go():
        row = await dana_channels.resolve(_user_id(__user__), channel)
        if row is None:
            raise dana_channels.ChannelError('The main conversation cannot be archived')
        row = await dana_channels.set_archived(_User(__user__), row.id, bool(archived))
        return await dana_channels.channel_view(row.user_id, row)

    return await _call(go)


CHANNEL_TOOLS = [list_channels, create_channel, rename_channel, archive_channel]
