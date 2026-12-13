"""Shared appearance tokens; semantic finding colors remain independent."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Theme:
    dark: bool
    bg: str
    panel: str
    ink: str
    muted: str
    edge: str
    top: str
    bottom: str
    accent: str

THEMES={
    'Light': Theme(False,'#edf2f7','#ffffff','#20334a','#52677e','#c8d5e2','#ffffff','#dae6f2','#087eaa'),
    'Dark': Theme(True,'#111b2b','#1b293d','#edf4ff','#a9bdd4','#354963','#30445e','#20324a','#6556bf'),
    'Midnight Indigo': Theme(True,'#17152b','#25223d','#f2efff','#c0b9e2','#484265','#40365f','#302849','#6556bf'),
    'Ocean Blue': Theme(True,'#101f2c','#1c3447','#e5f5ff','#a9c6d9','#36566e','#315670','#254256','#087eaa'),
    'Forest Emerald': Theme(True,'#11231f','#203a32','#e3f5ec','#b4d3c4','#3d6556','#385d50','#294b3f','#087e76'),
    'Light Platinum': Theme(False,'#eceff3','#fafbfc','#283644','#536578','#cbd2db','#ffffff','#dce2e9','#386eaa'),
}
ACCENTS={'Cyan':'#087eaa','Indigo':'#6556bf','Teal':'#087e76','Blue':'#386eaa'}

def appearance(name, accent='Theme default'):
    from dataclasses import replace
    theme=THEMES.get(name,THEMES['Light'])
    return replace(theme,accent=ACCENTS.get(accent,theme.accent))
