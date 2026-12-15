"""Button: Historie aus dem Portal nachtragen."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import DiginamicConfigEntry, DiginamicCoordinator
from .entity import DiginamicEntity
from .history import async_import_history, notify_result


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DiginamicConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Button anlegen."""
    async_add_entities([DiginamicImportHistoryButton(entry.runtime_data)])


class DiginamicImportHistoryButton(DiginamicEntity, ButtonEntity):
    """Trägt alle Zählerstände seit Zählerstart in die Statistik nach."""

    _attr_translation_key = "import_history"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: DiginamicCoordinator) -> None:
        super().__init__(coordinator, "import_history")

    async def async_press(self) -> None:
        entry = self.coordinator.config_entry
        result = await async_import_history(self.hass, entry)
        notify_result(self.hass, entry, result)
