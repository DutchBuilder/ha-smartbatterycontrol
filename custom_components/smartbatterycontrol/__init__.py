"""SmartBatteryControl: thuisbatterijen, plannen en prijzen van een lokale SmartBatteryControl in Home Assistant."""
from __future__ import annotations

import logging

from homeassistant.const import CONF_HOST, CONF_PORT, CONF_TOKEN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SbcAuthError, SbcClient, SbcError
from .const import DEFAULT_PORT, DOMAIN
from .coordinator import DetailCoordinator, SbcConfigEntry, SbcData, SensorCoordinator, StateCoordinator
from .entity import prefix_entity_ids

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.CALENDAR]
_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: SbcConfigEntry) -> bool:
    client = SbcClient(async_get_clientsession(hass), entry.data[CONF_HOST], entry.data.get(CONF_PORT, DEFAULT_PORT),
                       entry.data.get(CONF_TOKEN, ""))
    try:
        version = await client.version()
    except SbcAuthError as exc:
        raise ConfigEntryAuthFailed(str(exc)) from exc
    except SbcError as exc:
        raise ConfigEntryNotReady(str(exc)) from exc
    state = StateCoordinator(hass, entry, client)
    await state.async_config_entry_first_refresh()
    details = DetailCoordinator(hass, entry, client, state)
    await details.async_config_entry_first_refresh()
    sensors = SensorCoordinator(hass, entry, client, state)
    await sensors.async_config_entry_first_refresh()
    entry.runtime_data = SbcData(client, state, details, sensors, version)
    # Eerst het apparaat SmartBatteryControl zelf: de batterijen hangen eraan (entity.via_hub), welk platform ook als eerste laadt
    hub = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={(DOMAIN, entry.entry_id)},
                                                 name="SmartBatteryControl", manufacturer="SmartBatteryControl", sw_version=version,
                                                 configuration_url=client.base.removesuffix("/api"))
    entry.runtime_data.hub_device_id = hub.id
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: SbcConfigEntry) -> bool:
    """1.2: de entity-id's beginnen met sbc_ (bijv. sensor.sbc_venus_thuis_laadniveau). Eén keer, vóór het opstarten:
    wie daarna een entity-id zelf anders noemt, houdt die."""
    if entry.version == 1 and entry.minor_version < 2:
        renamed = prefix_entity_ids(hass, entry)
        _LOGGER.info("SmartBatteryControl: %s entity-id's beginnen nu met sbc_", renamed)
        hass.config_entries.async_update_entry(entry, minor_version=2)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SbcConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
