-- One row per weapon id, with its class and the display name used in inventories.
-- Kill and damage events use the same ids; weapon_fire adds a 'weapon_' prefix (see weapon_id()).
SELECT weapon, weapon_class, display_name
FROM (VALUES
    ('ak47', 'rifle', 'AK-47'), ('m4a1', 'rifle', 'M4A4'), ('m4a1_silencer', 'rifle', 'M4A1-S'),
    ('galilar', 'rifle', 'Galil AR'), ('famas', 'rifle', 'FAMAS'), ('aug', 'rifle', 'AUG'),
    ('sg556', 'rifle', 'SG 553'),
    ('awp', 'sniper', 'AWP'), ('ssg08', 'sniper', 'SSG 08'), ('g3sg1', 'sniper', 'G3SG1'),
    ('scar20', 'sniper', 'SCAR-20'),
    ('mac10', 'smg', 'MAC-10'), ('mp9', 'smg', 'MP9'), ('mp7', 'smg', 'MP7'),
    ('mp5sd', 'smg', 'MP5-SD'), ('ump45', 'smg', 'UMP-45'), ('p90', 'smg', 'P90'),
    ('bizon', 'smg', 'PP-Bizon'),
    ('nova', 'shotgun', 'Nova'), ('xm1014', 'shotgun', 'XM1014'), ('mag7', 'shotgun', 'MAG-7'),
    ('sawedoff', 'shotgun', 'Sawed-Off'),
    ('m249', 'machine_gun', 'M249'), ('negev', 'machine_gun', 'Negev'),
    ('glock', 'pistol', 'Glock-18'), ('hkp2000', 'pistol', 'P2000'),
    ('usp_silencer', 'pistol', 'USP-S'), ('p250', 'pistol', 'P250'),
    ('elite', 'pistol', 'Dual Berettas'), ('fiveseven', 'pistol', 'Five-SeveN'),
    ('tec9', 'pistol', 'Tec-9'), ('cz75a', 'pistol', 'CZ75-Auto'),
    ('deagle', 'pistol', 'Desert Eagle'), ('revolver', 'pistol', 'R8 Revolver'),
    ('hegrenade', 'grenade', 'High Explosive Grenade'), ('flashbang', 'grenade', 'Flashbang'),
    ('smokegrenade', 'grenade', 'Smoke Grenade'), ('molotov', 'grenade', 'Molotov'),
    ('incgrenade', 'grenade', 'Incendiary Grenade'), ('decoy', 'grenade', 'Decoy Grenade'),
    ('inferno', 'fire', NULL),
    ('taser', 'taser', 'Zeus x27'),
    ('knife', 'knife', NULL), ('knife_t', 'knife', NULL),
    ('planted_c4', 'bomb', 'C4 Explosive'),
    ('world', 'world', NULL), ('worldent', 'world', NULL)
) AS t(weapon, weapon_class, display_name)
