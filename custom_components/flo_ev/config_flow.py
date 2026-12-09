"""Config flow: sign in with the email and password of the FLO app."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from . import parse
from .api import FloApi, FloAuthError, FloError
from .const import CONF_REFRESH_TOKEN, DOMAIN

_LOGGER = logging.getLogger(__name__)

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): TextSelector(
            TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="username")
        ),
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")
        ),
    }
)
REAUTH_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")
        )
    }
)


class FloConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a FLO account."""

    VERSION = 1

    async def _try_login(self, email: str, password: str) -> tuple[dict[str, str], str | None, int]:
        """Return (errors, refresh token, number of home stations)."""
        tokens: list[str] = []
        api = FloApi(async_get_clientsession(self.hass), email, password, on_refresh_token=tokens.append)
        try:
            await api.authenticate()
            count = len(parse.stations(await api.home_stations()))
        except FloAuthError:
            return {"base": "invalid_auth"}, None, 0
        except FloError:
            return {"base": "cannot_connect"}, None, 0
        except Exception:
            _LOGGER.exception("Unexpected error while signing in to FLO")
            return {"base": "unknown"}, None, 0
        return {}, (tokens[-1] if tokens else None), count

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip()
            await self.async_set_unique_id(email.lower())
            self._abort_if_unique_id_configured()
            errors, token, count = await self._try_login(email, user_input[CONF_PASSWORD])
            if not errors and count == 0:
                return self.async_abort(reason="no_stations")
            if not errors:
                return self.async_create_entry(
                    title=email,
                    data={CONF_EMAIL: email, CONF_PASSWORD: user_input[CONF_PASSWORD], CONF_REFRESH_TOKEN: token},
                )
        return self.async_show_form(
            step_id="user", data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input), errors=errors
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors, token, _ = await self._try_login(entry.data[CONF_EMAIL], user_input[CONF_PASSWORD])
            if not errors:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD], CONF_REFRESH_TOKEN: token},
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=REAUTH_SCHEMA,
            errors=errors,
            description_placeholders={"email": entry.data[CONF_EMAIL]},
        )
